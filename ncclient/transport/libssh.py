from __future__ import annotations

import base64
import hashlib
import logging
import os
import socket
import threading
from io import BytesIO as StringIO
from typing import Any, Callable

import paramiko

from ncclient._deprecation import positional_limit
from ncclient.capabilities import Capabilities
from ncclient.logging_ import SessionLoggerAdapter
from ncclient.transport.errors import AuthenticationError, SSHError, SSHUnknownHostError
from ncclient.transport.parser import DefaultXMLParser
from ncclient.transport.session import Session
from ssh.channel import Channel
from ssh.exceptions import AuthenticationDenied, ChannelOpenFailure, KeyImportError
from ssh.exceptions import BaseSSHError as LibSSHBaseError
from ssh.exceptions import EOF as LibSSHEOF
from ssh.exceptions import SSHError as LibSSHError
from ssh.key import import_privkey_file, import_privkey_base64
from ssh.options import HOST, KNOWNHOSTS, USER
from ssh.session import Session as LSession

logger = logging.getLogger("ncclient.transport.libssh")

PORT_NETCONF_DEFAULT = 830
BUF_SIZE = 4096


def default_unknown_host_cb(host: str, fingerprint: str) -> bool:
    """
    An unknown host callback returns True if it finds the key acceptable, and False if not. This default
    callback always returns False, which would lead to connect() raising a SSHUnknownHost exception. Supply
    another valid callback if you need to verify the host key programmatically.

    host - the hostname or IP address of the host
    fingerprint - hex string representing the host key fingerprint,
        colon-delimited e.g. "4b:69:6c:72:6f:79:20:77:61:73:20:68:65:72:65:21"
    """
    return False


