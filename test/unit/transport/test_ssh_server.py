"""SSHSession against a real, in-process paramiko server: what users hit when
connecting fails, which mocks of paramiko can't show."""
import os
import re
import shutil
import socket
import tempfile
import threading
import unittest

import paramiko

from ncclient import manager
from ncclient.transport.errors import AuthenticationError, SSHError, SSHUnknownHostError

HELLO = (b'<hello xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"><capabilities>'
         b'<capability>urn:ietf:params:netconf:base:1.0</capability></capabilities>'
         b'<session-id>1</session-id></hello>]]>]]>')
REPLY = (b'<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="%s">'
         b'<ok/></rpc-reply>]]>]]>')
JUNOS_EXEC = b"xml-mode netconf need-trailer"
HOST_KEY = paramiko.ECDSAKey.generate()
CLIENT_KEY = paramiko.ECDSAKey.generate()


def _netconf(channel):
    """Speak NETCONF 1.0 on *channel*, answering every <rpc> with <ok/>."""
    buf = b''
    try:
        channel.sendall(HELLO)
        while True:
            while b']]>]]>' not in buf:
                data = channel.recv(65536)
                if not data:
                    return
                buf += data
            message, buf = buf.split(b']]>]]>', 1)
            id = re.search(rb'message-id="([^"]+)"', message)
            if id:
                channel.sendall(REPLY % id.group(1))
            if b'close-session' in message:
                return
    except (OSError, EOFError, paramiko.SSHException):
        pass
    finally:
        channel.close()


class _Server(paramiko.ServerInterface):
    """Accepts user "u" with password "pw", CLIENT_KEY, or keyboard-interactive
    "pw", as *auths* allows; serves NETCONF on the netconf subsystem unless
    *subsystem* is False, and on the exec command *exec_command*."""

    def __init__(self, auths="password", subsystem=True, exec_command=None):
        self.auths = auths
        self.subsystem = subsystem
        self.exec_command = exec_command

    def get_allowed_auths(self, username):
        return self.auths

    def check_auth_password(self, username, password):
        return paramiko.AUTH_SUCCESSFUL if password == "pw" else paramiko.AUTH_FAILED

    def check_auth_publickey(self, username, key):
        return paramiko.AUTH_SUCCESSFUL if key == CLIENT_KEY else paramiko.AUTH_FAILED

    def check_auth_interactive(self, username, submethods):
        return paramiko.InteractiveQuery("", "", ("Password: ", False))

    def check_auth_interactive_response(self, responses):
        return paramiko.AUTH_SUCCESSFUL if list(responses) == ["pw"] else paramiko.AUTH_FAILED

    def check_channel_request(self, kind, chanid):
        return paramiko.OPEN_SUCCEEDED

    def check_channel_subsystem_request(self, channel, name):
        if not (self.subsystem and name == "netconf"):
            return False
        threading.Thread(target=_netconf, args=(channel,), daemon=True).start()
        return True

    def check_channel_exec_request(self, channel, command):
        if command != self.exec_command:
            return False
        threading.Thread(target=_netconf, args=(channel,), daemon=True).start()
        return True


