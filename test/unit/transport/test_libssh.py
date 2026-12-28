"""Tests for the libssh (ssh-python) transport.

A libssh session must only be used by one thread at a time. These tests check
that LibSSHSession confines every use of the libssh channel to the session
thread, including closing it (issue #666).

The unit tests run without ssh-python installed: the transport module is
imported against minimal stand-ins for the ``ssh`` package. The end-to-end
regression test needs the real ssh-python and is skipped otherwise.
"""
import importlib
import importlib.util
import os
import socket
import subprocess
import sys
import threading
import time
import types
import unittest
from unittest import mock

from ncclient.devices.default import DefaultDeviceHandler
import ncclient.transport

HAVE_SSH_PYTHON = importlib.util.find_spec("ssh") is not None
SUPPORTED_PYTHON = sys.version_info >= (3, 10)  # libssh.py uses PEP 604 annotations

SERVER_HELLO = (
    b'<?xml version="1.0" encoding="UTF-8"?>'
    b'<hello xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"><capabilities>'
    b'<capability>urn:ietf:params:netconf:base:1.0</capability>'
    b'</capabilities><session-id>42</session-id></hello>]]>]]>'
)


def _stub_ssh_modules():
    """Minimal stand-ins for the parts of ssh-python that libssh.py imports."""
    class BaseSSHError(Exception):
        pass

    names = ["ssh", "ssh.channel", "ssh.exceptions", "ssh.key", "ssh.options", "ssh.session"]
    mods = {name: types.ModuleType(name) for name in names}
    mods["ssh.channel"].Channel = type("Channel", (), {})
    mods["ssh.session"].Session = type("Session", (), {})
    exc = mods["ssh.exceptions"]
    exc.BaseSSHError = BaseSSHError
    for name in ("AuthenticationDenied", "ChannelOpenFailure", "KeyImportError", "EOF", "SSHError"):
        setattr(exc, name, type(name, (BaseSSHError,), {}))
    mods["ssh.key"].import_privkey_file = lambda *a, **k: None
    mods["ssh.key"].import_privkey_base64 = lambda *a, **k: None
    for name in ("HOST", "KNOWNHOSTS", "USER"):
        setattr(mods["ssh.options"], name, name)
    return mods


def _import_libssh():
    """Import ncclient.transport.libssh, stubbing ssh-python if it isn't installed.

    When stubs are used, they are removed from sys.modules afterwards so that
    no other test sees a fake ``ssh`` package or a libssh transport.
    """
    if HAVE_SSH_PYTHON:
        return importlib.import_module("ncclient.transport.libssh")
    had_attr = hasattr(ncclient.transport, "libssh")
    stubs = _stub_ssh_modules()
    saved = {name: sys.modules.get(name) for name in list(stubs) + ["ncclient.transport.libssh"]}
    sys.modules.update(stubs)
    sys.modules.pop("ncclient.transport.libssh", None)
    try:
        return importlib.import_module("ncclient.transport.libssh")
    finally:
        for name, mod in saved.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        if not had_attr and hasattr(ncclient.transport, "libssh"):
            delattr(ncclient.transport, "libssh")


libssh = _import_libssh() if SUPPORTED_PYTHON else None


class FakeChannel:
    """Records the thread of every call, like a libssh channel would need."""

    def __init__(self, incoming=b""):
        self.incoming = bytearray(incoming)
        self.written = bytearray()
        self.calls = []  # (method name, thread ident)
        self.eof = False
        self.closed = False
        self.read_error = None

    def _record(self, name):
        self.calls.append((name, threading.get_ident()))

    def poll(self):
        self._record("poll")
        return len(self.incoming)

    def read_nonblocking(self, size):
        self._record("read_nonblocking")
        if self.read_error is not None:
            raise self.read_error
        data = bytes(self.incoming[:size])
        del self.incoming[:size]
        return len(data), data

    def is_eof(self):
        self._record("is_eof")
        return self.eof and not self.incoming

    def is_open(self):
        self._record("is_open")
        return not self.closed

    def is_closed(self):
        self._record("is_closed")
        return self.closed

    def write(self, data):
        self._record("write")
        self.written += data
        return len(data), len(data)

    def close(self):
        self._record("close")
        self.closed = True

    def threads(self):
        return {ident for _, ident in self.calls}


