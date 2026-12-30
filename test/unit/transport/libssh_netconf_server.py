"""Minimal NETCONF-over-SSH server (paramiko), serving one connection.

Prints the listening port, then its base64 host key, on stdout, then serves a
single client: sends <hello> (base:1.0, base:1.1, :candidate), reads the client
<hello>, then answers every 1.1-framed <rpc> with <ok/>. After replying to <close-session/> it sends EOF and
closes the channel. Uses paramiko's default 2 MB channel window, like OpenSSH.

Accepts the password "password" and, if one is given as the only argument, the
public key with that base64 encoding.
"""
import re
import socket
import sys
import threading

import paramiko

HELLO = (b'<?xml version="1.0" encoding="UTF-8"?>'
         b'<hello xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"><capabilities>'
         b'<capability>urn:ietf:params:netconf:base:1.0</capability>'
         b'<capability>urn:ietf:params:netconf:base:1.1</capability>'
         b'<capability>urn:ietf:params:netconf:capability:candidate:1.0</capability>'
         b'</capabilities><session-id>42</session-id></hello>]]>]]>')
done = threading.Event()


class Server(paramiko.ServerInterface):
    def __init__(self, authorized_key):
        self.authorized_key = authorized_key

    def get_allowed_auths(self, username):
        return "password,publickey"

    def check_auth_password(self, username, password):
        return paramiko.AUTH_SUCCESSFUL if password == "password" else paramiko.AUTH_FAILED

    def check_auth_publickey(self, username, key):
        if key.get_base64() == self.authorized_key:
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def check_channel_request(self, kind, chanid):
        return paramiko.OPEN_SUCCEEDED


class Netconf(paramiko.SubsystemHandler):
    def start_subsystem(self, name, transport, channel):
        buf = bytearray()

        def fill():
            data = channel.recv(1 << 20)
            if not data:
                raise EOFError
            buf.extend(data)

        try:
            channel.sendall(HELLO)
            while b"]]>]]>" not in buf:
                fill()
            del buf[:buf.index(b"]]>]]>") + 6]
            while True:
                msg = bytearray()
                while True:
                    while True:
                        m = re.match(rb"\n#(\d+)\n|\n##\n", bytes(buf[:32]))
                        if m:
                            break
                        fill()
                    if m.group(0) == b"\n##\n":
                        del buf[:4]
                        break
                    n = int(m.group(1))
                    del buf[:m.end()]
                    while len(buf) < n:
                        fill()
                    msg += buf[:n]
                    del buf[:n]
                mid = re.search(rb'message-id="([^"]+)"', bytes(msg[:1000]))
                reply = (b'<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" '
                         b'message-id="%s"><ok/></rpc-reply>' % (mid.group(1) if mid else b""))
                channel.sendall(b"\n#%d\n%s\n##\n" % (len(reply), reply))
                if b"close-session" in msg[:2000]:
                    channel.shutdown_write()
                    channel.close()
                    return
        except EOFError:
            return
        finally:
            done.set()


def main():
    host_key = paramiko.RSAKey.generate(2048)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    print(listener.getsockname()[1], flush=True)
    print(host_key.get_base64(), flush=True)
    listener.settimeout(60)
    conn, _ = listener.accept()
    transport = paramiko.Transport(conn)
    transport.add_server_key(host_key)
    transport.set_subsystem_handler("netconf", Netconf)
    transport.start_server(server=Server(sys.argv[1] if len(sys.argv) > 1 else None))
    channel = transport.accept(30)  # keep a reference: paramiko closes channels on GC
    done.wait(120)
    del channel
    transport.close()


if __name__ == "__main__":
    sys.exit(main())
