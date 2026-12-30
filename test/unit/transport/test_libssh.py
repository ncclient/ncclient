"""Tests for the libssh (ssh-python) transport.

A libssh session must only be used by one thread at a time. These tests check
that LibSSHSession confines every use of the libssh channel to the session
thread, including closing it (issue #666).

The unit tests run without ssh-python installed: the transport module is
imported against minimal stand-ins for the ``ssh`` package. The end-to-end
regression test needs the real ssh-python and is skipped otherwise.
"""
import base64
import gc
import importlib
import importlib.util
import io
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

import paramiko

from ncclient.devices.default import DefaultDeviceHandler
from ncclient.transport.errors import SessionCloseError
from ncclient.transport.session import SessionListener
import ncclient.transport

HAVE_SSH_PYTHON = importlib.util.find_spec("ssh") is not None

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


libssh = _import_libssh()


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

    def test_close_join_is_bounded(self):
        # A session thread that never exits must not hang close(), and the
        # channel must stay with that thread rather than be closed from here.
        channel = FakeChannel()
        session = self._session(channel)
        with mock.patch.object(session, "is_alive", return_value=True), \
                mock.patch.object(session, "join") as mock_join, \
                self.assertLogs("ncclient.transport.libssh", "WARNING") as logs:
            session.close()
        mock_join.assert_called_once_with(libssh.LibSSHSession._CLOSE_JOIN_TIMEOUT)
        self.assertIn("still running", logs.output[0])
        self.assertFalse(channel.closed)
        self.assertFalse(session.connected)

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
        # EOF from the server ends the session, but it isn't a requested close.
        channel.eof = True
        self.assertEqual(self._bounded(session._transport_read), b"")
        self.assertFalse(session._closing.is_set())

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
        self.assertFalse(session._closing.is_set())

    def test_server_eof_is_reported_as_unexpected_close(self):
        # A server that drops the session must fail pending RPCs with
        # SessionCloseError, not end the loop as if close() had been called.
        channel = FakeChannel(incoming=SERVER_HELLO)
        session = self._session(channel)
        errors = []

        class Listener(SessionListener):
            def callback(self, root, raw):
                pass

            def errback(self, ex):
                errors.append(ex)

        session.add_listener(Listener())
        session._post_connect(timeout=5)
        channel.eof = True
        self.peer.send(b"x")  # the EOF packet makes the socket readable
        session.join(10)
        self.assertFalse(session.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], SessionCloseError)
        self.assertFalse(session.connected)
        self.assertTrue(channel.closed)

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