@unittest.skipUnless(SUPPORTED_PYTHON, "libssh transport requires Python 3.10+")
class TestLibSSHSessionThreading(unittest.TestCase):

    def _session(self, channel):
        session = libssh.LibSSHSession(DefaultDeviceHandler())
        sock, self.peer = socket.socketpair()  # never readable: data comes via the channel
        self.addCleanup(self.peer.close)
        session._channel = channel
        session._socket = sock
        session._connected = True
        return session

    def _bounded(self, fn, timeout=10):
        """Run fn in a helper thread; fail (rather than hang) if it blocks."""
        errors, results = [], []

        def target():
            try:
                results.append(fn())
            except Exception as e:
                errors.append(e)

        worker = threading.Thread(target=target, daemon=True)
        worker.start()
        worker.join(timeout)
        self.assertFalse(worker.is_alive(), "%s() did not return within %ss" % (fn.__name__, timeout))
        if errors:
            raise errors[0]
        return results[0]

    def test_no_receiver_thread_is_created(self):
        session = libssh.LibSSHSession(DefaultDeviceHandler())
        self.assertFalse(hasattr(session, "_receiver_thread"))
        self.assertFalse(hasattr(session, "_receiver_loop"))

    def test_session_thread_is_sole_user_of_channel(self):
        channel = FakeChannel(incoming=SERVER_HELLO)
        session = self._session(channel)
        threads_before = set(threading.enumerate())

        session._post_connect(timeout=5)  # starts the session thread
        session_thread = session.ident
        # Idle for a few loop ticks: reads that return nothing must not end the session.
        time.sleep(0.5)
        self.assertTrue(session.is_alive())
        self.assertTrue(session.connected)
        self.assertEqual(set(threading.enumerate()) - threads_before, {session})

        self._bounded(session.close)  # called from a non-session thread

        self.assertFalse(session.is_alive())
        self.assertFalse(session.connected)
        self.assertIn(b"hello xmlns", channel.written)  # client hello sent via the channel
        self.assertEqual([name for name, _ in channel.calls].count("close"), 1)
        # Every channel operation, including close(), ran on the session thread.
        self.assertEqual(channel.threads(), {session_thread})
        self.assertNotIn(threading.get_ident(), channel.threads())
        self.assertEqual(len(channel.threads()), 1)

    def test_close_before_session_thread_started(self):
        channel = FakeChannel()
        session = self._session(channel)
        self._bounded(session.close)
        self.assertTrue(channel.closed)
        self.assertFalse(session.connected)
        self.assertIsNone(session._channel)

    def test_close_is_idempotent(self):
        session = self._session(FakeChannel())
        self._bounded(session.close)
        self._bounded(session.close)
        self.assertFalse(session.connected)

    def test_transport_read(self):
        channel = FakeChannel(incoming=b"abc")
        session = self._session(channel)
        self.assertEqual(self._bounded(session._transport_read), b"abc")
        # Nothing available yet (e.g. only SSH control traffic): not EOF.
        self.assertIsNone(self._bounded(session._transport_read))
        self.assertFalse(session._closing.is_set())
        # EOF from the server ends the session.
        channel.eof = True
        self.assertEqual(self._bounded(session._transport_read), b"")
        self.assertTrue(session._closing.is_set())

    def test_transport_read_when_closing(self):
        channel = FakeChannel(incoming=b"abc")
        session = self._session(channel)
        session._closing.set()
        self.assertTrue(session._transport_read_ready())
        self.assertEqual(self._bounded(session._transport_read), b"")
        self.assertNotIn("read_nonblocking", [name for name, _ in channel.calls])

    def test_transport_read_eof_exception(self):
        channel = FakeChannel()
        channel.read_error = libssh.LibSSHEOF()  # EOF raised, even if is_eof() doesn't say so
        session = self._session(channel)
        self.assertEqual(self._bounded(session._transport_read), b"")
        self.assertTrue(session._closing.is_set())

    def test_transport_read_channel_error(self):
        channel = FakeChannel()
        channel.read_error = libssh.LibSSHError()
        session = self._session(channel)
        self.assertEqual(self._bounded(session._transport_read), b"")
        # A channel error is an unexpected end of session, not a requested close.
        self.assertFalse(session._closing.is_set())

    def test_transport_read_ready(self):
        channel = FakeChannel()
        session = self._session(channel)
        self.assertFalse(session._transport_read_ready())
        channel.incoming += b"x"  # data buffered inside libssh, socket not readable
        self.assertTrue(session._transport_read_ready())


