# Copyright 2009 Shikhar Bhushan
# Copyright 2011 Leonidas Poulopoulos
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
This module is a thin layer of abstraction around the library.
It exposes all core functionality.
"""

from ncclient import operations
from ncclient._deprecation import warn_deprecated
from ncclient import transport
import socket
import logging
import functools

from ncclient.xml_ import new_ele, sub_ele
# Until 1.0 gives this module an __all__, ``from ncclient.manager import *`` also
# exports the names of ncclient.xml_ (see api_stability.rst): keep re-exporting them.
from ncclient.xml_ import *  # noqa: F401,F403

logger = logging.getLogger('ncclient.manager')

OPERATIONS = {
    "get": operations.Get,
    "get_config": operations.GetConfig,
    "get_data": operations.GetData,
    "get_schema": operations.GetSchema,
    "dispatch": operations.Dispatch,
    "edit_config": operations.EditConfig,
    "copy_config": operations.CopyConfig,
    "validate": operations.Validate,
    "commit": operations.Commit,
    "discard_changes": operations.DiscardChanges,
    "cancel_commit": operations.CancelCommit,
    "delete_config": operations.DeleteConfig,
    "lock": operations.Lock,
    "unlock": operations.Unlock,
    "create_subscription": operations.CreateSubscription,
    "establish_subscription": operations.EstablishSubscription,
    "modify_subscription": operations.ModifySubscription,
    "delete_subscription": operations.DeleteSubscription,
    "kill_subscription": operations.KillSubscription,
    "close_session": operations.CloseSession,
    "kill_session": operations.KillSession,
    "poweroff_machine": operations.PoweroffMachine,
    "reboot_machine": operations.RebootMachine,
    "rpc": operations.GenericRPC,
}

"""
Dictionary of base method names and corresponding :class:`~ncclient.operations.RPC`
subclasses. It is used to lookup operations, e.g. `get_config` is mapped to
:class:`~ncclient.operations.GetConfig`. It is thus possible to add additional
operations to the :class:`Manager` API.
"""


def make_device_handler(device_params, ignore_errors=None):
    """
    Create a device handler object that provides device specific parameters and
    functions, which are called in various places throughout our code.

    If no device_params are defined or the "name" in the parameter dict is not
    known then a default handler will be returned.

    """
    if device_params is None:
        device_params = {}

    handler = device_params.get('handler', None)
    if handler:
        return handler(device_params, ignore_errors)

    device_name = device_params.get("name", "default")
    # Attempt to import device handler class. All device handlers are
    # in a module called "ncclient.devices.<devicename>" and in a class named
    # "<devicename>DeviceHandler", with the first letter capitalized.
    class_name          = "%sDeviceHandler" % device_name.capitalize()
    devices_module_name = "ncclient.devices.%s" % device_name
    dev_module_obj      = __import__(devices_module_name)
    handler_module_obj  = getattr(getattr(dev_module_obj, "devices"), device_name)
    class_obj           = getattr(handler_module_obj, class_name)
    handler_obj         = class_obj(device_params, ignore_errors)
    return handler_obj


def _extract_device_params(kwds):
    device_params = kwds.pop("device_params", None)

    return device_params

def _extract_errors_params(kwds):
    errors_params = kwds.pop("errors_params", {})
    return (
        errors_params.get("ignore_errors", []),
        errors_params.get("raise_mode", operations.RaiseMode.ALL)
    )

def _extract_manager_params(kwds):
    manager_params = kwds.pop("manager_params", {})

    # To maintain backward compatibility
    if 'timeout' not in manager_params and 'timeout' in kwds:
        manager_params['timeout'] = kwds['timeout']
    return manager_params

def _extract_nc_params(kwds):
    nc_params = kwds.pop("nc_params", {})

    return nc_params

def _extract_disconnect_listener(kwds):
    listener = kwds.pop("disconnect_listener", None)
    if listener is not None and not isinstance(listener, transport.SessionDisconnectListener):
        raise TypeError("disconnect_listener must be a SessionDisconnectListener, not %s"
                        % type(listener).__name__)
    return listener

def connect_ssh(*args, **kwds):
    """Initialize a :class:`Manager` over the SSH transport.
    For documentation of arguments see :meth:`ncclient.transport.SSHSession.connect`.

    The underlying :class:`ncclient.transport.SSHSession` is created with
    :data:`CAPABILITIES`. All the provided arguments are passed directly to its
    implementation of :meth:`~ncclient.transport.SSHSession.connect`.

    To customize the :class:`Manager`, add a `manager_params` dictionary in connection
    parameters (e.g. `manager_params={'timeout': 60}` for a bigger RPC timeout parameter)

    To invoke advanced vendor related operation add
    `device_params={'name': '<vendor_alias>'}` in connection parameters. See
    :ref:`device_handlers` for the names.

    A custom device handler can be provided with
    `device_params={'handler':<handler class>}` in connection parameters.

    To specify errors to be be ignored in the RPC reply add
    `errors_params={'ignore_errors': ['error pattern to ignore']}` in connection parameters.

    To control the error raising mode add `raise_mode` in the `errors_params`
    (e.g. `errors_params={'raise_mode': 0}` for ignoring all RPC errors)
    See :class:`ncclient.operations.rpc.RaiseMode` for valid values of `raise_mode`

    To be told when the session is closed unexpectedly, e.g. by the server
    or by a network failure, pass a
    :class:`~ncclient.transport.SessionDisconnectListener` as
    `disconnect_listener`. See :ref:`disconnect_listener`.

    """
    # Extract device/manager/netconf parameter dictionaries, if they were passed into this function.
    # Remove them from kwds (which should keep only session.connect() parameters).
    device_params = _extract_device_params(kwds)
    manager_params = _extract_manager_params(kwds)
    nc_params = _extract_nc_params(kwds)
    disconnect_listener = _extract_disconnect_listener(kwds)
    ignore_errors, raise_mode = _extract_errors_params(kwds)
    manager_params["raise_mode"] = raise_mode

    device_handler = make_device_handler(device_params, ignore_errors)
    device_handler.add_additional_ssh_connect_params(kwds)
    device_handler.add_additional_netconf_params(nc_params)
    session = transport.SSHSession(device_handler)
    session._disconnect_listener = disconnect_listener

    try:
       session.connect(*args, **kwds)
    except Exception as ex:
        if session.transport:
            session.close()
        raise
    return Manager(session, device_handler, **manager_params)

def connect_libssh(*args, **kwargs):
    """Initialize a :class:`Manager` over the LibSSH transport.

    **Provisional:** the libssh transport is not covered by ncclient's API
    stability guarantees and may change in any release.

    Needs the optional ssh-python package (``pip install ncclient[libssh]``);
    raises :exc:`ValueError` without it. Takes the arguments of
    :meth:`ncclient.transport.libssh.LibSSHSession.connect`, plus the
    `device_params`, `manager_params`, `nc_params` and `errors_params`
    dictionaries and the `disconnect_listener` described for
    :func:`connect_ssh`. Arguments the libssh
    transport doesn't support are logged and ignored.
    ``connect(..., use_libssh=True)`` is the same as calling this.
    """
    if not hasattr(transport, 'libssh'):
        raise ValueError("LibSSH transport is not available, install 'ssh-python' package.")

    device_params = _extract_device_params(kwargs)
    manager_params = _extract_manager_params(kwargs)
    nc_params = _extract_nc_params(kwargs)
    disconnect_listener = _extract_disconnect_listener(kwargs)
    ignore_errors, raise_mode = _extract_errors_params(kwargs)
    manager_params["raise_mode"] = raise_mode

    device_handler = make_device_handler(device_params, ignore_errors)
    device_handler.add_additional_ssh_connect_params(kwargs)
    device_handler.add_additional_netconf_params(nc_params)
    session = transport.libssh.LibSSHSession(device_handler)
    session._disconnect_listener = disconnect_listener

    session.connect(*args, **kwargs)
    return Manager(session, device_handler, **manager_params)

def connect_tls(*args, **kwargs):
    """Initialize a :class:`Manager` over the TLS transport (:rfc:`7589`).

    Takes the arguments of :meth:`ncclient.transport.tls.TLSSession.connect`,
    plus the `device_params`, `manager_params`, `nc_params` and
    `errors_params` dictionaries and the `disconnect_listener` described for
    :func:`connect_ssh`::

        m = manager.connect_tls(host="router", port=6513, certfile="client.pem",
                                keyfile="client.key", ca_certs="ca.pem")
    """
    device_params = _extract_device_params(kwargs)
    manager_params = _extract_manager_params(kwargs)
    nc_params = _extract_nc_params(kwargs)
    disconnect_listener = _extract_disconnect_listener(kwargs)
    ignore_errors, raise_mode = _extract_errors_params(kwargs)
    manager_params["raise_mode"] = raise_mode

    device_handler = make_device_handler(device_params, ignore_errors)
    device_handler.add_additional_netconf_params(nc_params)
    session = transport.TLSSession(device_handler)
    session._disconnect_listener = disconnect_listener

    session.connect(*args, **kwargs)

    return Manager(session, device_handler, **manager_params)

def connect_uds(*args, **kwargs):
    """Initialize a :class:`Manager` over a Unix domain socket, for a NETCONF
    server on the same machine. Not available on Windows.

    Takes the arguments of
    :meth:`ncclient.transport.unixSocket.UnixSocketSession.connect` (*path*
    and *timeout*), plus the `device_params`, `manager_params`, `nc_params`
    and `errors_params` dictionaries and the `disconnect_listener` described
    for :func:`connect_ssh`::

        m = manager.connect_uds(path="/var/run/netconf.sock")
    """
    device_params = _extract_device_params(kwargs)
    manager_params = _extract_manager_params(kwargs)
    nc_params = _extract_nc_params(kwargs)
    disconnect_listener = _extract_disconnect_listener(kwargs)
    ignore_errors, raise_mode = _extract_errors_params(kwargs)
    manager_params["raise_mode"] = raise_mode

    device_handler = make_device_handler(device_params, ignore_errors)
    device_handler.add_additional_netconf_params(nc_params)
    session = transport.UnixSocketSession(device_handler)
    session._disconnect_listener = disconnect_listener

    session.connect(*args, **kwargs)

    return Manager(session, device_handler, **manager_params)

def connect_ioproc(*args, **kwds):
    """Initialize a :class:`Manager` for a script running on a Junos device,
    talking to the local NETCONF process directly instead of over SSH.

    Needs ``device_params={'name': 'junos', 'local': True}``. It's usually
    reached through :func:`connect` with ``host='localhost'``.
    `disconnect_listener` is not supported and raises :exc:`TypeError`.
    """
    if _extract_disconnect_listener(kwds) is not None:
        raise TypeError("connect_ioproc() does not support disconnect_listener")
    device_params = _extract_device_params(kwds)
    manager_params = _extract_manager_params(kwds)
    ignore_errors, raise_mode = _extract_errors_params(kwds)
    manager_params["raise_mode"] = raise_mode

    if device_params:
        import_string = 'ncclient.transport.third_party.'
        import_string += device_params['name'] + '.ioproc'
        third_party_import = __import__(import_string, fromlist=['IOProc'])

    device_handler = make_device_handler(device_params, ignore_errors)

    session = third_party_import.IOProc(device_handler)
    session.connect()

    return Manager(session, device_handler, **manager_params)


def connect(*args, **kwds):
    """Initialize a :class:`Manager`, choosing the transport from the arguments.

    This is the usual entry point. It takes the arguments of
    :func:`connect_ssh` (paramiko SSH, the default), plus:

    * ``use_libssh=True``: use the provisional libssh transport instead
      (:func:`connect_libssh`);
    * ``host='localhost'`` with ``device_params={'name': 'junos', 'local': True}``:
      Junos on-box I/O (:func:`connect_ioproc`).

    *host* may be passed by keyword or positionally.
    """
    host = kwds["host"] if "host" in kwds else (args[0] if args else None)
    device_params = kwds.get('device_params', {})
    if host == 'localhost' and device_params.get('name') == 'junos' \
            and device_params.get('local'):
        return connect_ioproc(*args, **kwds)
    elif kwds.pop("use_libssh", False):
        return connect_libssh(*args, **kwds)
    else:
        return connect_ssh(*args, **kwds)

def call_home(*args, **kwds):
    """Wait for a NETCONF server to call home (:rfc:`8071`), then initialize a
    :class:`Manager` over SSH on that connection.

    Listens on the local address *host* and *port* (default 4334) for a
    single incoming connection, waiting up to *timeout* seconds (default 10).
    The accepted socket and the remaining arguments then go to
    :func:`connect_ssh`.

    The listener takes the first connection it gets, from anyone, so the host
    key check is all that tells the device from an impostor. Pin the device's
    key with *hostkey_b64*, the base64 part of its SSH host public key (as in a
    :file:`known_hosts` line)::

        m = manager.call_home(host="0.0.0.0", port=4334, username="admin",
                              password="admin",
                              hostkey_b64="AAAAC3NzaC1lZDI1NTE5AAAA...")

    Without *hostkey_b64*, the key is checked against :file:`known_hosts`
    under the connecting device's address (the peer IP from ``accept()``,
    plain-host form only, since its source port is ephemeral), and that
    address is what *unknown_host_cb* and
    :exc:`~ncclient.transport.SSHUnknownHostError` report. *host* and *port*
    remain the listening address: they are what gets bound, and *ssh_config*
    ``Host`` matching stays keyed to *host*. Keying identity to a source IP
    is weak behind NAT or with shared or dynamic addresses, so pinning with
    *hostkey_b64* stays the recommended option. Never pass
    ``hostkey_verify=False``: whoever connects first, impostor or not, is sent
    the credentials.

    Each call accepts one connection, so a stray peer can also take the slot
    meant for the device. Firewall the port to the devices you expect.
    """
    host = kwds["host"]
    port = kwds.get("port", 4334)
    srv_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # Allow the listening port to be re-bound immediately. Without SO_REUSEADDR a
    # failed call-home attempt (e.g. the server RSTs the connection) can leave the
    # address in TIME_WAIT/listening state and the next attempt fails with EADDRINUSE.
    srv_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv_socket.bind((host, port))
        srv_socket.settimeout(kwds.get("timeout", 10))
        srv_socket.listen()
        sock, remote_host = srv_socket.accept()
    finally:
        # The listening socket has served its purpose once a connection has been
        # accepted (call-home is single-shot). Always close it so a failed attempt
        # does not leak the bound port and block subsequent retries.
        srv_socket.close()
    logger.info('Callhome connection initiated from remote host {0}'.format(remote_host))
    kwds['sock'] = sock
    # accept() returns (ip, port); verify the host key against the device's
    # address, not the listen address in host/port (#729).
    kwds['hostkey_host'] = remote_host[0] if isinstance(remote_host, tuple) else remote_host
    return connect_ssh(*args, **kwds)

class Manager:

    """
    For details on the expected behavior of the operations and their
        parameters refer to :rfc:`6241`.

    Manager instances are also context managers so you can use it like this::

        with manager.connect("host") as m:
            # do your stuff

    ... or like this::

        m = manager.connect("host")
        try:
            # do your stuff
        finally:
            m.close_session()
    """

   # __metaclass__ = OpExecutor


    HUGE_TREE_DEFAULT = False
    """Default for `huge_tree` support for XML parsing of RPC replies (defaults to False)"""

    def __init__(self, session, device_handler, timeout=30, raise_mode=operations.RaiseMode.ALL):
        self._session = session
        self._async_mode = False
        self._timeout = timeout
        self._raise_mode = raise_mode
        self._huge_tree = self.HUGE_TREE_DEFAULT
        self._device_handler = device_handler
        self._vendor_operations = {}
        if device_handler:
            self._vendor_operations.update(device_handler.add_additional_operations())

    def __enter__(self):
        return self

    def __exit__(self, *args):
        # When the session is already torn down, e.g. by force_close()
        # in the with block or by a transport error, skip the RPC:
        # send() would only raise TransportError, and the transport is
        # already down.
        if not self.connected:
            return False
        try:
            self.close_session()
        except Exception:
            # The graceful close failed, e.g. the reply timed out on a
            # half-open session. Drop the transport on the way out,
            # then let the error surface.
            self.force_close()
            raise
        return False

    def __set_timeout(self, timeout):
        self._timeout = timeout

    def __set_async_mode(self, mode):
        self._async_mode = mode

    def __set_raise_mode(self, mode):
        assert(mode in (operations.RaiseMode.NONE, operations.RaiseMode.ERRORS, operations.RaiseMode.ALL))
        self._raise_mode = mode

    def execute(self, cls, *args, **kwds):
        """Run the operation *cls*, an :class:`~ncclient.operations.RPC`
        subclass, with this manager's session, device handler, timeout,
        raise mode, async mode and *huge_tree* setting. *args* and *kwds* go
        to its ``request()``. See :doc:`extending`.
        """
        return cls(self._session,
                   device_handler=self._device_handler,
                   async_mode=self._async_mode,
                   timeout=self._timeout,
                   raise_mode=self._raise_mode,
                   huge_tree=self._huge_tree).request(*args, **kwds)

    def locked(self, target):
        """Returns a context manager for a lock on a datastore, where
        *target* is the name of the configuration datastore to lock, e.g.::

            with m.locked("running"):
                # do your stuff

        ... instead of::

            m.lock("running")
            try:
                # do your stuff
            finally:
                m.unlock("running")
        """
        return operations.LockContext(self._session, self._device_handler, target)

    def scp(self):
        """Deprecated: never implemented, it always raises
        :exc:`NotImplementedError`. Will be removed in ncclient 1.0."""
        warn_deprecated("Manager.scp() is deprecated and will be removed in ncclient 1.0; "
                        "it was never implemented.")
        return self._session.scp()

    def session(self):
        """Return the underlying :class:`~ncclient.transport.Session`
        object. The concrete type depends on the transport used to
        connect, e.g. :class:`~ncclient.transport.SSHSession` or
        :class:`~ncclient.transport.TLSSession`.

        For tearing the transport down without the ``<close-session>``
        RPC see :meth:`force_close`; for graceful termination of a
        healthy session prefer ``close_session()``.
        """
        return self._session

    def force_close(self):
        """Tear down the transport without sending the ``<close-session>``
        RPC.

        What this guarantees is that no RPC is sent and the reply
        timeout never blocks the caller, unlike ``close_session()``,
        which waits for the reply before closing the transport. The
        wait that remains is whatever the underlying session
        ``close()`` waits for: ``SSHSession.close()`` and
        ``LibSSHSession.close()`` join the session thread, while the
        TLS and Unix socket transports return without joining it.

        ``close_session()`` is the graceful path for a live session;
        ``force_close()`` is the last resort for a suspect one, e.g.
        one that no longer passes its health checks.
        """
        self._session.close()

    def __getattr__(self, method):
        if method in self._vendor_operations:
            return functools.partial(self.execute, self._vendor_operations[method])
        elif method in OPERATIONS:
            return functools.partial(self.execute, OPERATIONS[method])
        else:
            """Parse args/kwargs correctly in order to build XML element"""
            def _missing(*args, **kwargs):
                m = method.replace('_', '-')
                root = new_ele(m)
                if args:
                    for arg in args:
                        sub_ele(root, arg)
                r = self.rpc(root)
                return r
            return _missing

    def take_notification(self, block=True, timeout=None):
        """Attempt to retrieve one notification from the queue of received
        notifications.

        If block is True, the call will wait until a notification is
        received.

        If timeout is a number greater than 0, the call will wait that
        many seconds to receive a notification before timing out.

        If there is no notification available when block is False or
        when the timeout has elapse, None will be returned.

        Otherwise a :class:`~ncclient.operations.notify.Notification`
        object will be returned.
        """
        return self._session.take_notification(block, timeout)

    @property
    def client_capabilities(self):
        """:class:`~ncclient.capabilities.Capabilities` object representing
        the client's capabilities."""
        return self._session._client_capabilities

    @property
    def server_capabilities(self):
        """:class:`~ncclient.capabilities.Capabilities` object representing
        the server's capabilities."""
        return self._session._server_capabilities

    @property
    def device_handler(self):
        """The device handler selected by ``device_params``, e.g.
        :class:`~ncclient.devices.junos.JunosDeviceHandler`. Read-only."""
        return self._device_handler

    @property
    def channel_id(self):
        return self._session._channel_id

    @property
    def channel_name(self):
        return self._session._channel_name

    @property
    def session_id(self):
        """`session-id` assigned by the NETCONF server."""
        return self._session.id

    @property
    def connected(self):
        """Whether currently connected to the NETCONF server."""
        return self._session.connected

    async_mode = property(fget=lambda self: self._async_mode,
                          fset=__set_async_mode)
    """Specify whether operations are executed asynchronously (`True`) or
    synchronously (`False`) (the default)."""

    timeout = property(fget=lambda self: self._timeout, fset=__set_timeout)
    """Specify the timeout for synchronous RPC requests."""

    raise_mode = property(fget=lambda self: self._raise_mode,
                          fset=__set_raise_mode)
    """Specify which errors are raised as :exc:`~ncclient.operations.RPCError`
    exceptions. Valid values are the constants defined in
    :class:`~ncclient.operations.RaiseMode`.
    The default value is :attr:`~ncclient.operations.RaiseMode.ALL`."""

    @property
    def huge_tree(self):
        """Whether `huge_tree` support for XML parsing of RPC replies is enabled (default=False)
        The default value is configurable through :attr:`~ncclient.manager.Manager.HUGE_TREE_DEFAULT`"""
        return self._huge_tree

    @huge_tree.setter
    def huge_tree(self, x):
        self._huge_tree = x