class TestLibSSHSessionConnect(unittest.TestCase):
    """connect() must surface libssh handshake failures as ncclient SSHError,
    like the paramiko transport does, instead of leaking ssh-python exceptions.
    """

    def _connect(self, side_effect, **kwargs):
        sock, peer = socket.socketpair()
        self.addCleanup(sock.close)
        self.addCleanup(peer.close)
        self.sock = sock
        session = libssh.LibSSHSession(DefaultDeviceHandler())
        with mock.patch.object(libssh, "LSession") as mock_session_cls:
            mock_session_cls.return_value.connect.side_effect = side_effect
            with self.assertRaises(libssh.SSHError) as ctx:
                session.connect(host="127.0.0.1", username="user",
                                sock=sock, hostkey_verify=False, **kwargs)
        return ctx.exception

    def test_connect_handshake_failure_is_wrapped(self):
        error = libssh.LibSSHError("boom")
        wrapped = self._connect(error)
        self.assertIn("Negotiation failed", str(wrapped))
        self.assertIn("boom", str(wrapped))
        self.assertIs(wrapped.__cause__, error)

    def test_handshake_failure_closes_socket(self):
        self._connect(libssh.LibSSHError("boom"))
        self.assertEqual(self.sock.fileno(), -1)

    def test_unsupported_argument_warning(self):
        with self.assertLogs("ncclient.transport.libssh", "WARNING") as logs:
            self._connect(libssh.LibSSHError("boom"), look_for_keys=False)
        self.assertIn("Argument 'look_for_keys' is not supported.", logs.output[0])

    def test_connect_with_sock_fd_prints_nothing(self):
        sock, peer = socket.socketpair()
        self.addCleanup(sock.close)
        self.addCleanup(peer.close)
        session = libssh.LibSSHSession(DefaultDeviceHandler())
        with mock.patch.object(libssh, "LSession") as mock_session_cls, \
                mock.patch("sys.stdout", new_callable=io.StringIO) as stdout:
            mock_session_cls.return_value.connect.side_effect = libssh.LibSSHError("boom")
            with self.assertRaises(libssh.SSHError):
                session.connect(host="127.0.0.1", username="user",
                                sock_fd=sock.fileno(), hostkey_verify=False)
        self.assertEqual(stdout.getvalue(), "")

    def test_connect_handshake_eof_is_wrapped(self):
        # EOF is a sibling of ssh.exceptions.SSHError, not a subclass, yet a
        # handshake failure may raise it (handle_error_codes maps SSH_EOF).
        error = libssh.LibSSHEOF("eof")
        wrapped = self._connect(error)
        self.assertIn("Negotiation failed", str(wrapped))
        self.assertIn("eof", str(wrapped))
        self.assertIs(wrapped.__cause__, error)

    def test_connection_refused(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        listener.close()  # nothing listens on port now
        session = libssh.LibSSHSession(DefaultDeviceHandler())
        with self.assertRaisesRegex(libssh.SSHError, "Could not open socket to 127.0.0.1:%d" % port):
            session.connect(host="127.0.0.1", port=port, username="user", bind_addr="127.0.0.1")


def _known_hosts_home(test, lines):
    """Point ~/.ssh/known_hosts at a temp file holding *lines* (None: no file)."""
    home = tempfile.mkdtemp()
    test.addCleanup(shutil.rmtree, home, ignore_errors=True)
    if lines is not None:
        os.makedirs(os.path.join(home, ".ssh"))
        with open(os.path.join(home, ".ssh", "known_hosts"), "w") as f:
            f.write("".join(line + "\n" for line in lines))
    expanduser = os.path.expanduser
    patcher = mock.patch.object(
        os.path, "expanduser",
        side_effect=lambda p: os.path.join(home, p[2:]) if p.startswith("~/") else expanduser(p))
    patcher.start()
    test.addCleanup(patcher.stop)


def _known_hosts_line(host, key):
    return "%s %s %s" % (host, key.get_name(), key.get_base64())


class TestLibSSHHostKeyVerification(unittest.TestCase):
    """#686: known_hosts verification must only accept the server's actual key.

    ssh-python's is_server_known() also returns True when known_hosts holds a
    different key, or a key of a different type, for the host. The fake libssh
    session returns True throughout, so these tests show that the outcome
    depends only on the key actually presented.
    """

    # Any ed25519 public key: stored for the host while the server presents RSA.
    OTHER_TYPE_KEY_LINE = "[127.0.0.1]:830 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIMc/9uzLY7YHLKP7auAW+qScq9NgA/z7TALYebMelBt/"

    @classmethod
    def setUpClass(cls):
        cls.server_key = paramiko.RSAKey.generate(1024)
        cls.other_key = paramiko.RSAKey.generate(1024)

    def _connect(self, unknown_host_cb):
        sock, peer = socket.socketpair()
        self.addCleanup(sock.close)
        self.addCleanup(peer.close)
        self.sock = sock
        session = libssh.LibSSHSession(DefaultDeviceHandler())
        with mock.patch.object(libssh, "LSession") as mock_session_cls:
            lsession = mock_session_cls.return_value
            lsession.is_server_known.return_value = True
            lsession.get_server_publickey.return_value.export_pubkey_base64.return_value = (
                self.server_key.get_base64().encode())
            # No credentials and no agent: getting as far as authentication
            # (AuthenticationError) means the host key was accepted.
            session.connect(host="127.0.0.1", username="user", sock=sock,
                            allow_agent=False, unknown_host_cb=unknown_host_cb)

    def assertRejected(self):
        cb = mock.Mock(return_value=False)
        with self.assertRaises(libssh.SSHUnknownHostError):
            self._connect(cb)
        cb.assert_called_once()
        self.assertEqual(cb.call_args[0][0], "127.0.0.1")

    def assertAccepted(self):
        cb = mock.Mock(return_value=False)
        with self.assertRaises(libssh.AuthenticationError):
            self._connect(cb)
        cb.assert_not_called()

    def test_missing_known_hosts_calls_unknown_host_cb(self):
        _known_hosts_home(self, None)
        self.assertRejected()

    def test_host_not_in_known_hosts_calls_unknown_host_cb(self):
        _known_hosts_home(self, [_known_hosts_line("192.0.2.1", self.server_key)])
        self.assertRejected()

    def test_changed_key_is_rejected(self):
        _known_hosts_home(self, [_known_hosts_line("[127.0.0.1]:830", self.other_key)])
        self.assertRejected()

    def test_key_of_other_type_is_rejected(self):
        _known_hosts_home(self, [self.OTHER_TYPE_KEY_LINE])
        self.assertRejected()

    def test_matching_key_with_port_is_accepted(self):
        _known_hosts_home(self, [_known_hosts_line("[127.0.0.1]:830", self.server_key)])
        self.assertAccepted()

    def test_matching_key_bare_host_is_accepted(self):
        _known_hosts_home(self, [_known_hosts_line("127.0.0.1", self.server_key)])
        self.assertAccepted()

    def test_refused_host_key_closes_socket(self):
        _known_hosts_home(self, None)
        self.assertRejected()
        self.assertEqual(self.sock.fileno(), -1)

    def test_failed_authentication_closes_socket(self):
        _known_hosts_home(self, [_known_hosts_line("[127.0.0.1]:830", self.server_key)])
        self.assertAccepted()
        self.assertEqual(self.sock.fileno(), -1)

    def test_unknown_host_cb_can_accept(self):
        _known_hosts_home(self, None)
        cb = mock.Mock(return_value=True)
        with self.assertRaises(libssh.AuthenticationError):
            self._connect(cb)
        cb.assert_called_once()


@unittest.skipUnless(HAVE_SSH_PYTHON, "requires ssh-python")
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



@unittest.skipUnless(HAVE_SSH_PYTHON, "requires ssh-python")
class TestLibSSHHostKeyVerificationEndToEnd(unittest.TestCase):
    """#686 against a real server: a changed or unknown host key must be refused."""

    DEADLINE = 60

    def _start_server(self, known_hosts):
        """Start the test server; *known_hosts* maps its port and key to lines. Returns the port."""
        server_script = os.path.join(os.path.dirname(__file__), "libssh_netconf_server.py")
        server = subprocess.Popen([sys.executable, server_script], stdout=subprocess.PIPE)
        self.addCleanup(server.stdout.close)
        self.addCleanup(server.wait, 10)
        self.addCleanup(server.kill)
        port = int(server.stdout.readline())
        server_key = paramiko.RSAKey(data=base64.b64decode(server.stdout.readline()))
        _known_hosts_home(self, known_hosts(port, server_key))
        return port

    def _connect(self, known_hosts):
        """Connect with hostkey_verify=True; *known_hosts* maps the server key to lines."""
        from ncclient import manager

        port = self._start_server(known_hosts)
        result = {}

        def client():
            try:
                with manager.connect(host="127.0.0.1", port=port, username="user",
                                     password="password", hostkey_verify=True,
                                     allow_agent=False, use_libssh=True) as m:
                    result["ok"] = m.discard_changes().ok
            except Exception as e:  # inspected by the caller
                result["error"] = e

        worker = threading.Thread(target=client, daemon=True)
        worker.start()
        worker.join(self.DEADLINE)
        self.assertFalse(worker.is_alive(), "libssh client hung")
        return result

    def test_missing_known_hosts_is_refused(self):
        result = self._connect(lambda port, key: None)
        self.assertIsInstance(result.get("error"), libssh.SSHUnknownHostError, result)

    def test_changed_key_is_refused(self):
        other = paramiko.RSAKey.generate(1024)
        result = self._connect(
            lambda port, key: [_known_hosts_line("[127.0.0.1]:%d" % port, other)])
        self.assertIsInstance(result.get("error"), libssh.SSHUnknownHostError, result)

    def assertDoesNotCloseReusedDescriptor(self, use_session):
        """libssh closes the descriptor it was given when its session is freed.
        If that were the descriptor ncclient's socket owns, and ncclient had
        already closed it, an unrelated socket that has since reused the
        number would be closed under its owner.
        """
        session = libssh.LibSSHSession(DefaultDeviceHandler())
        use_session(session)
        bystander = socket.socket()  # reuses the lowest free descriptor number
        self.addCleanup(bystander.close)
        del session
        gc.collect()
        os.fstat(bystander.fileno())  # raises EBADF if libssh closed it

    def test_refused_connection_does_not_close_reused_descriptor(self):
        port = self._start_server(lambda port, key: None)

        def refused(session):
            with self.assertRaises(libssh.SSHUnknownHostError):
                session.connect(host="127.0.0.1", port=port, username="user",
                                password="password", hostkey_verify=True, allow_agent=False)

        self.assertDoesNotCloseReusedDescriptor(refused)

    def test_closed_session_does_not_close_reused_descriptor(self):
        port = self._start_server(
            lambda port, key: [_known_hosts_line("[127.0.0.1]:%d" % port, key)])

        def connect_and_close(session):
            session.connect(host="127.0.0.1", port=port, username="user",
                            password="password", hostkey_verify=True, allow_agent=False)
            session.close()

        self.assertDoesNotCloseReusedDescriptor(connect_and_close)

    def test_known_key_connects(self):
        result = self._connect(
            lambda port, key: [_known_hosts_line("[127.0.0.1]:%d" % port, key)])
        self.assertNotIn("error", result, result.get("error"))
        self.assertTrue(result["ok"])


@unittest.skipUnless(HAVE_SSH_PYTHON, "requires ssh-python")
class TestLibSSHAuthenticationEndToEnd(unittest.TestCase):
    """Authentication over libssh against a real server, which accepts the
    password "password" and the key ``key``. connect() tries the password, the
    key file, the base64 key and the agent in turn, until one is accepted.
    The server's host key is verified with *hostkey_b64*.
    """

    DEADLINE = 60

    @classmethod
    def setUpClass(cls):
        cls.key = paramiko.ECDSAKey.generate()
        cls.other_key = paramiko.ECDSAKey.generate()

    def key_file(self, key):
        """Write *key* to a private key file; return its path."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        path = os.path.join(tmp, "id_ecdsa")
        key.write_private_key_file(path)
        return path

    def key_base64(self, key):
        """*key* as key_base64 takes it: the contents of its private key file."""
        with open(self.key_file(key), "rb") as f:
            return f.read()

    def connect(self, **kwargs):
        """Connect to a new server with *kwargs* and do a discard-changes.
        Returns whether it succeeded, or raises what connecting raised."""
        from ncclient import manager

        server_script = os.path.join(os.path.dirname(__file__), "libssh_netconf_server.py")
        server = subprocess.Popen([sys.executable, server_script, self.key.get_base64()],
                                  stdout=subprocess.PIPE)
        self.addCleanup(server.stdout.close)
        self.addCleanup(server.wait, 10)
        self.addCleanup(server.kill)
        port = int(server.stdout.readline())
        host_key = server.stdout.readline().decode().strip()
        kwargs = dict(dict(host="127.0.0.1", port=port, username="user", hostkey_b64=host_key,
                           allow_agent=False, use_libssh=True), **kwargs)
        result = {}

        def client():
            try:
                with manager.connect(**kwargs) as m:
                    result["ok"] = m.discard_changes().ok
            except Exception as e:  # raised below
                result["error"] = e

        worker = threading.Thread(target=client, daemon=True)
        worker.start()
        worker.join(self.DEADLINE)
        self.assertFalse(worker.is_alive(), "libssh client hung")
        if "error" in result:
            raise result["error"]
        return result["ok"]

    def test_key_filename(self):
        self.assertTrue(self.connect(key_filename=self.key_file(self.key)))

    def test_key_base64(self):
        self.assertTrue(self.connect(key_base64=self.key_base64(self.key)))

    def test_wrong_password_falls_back_to_key(self):
        self.assertTrue(self.connect(password="wrong", key_filename=self.key_file(self.key)))

    def test_bad_key_file_falls_back_to_base64_key(self):
        self.assertTrue(self.connect(key_filename=self.key_file(self.other_key),
                                     key_base64=self.key_base64(self.key)))

    def test_every_credential_refused(self):
        for credentials in (
                # Keys the server doesn't accept.
                dict(key_filename=self.key_file(self.other_key),
                     key_base64=self.key_base64(self.other_key)),
                # Keys that can't be read.
                dict(key_filename=os.path.join(tempfile.gettempdir(), "no-such-key"),
                     key_base64=b"not a key")):
            with self.subTest(credentials=sorted(credentials)):
                with self.assertRaisesRegex(libssh.AuthenticationError,
                                            "Authentication failed for user user"):
                    self.connect(password="wrong", **credentials)

    def test_wrong_host_key_is_refused(self):
        with self.assertRaises(libssh.SSHUnknownHostError):
            self.connect(password="password", hostkey_b64=self.other_key.get_base64())


if __name__ == "__main__":
    unittest.main()