@unittest.skipUnless(SUPPORTED_PYTHON, "libssh transport requires Python 3.10+")
class TestLibSSHSessionConnect(unittest.TestCase):
    """connect() must surface libssh handshake failures as ncclient SSHError,
    like the paramiko transport does, instead of leaking ssh-python exceptions.
    """

    def _connect(self, side_effect):
        sock, peer = socket.socketpair()
        self.addCleanup(sock.close)
        self.addCleanup(peer.close)
        session = libssh.LibSSHSession(DefaultDeviceHandler())
        with mock.patch.object(libssh, "LSession") as mock_session_cls:
            mock_session_cls.return_value.connect.side_effect = side_effect
            with self.assertRaises(libssh.SSHError) as ctx:
                session.connect(host="127.0.0.1", username="user",
                                sock=sock, hostkey_verify=False)
        return ctx.exception

    def test_connect_handshake_failure_is_wrapped(self):
        error = libssh.LibSSHError("boom")
        wrapped = self._connect(error)
        self.assertIn("Negotiation failed", str(wrapped))
        self.assertIn("boom", str(wrapped))
        self.assertIs(wrapped.__cause__, error)

    def test_connect_handshake_eof_is_wrapped(self):
        # EOF is a sibling of ssh.exceptions.SSHError, not a subclass, yet a
        # handshake failure may raise it (handle_error_codes maps SSH_EOF).
        error = libssh.LibSSHEOF("eof")
        wrapped = self._connect(error)
        self.assertIn("Negotiation failed", str(wrapped))
        self.assertIn("eof", str(wrapped))
        self.assertIs(wrapped.__cause__, error)


@unittest.skipUnless(SUPPORTED_PYTHON and HAVE_SSH_PYTHON,
                     "requires ssh-python and Python 3.10+")
class TestLibSSHLargePayload(unittest.TestCase):
    """Regression test for #666: >2 MB edit-config over libssh hung or corrupted the stream.

    The server uses paramiko's default 2 MB channel window (as OpenSSH does), so
    this payload forces window adjustments while the request is being written.
    """

    PAYLOAD_SIZE = 5 * 1000 * 1000
    DEADLINE = 120

    def test_large_edit_config(self):
        from ncclient import manager

        server_script = os.path.join(os.path.dirname(__file__), "libssh_netconf_server.py")
        server = subprocess.Popen([sys.executable, server_script], stdout=subprocess.PIPE)
        self.addCleanup(server.wait, 10)
        self.addCleanup(server.kill)
        port = int(server.stdout.readline())

        result = {}

        def client():
            try:
                with manager.connect(host="127.0.0.1", port=port, username="user",
                                     password="password", hostkey_verify=False,
                                     allow_agent=False, use_libssh=True) as m:
                    m.timeout = 60
                    config = ('<config><x xmlns="urn:example:test">%s</x></config>'
                              % ("X" * self.PAYLOAD_SIZE))
                    result["ok"] = m.edit_config(target="candidate", config=config).ok
                result["closed"] = True
            except Exception as e:  # reported below
                result["error"] = e

        worker = threading.Thread(target=client, daemon=True)
        worker.start()
        worker.join(self.DEADLINE)
        self.assertFalse(worker.is_alive(), "libssh client hung with a large payload")
        self.assertNotIn("error", result, result.get("error"))
        self.assertTrue(result["ok"])
        self.assertTrue(result["closed"])


if __name__ == "__main__":
    unittest.main()