class LibSSHSession(Session):
    """NETCONF session over libssh (ssh-python).

    **Provisional:** the libssh transport (this class, ``use_libssh=True`` and
    :func:`ncclient.manager.connect_libssh`) is not covered by ncclient's API
    stability guarantees and may change in any release.

    A libssh session must only be used by one thread at a time. Once the
    NETCONF session is established, the session thread (:meth:`run`) is the
    sole user of the libssh session and channel: it reads, writes and, on
    shutdown, closes them. Other threads only signal it via ``_closing``.
    """

    _buffer: StringIO
    _channel: Channel | None
    _closing: threading.Event
    _connected: bool
    _device_handler: Any
    _host: str | None
    _message_list: list
    _session: LSession | None
    _socket: socket.socket | None
    logger: SessionLoggerAdapter
    parser: DefaultXMLParser

    # Seconds close() waits for the session thread to exit.
    _CLOSE_JOIN_TIMEOUT = 60

    def __init__(self, device_handler):
        capabilities = Capabilities(device_handler.get_capabilities())
        Session.__init__(self, capabilities)
        self._host = None
        self._connected = False
        self._socket = None
        self._channel = None
        self._session = None
        self._buffer = StringIO()
        self._device_handler = device_handler
        self._message_list = []
        self._closing = threading.Event()
        self.parser = DefaultXMLParser(self)
        self.logger = SessionLoggerAdapter(logger, {"session": self})

    @positional_limit(2)
    def connect(
        self,
        host: str,
        port: int = PORT_NETCONF_DEFAULT,
        username: str | None = None,
        password: str | None = None,
        key_filename: str | None = None,
        key_base64: bytes | None = None,
        key_passphrase: bytes | None = None,
        allow_agent: bool = True,
        hostkey_verify: bool = True,
        hostkey_b64: str | None = None,
        timeout: int | None = None,
        unknown_host_cb: Callable = default_unknown_host_cb,
        bind_addr: str | None = None,
        sock: socket.socket | None = None,
        sock_fd: int | None = None,
        **kwargs,
    ):
        """
        Connect to the SSH server and establish a NETCONF session.

        Arguments after *host* and *port* should be passed by keyword. Passing
        them positionally is deprecated and will raise `TypeError` in ncclient 1.0.

        Note: Some arguments are not implemented due to limitations in the underlying libssh library
        in comparison to original paramiko library. These arguments are ignored.

        **Parameters:**
        - host: The hostname or IP address of the SSH server.
        - port: The port number to connect to (default is 830).
        - username: The username for authentication.
        - password: The password for authentication.
        - key_filename: Path to the private key file for public key authentication.
        - key_base64: Base64-encoded private key for public key authentication.
        - key_passphrase: Passphrase for the private key, if required.
        - allow_agent: Whether to use the SSH agent for authentication.
        - hostkey_verify: Whether to verify the server's host key.
        - hostkey_b64: Base64-encoded public key of the server for host key verification.
        - timeout: Timeout for the connection attempt.
        - unknown_host_cb: Callback function for handling unknown hosts.
        - bind_addr: Local address to bind the socket to.
        - sock: An existing socket object to use for the connection.
        - sock_fd: An existing socket file descriptor to use for the connection.
        """
        # not supported warnings
        for arg in kwargs.keys():
            self.logger.warning(f"Argument '{arg}' is not supported.")

        if not (host or sock_fd or sock):
            raise SSHError("Missing host, socket or socket fd")

        if sock_fd is None and sock is None:
            for i in socket.getaddrinfo(
                host, port, socket.AF_UNSPEC, socket.SOCK_STREAM
            ):
                af, socktype, proto, _, sa = i
                try:
                    sock = socket.socket(af, socktype, proto)
                except socket.error:
                    continue
                try:
                    if bind_addr:
                        sock.bind((bind_addr, 0))
                    sock.settimeout(timeout)
                    sock.connect(sa)
                except socket.error:
                    sock.close()
                    continue
                break

            else:
                raise SSHError(f"Could not open socket to {host}:{port}")

        elif sock_fd is not None:
            sock = socket.fromfd(int(sock_fd), socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)

        # If connecting fails from here on, e.g. because the host key is
        # refused, close the socket (and any channel) rather than leaking it.
        self._socket = sock
        try:
            self._open_session(host, port, username, password, key_filename,
                               key_base64, key_passphrase, allow_agent,
                               hostkey_verify, hostkey_b64, unknown_host_cb)
        except BaseException:
            self._close_channel()
            self._socket = None
            raise

        self._host = host
        self._connected = True
        self._post_connect()

    def _open_session(self, host, port, username, password, key_filename,
                      key_base64, key_passphrase, allow_agent, hostkey_verify,
                      hostkey_b64, unknown_host_cb):
        """Set up the libssh session on ``self._socket``: handshake, host key
        verification, authentication and the NETCONF channel."""
        if not username:
            username = os.getenv("USER") or os.getenv("LOGNAME") or "root"
        if not username:
            raise AuthenticationError(
                "Username must be provided or set in environment variables"
            )

        self._session = LSession()
        assert self._session is not None

        self._session.options_set(HOST, host)
        self._session.options_set(USER, username)
        self._session.options_set(KNOWNHOSTS, os.path.expanduser("~/.ssh/known_hosts"))
        self._session.options_set_port(port)
        # libssh closes the descriptor it is given: when a failed handshake
        # ends, or when a connected session is freed. Give it a duplicate of
        # its own, so it never closes the one self._socket owns (or, once
        # that is closed, an unrelated socket that has reused the number).
        self._session.set_socket(self._socket.dup().detach())
        try:
            self._session.connect()
        except LibSSHBaseError as e:
            raise SSHError(f"Negotiation failed: {e}") from e

        if hostkey_verify:
            is_known_host = False
            server_pubkey = self._session.get_server_publickey()
            server_pubkey_base64 = server_pubkey.export_pubkey_base64().decode()
            if hostkey_b64 is not None:
                # Check if the provided hostkey matches the server's public key
                if server_pubkey_base64 == hostkey_b64:
                    is_known_host = True
            else:
                # Check the known hosts file. ssh-python's is_server_known()
                # reduces libssh's result to a bool that is also True when
                # known_hosts holds a different key, or a key of a different
                # type, for the host (#686). Match the presented key here
                # instead, as the paramiko transport does.
                host_keys = paramiko.HostKeys()
                try:
                    host_keys.load(os.path.expanduser("~/.ssh/known_hosts"))
                except IOError:
                    pass
                server_key = base64.b64decode(server_pubkey_base64)
                is_known_host = any(
                    known_key.asbytes() == server_key
                    for lookup in (host, f"[{host}]:{port}")
                    for known_key in (host_keys.lookup(lookup) or {}).values()
                )

            def openssh_fingerprint_md5(base64_key: str) -> str:
                """
                Calculate md5 fingerprint of the base64-encoded public key.

                ### Parameters:
                - base64_key: Base64-encoded public key string.

                ### Returns:
                - Fingerprint as a colon-separated hex string.
                """
                key_bytes = base64.b64decode(base64_key)
                digest = hashlib.md5(key_bytes).hexdigest()
                fingerprint = ":".join(
                    digest[i : i + 2] for i in range(0, len(digest), 2)
                )
                return fingerprint

            if not is_known_host:
                fingerprint = openssh_fingerprint_md5(server_pubkey_base64)
                if not unknown_host_cb(host, fingerprint):
                    # If the host key is not known, raise an error
                    raise SSHUnknownHostError(host, fingerprint)

        def auth(
            sess: LSession,
            user: str,
            passwd: str | None,
            keyfile: str | None,
            keybase64: bytes | None,
            agent: bool,
            passphrase: bytes | None,
        ):
            """
            Authenticate the session using the provided credentials.

            ### Parameters:
            - sess: The SSH session object.
            - user: Username.
            - passwd: Password.
            - keyfile: Path to the private key file.
            - agent: Whether to use the SSH agent for authentication.
            - keybase64: Base64-encoded private key.
            - passphrase: Passphrase for the private key, if required.
            """
            if passphrase is None:
                passphrase = b""

            if user and passwd:
                try:
                    sess.userauth_password(user, passwd)
                    self.logger.debug(
                        "Password authentication successful for user %s", user
                    )
                    return
                except AuthenticationDenied:
                    self.logger.debug(
                        "Password authentication failed for user %s", user
                    )

            if keyfile:
                try:
                    privkey = import_privkey_file(keyfile)
                except KeyImportError:
                    self.logger.debug(
                        "Could not import private key from file %s", keyfile
                    )
                else:
                    try:
                        sess.userauth_publickey(privkey)
                        self.logger.debug(
                            "Public key authentication successful for user %s", user
                        )
                        return
                    except AuthenticationDenied:
                        self.logger.debug(
                            "Public key authentication failed for user %s", user
                        )

            if keybase64:
                try:
                    privkey = import_privkey_base64(keybase64, passphrase)
                except KeyImportError:
                    self.logger.debug("Could not import public key from base64 string")
                else:
                    try:
                        sess.userauth_publickey(privkey)
                        self.logger.debug(
                            "Public key authentication successful for user %s", user
                        )
                        return
                    except AuthenticationDenied:
                        self.logger.debug(
                            "Public key authentication failed for user %s", user
                        )

            if agent:
                try:
                    sess.userauth_agent(user)
                    self.logger.debug(
                        "Agent authentication successful for user %s", user
                    )
                    return
                except AuthenticationDenied:
                    self.logger.debug("Agent authentication failed for user %s", user)

            raise AuthenticationError(
                f"Authentication failed for user {user} on host {host}:{port}"
            )

        auth(
            self._session,
            username,
            password,
            key_filename,
            key_base64,
            allow_agent,
            key_passphrase,
        )

        try:
            self._channel = self._session.channel_new()
        except ChannelOpenFailure as e:
            raise SSHError(f"Could not open channel to {host}:{port}") from e

        assert self._channel is not None
        try:
            self._channel.open_session()
            self._channel.request_subsystem("netconf")
        except LibSSHError as e:
            handle_exception = self._device_handler.handle_connection_exceptions(self)
            if not handle_exception:
                raise SSHError(
                    f"Could not open NETCONF session on channel to {host}:{port}"
                ) from e

    def _send_ready(self):
        """
        Check if the session is ready to send data.

        ### Returns:
        - True if the session is connected and thus the channel is open, False otherwise.
        """
        assert self._channel is not None
        return self._channel.is_open()

    def _transport_read(self):
        """
        Read data from the SSH channel without blocking. Called only from the
        session thread.

        ### Returns:
        - The data read; or None if nothing is available yet (e.g. only SSH
          control traffic such as a window adjust arrived); or b"" at end of
          session (closing requested, EOF, or a channel error).
        """
        if self._closing.is_set():
            return b""
        assert self._channel is not None
        try:
            size, data = self._channel.read_nonblocking(BUF_SIZE)
        except LibSSHEOF:
            # EOF from the server. Don't set _closing: that marks a close we
            # requested, and the main loop must report this one as unexpected.
            return b""
        except LibSSHError:
            self.logger.error("Channel read error")
            return b""
        if size > 0:
            return data
        if self._channel.is_eof():
            # EOF from the server: an unexpected end of session (see above).
            return b""
        return None

    def _transport_read_ready(self):
        """
        Whether a read should be attempted without waiting on the socket:
        libssh may already hold channel data it read off the socket while
        handling another operation (e.g. a large write), or the session is
        closing and the main loop should be woken to exit.
        """
        if self._closing.is_set():
            return True
        assert self._channel is not None
        try:
            return self._channel.poll() != 0
        except (LibSSHEOF, LibSSHError):
            # Let _transport_read() report EOF or the error.
            return True

    def _transport_write(self, data: bytes) -> int:
        """
        Write data to the transport layer.

        ### Parameters:
        - data: The data to be sent over the transport layer.

        ### Returns:
        - The number of bytes written to the transport layer.
        """
        assert self._channel is not None
        res = self._channel.write(data)
        return res[0]

    def _transport_register(self, selector, event):
        """
        Register the SSH connection's socket with the selector for the specified event.

        ### Parameters:
        - selector: The selector to register the socket with.
        - event: The event type to register for (e.g., read, write).
        """
        selector.register(self._socket, event)

    def run(self):
        """
        Session thread main loop. The libssh channel and socket are closed
        here, in the session thread, once the loop exits.
        """
        try:
            super().run()
        finally:
            self._close_channel()

    def _close_channel(self):
        """
        Close the libssh channel and the socket. Must only be called by the
        session thread, or when the session thread is not running.
        """
        channel, self._channel = self._channel, None
        if channel is not None:
            try:
                if not channel.is_closed():
                    channel.close()
            except (LibSSHEOF, LibSSHError):
                self.logger.debug("Error closing channel", exc_info=True)
        # Free the libssh session now, closing its duplicate of the socket
        # (see _open_session()), rather than whenever it is garbage collected.
        del channel
        self._session = None
        if self._socket is not None:
            self._socket.close()

    def close(self):
        """
        Close the SSH session and clean up resources.

        When called from another thread, this only signals the session thread
        and waits for it to close the libssh channel itself, so the libssh
        session is never used by two threads at once.
        """
        self._closing.set()
        if self is not threading.current_thread():
            if self.is_alive():
                # The session thread closes the channel on its way out.
                self.join(self._CLOSE_JOIN_TIMEOUT)
                if self.is_alive():
                    # Don't close the channel from this thread: the libssh
                    # session isn't thread-safe. The session thread still
                    # closes it if it ever exits.
                    self.logger.warning(
                        "session thread still running %ss after close(); not waiting any longer",
                        self._CLOSE_JOIN_TIMEOUT)
            else:
                # The session thread was never started or has already exited.
                self._close_channel()
        self._connected = False

    @property
    def host(self):
        """
        Host this session is connected to, or None if not connected.
        """
        if self._connected:
            return self._host
        return None