class TestSSHSessionAgainstServer(unittest.TestCase):

    def serve(self, server=None, ciphers=None):
        """Serve one connection with *server*; return the port."""
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        self.addCleanup(listener.close)
        transports = []
        self.addCleanup(lambda: [t.close() for t in transports])

        def run():
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            transport = paramiko.Transport(conn)
            transports.append(transport)
            if ciphers:
                transport.get_security_options().ciphers = ciphers
            transport.add_server_key(HOST_KEY)
            try:
                transport.start_server(server=server or _Server())
            except (paramiko.SSHException, EOFError, OSError):
                pass
        threading.Thread(target=run, daemon=True).start()
        return listener.getsockname()[1]

    def connect(self, port, **kwds):
        args = dict(host="127.0.0.1", port=port, username="u", password="pw", timeout=10,
                    hostkey_verify=False, allow_agent=False, look_for_keys=False)
        args.update(kwds)
        m = manager.connect_ssh(**args)
        self.addCleanup(m.close_session)
        return m

    def ssh_config(self, *known_hosts, **kwds):
        """An ssh_config file whose UserKnownHostsFile holds *known_hosts*."""
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        known_hosts_file = os.path.join(home, "known_hosts").replace(os.sep, "/")
        with open(known_hosts_file, "w") as f:
            f.write("".join(line + "\n" for line in known_hosts))
        config = os.path.join(home, "config")
        with open(config, "w") as f:
            f.write("Host %s\n  UserKnownHostsFile %s\n  ConnectTimeout 10\n  Compression yes\n"
                    % (kwds.get("host", "127.0.0.1"), known_hosts_file))
        return config

    def test_known_host_key(self):
        port = self.serve()
        config = self.ssh_config("[127.0.0.1]:%d %s %s" % (port, HOST_KEY.get_name(), HOST_KEY.get_base64()))
        m = self.connect(port, hostkey_verify=True, ssh_config=config, timeout=None, bind_addr="127.0.0.1")
        self.assertTrue(m.connected)

    def test_unknown_host_key_is_refused(self):
        port = self.serve()
        with self.assertRaises(SSHUnknownHostError) as cm:
            self.connect(port, hostkey_verify=True, ssh_config=self.ssh_config())
        self.assertEqual(cm.exception.host, "127.0.0.1")
        fingerprint = HOST_KEY.get_fingerprint().hex()
        self.assertEqual(cm.exception.fingerprint,
                         ":".join(fingerprint[i:i + 2] for i in range(0, len(fingerprint), 2)))

    def _call_home(self, known_hosts, unknown_host_cb=None):
        """A paramiko server dials into call_home() listening on 0.0.0.0;
        the peer address is 127.0.0.1. Returns the Manager or raises."""
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        transports = []
        self.addCleanup(lambda: [t.close() for t in transports])

        def device():
            for _ in range(100):
                try:
                    conn = socket.create_connection(("127.0.0.1", port), timeout=5)
                    break
                except OSError:
                    threading.Event().wait(0.05)
            else:
                return
            transport = paramiko.Transport(conn)
            transports.append(transport)
            transport.add_server_key(HOST_KEY)
            try:
                transport.start_server(server=_Server())
            except (paramiko.SSHException, EOFError, OSError):
                pass

        threading.Thread(target=device, daemon=True).start()
        kwds = {}
        if unknown_host_cb is not None:
            kwds["unknown_host_cb"] = unknown_host_cb
        m = manager.call_home(host="0.0.0.0", port=port, username="u", password="pw",
                              timeout=10, hostkey_verify=True,
                              ssh_config=self.ssh_config(*known_hosts, host="0.0.0.0"),
                              allow_agent=False, look_for_keys=False, **kwds)
        self.addCleanup(m.close_session)
        return m

    def test_call_home_known_hosts_matched_under_peer_address(self):
        # #729: the key is in known_hosts under the device's address
        # (127.0.0.1), not the listen address (0.0.0.0).
        line = "127.0.0.1 %s %s" % (HOST_KEY.get_name(), HOST_KEY.get_base64())
        m = self._call_home([line])
        self.assertTrue(m.connected)

    def test_call_home_unknown_host_reports_peer_address(self):
        seen = []
        with self.assertRaises(SSHUnknownHostError) as cm:
            self._call_home([], unknown_host_cb=lambda host, fp: seen.append(host) or False)
        self.assertEqual(seen, ["127.0.0.1"])
        self.assertEqual(cm.exception.host, "127.0.0.1")

    def test_netconf_subsystem_rejected(self):
        port = self.serve(_Server(subsystem=False))
        with self.assertRaisesRegex(SSHError, "unacceptable SSH subsystem name"):
            self.connect(port)

    def test_junos_falls_back_to_xml_mode(self):
        # A Junos device without "set system services netconf ssh" rejects the
        # subsystem; the Junos handler runs NETCONF over an exec channel instead.
        port = self.serve(_Server(subsystem=False, exec_command=JUNOS_EXEC))
        m = self.connect(port, device_params={"name": "junos"})
        self.assertTrue(m.connected)
        self.assertTrue(m.session()._channel.get_name().startswith("netconf-command-"))

    def test_connection_refused(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]  # nothing listens once it's closed
        with self.assertRaisesRegex(SSHError, "Could not open socket to 127.0.0.1:%d" % port):
            self.connect(port, timeout=5)

    def test_negotiation_failure(self):
        port = self.serve(ciphers=("aes256-ctr",))
        with self.assertRaisesRegex(SSHError, "Negotiation failed"):
            self.connect(port, disabled_algorithms={"ciphers": ["aes256-ctr"]})

    def test_key_filename(self):
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        key_file = os.path.join(home, "id_ecdsa")
        CLIENT_KEY.write_private_key_file(key_file)
        for key_filename in (key_file, [key_file]):
            with self.subTest(key_filename=key_filename):
                m = self.connect(self.serve(_Server(auths="publickey")), password=None,
                                 key_filename=key_filename)
                self.assertTrue(m.connected)

    def test_keyboard_interactive(self):
        def handler(responses):
            return lambda title, instructions, prompts: [responses] * len(prompts)

        m = self.connect(self.serve(_Server(auths="keyboard-interactive")), password=None,
                         auth_handler=handler("pw"))
        self.assertTrue(m.connected)
        with self.assertRaises(AuthenticationError):
            self.connect(self.serve(_Server(auths="keyboard-interactive")), password=None,
                         auth_handler=handler("wrong"))


if __name__ == "__main__":
    unittest.main()
