:mod:`~ncclient.transport` -- Transport / Session layer
=======================================================

.. module:: ncclient.transport
    :synopsis: Transport / Session layer

Most users never touch this layer: the :mod:`~ncclient.manager` factory functions create the session.
It's documented for :doc:`extending <extending>` ncclient and for working with a session directly, through
:meth:`Manager.session() <ncclient.manager.Manager.session>`.

Base types
-----------

.. autoclass:: Session
    :members: add_listener, remove_listener, get_listener_instance, client_capabilities, server_capabilities, connected, id

.. autoclass:: SessionListener
    :members: callback, errback

.. _disconnect_listener:

Unexpected disconnects
----------------------

The session runs on its own thread, so when the server or the network closes it, there's no caller to
raise an exception to: pending RPCs fail, typically with :exc:`SessionCloseError`, and :attr:`Manager.connected
<ncclient.manager.Manager.connected>` becomes ``False``. To be told when that happens, pass a
:class:`SessionDisconnectListener` as ``disconnect_listener`` to :func:`~ncclient.manager.connect` or to
:func:`~ncclient.manager.connect_ssh`, :func:`~ncclient.manager.connect_tls`,
:func:`~ncclient.manager.connect_uds`, :func:`~ncclient.manager.connect_libssh` or
:func:`~ncclient.manager.call_home`. :func:`~ncclient.manager.connect_ioproc` doesn't support it.

The callback runs on the session thread, so it should only hand the event to the application, e.g. on a
queue, and the application reconnects from its own thread. ncclient doesn't reconnect for you: a new
session has a new session-id, and locks, uncommitted candidate changes and notification subscriptions
are lost with the old one, so what to do next is up to the application::

    import logging
    import queue

    from ncclient import manager
    from ncclient.transport import SessionDisconnectListener

    log = logging.getLogger("app")
    events = queue.Queue()

    class Dropped(SessionDisconnectListener):
        def __init__(self, host):
            self.host = host

        def callback(self, ex):          # on the session thread: hand off and return
            events.put((self.host, ex))

    def open_session(host):
        return manager.connect(host=host, username="admin", password="admin",
                               hostkey_verify=True, disconnect_listener=Dropped(host))

    sessions = {host: open_session(host) for host in ("r1", "r2")}

    while True:                          # the application's thread
        host, ex = events.get()
        log.warning("%s: session closed unexpectedly (%r), reconnecting", host, ex)
        sessions[host] = open_session(host)  # add a retry with backoff as needed

A network failure is only noticed when a read or write fails, so on a session that is mostly idle, turn on
keepalives to notice it sooner, e.g. ``m.session().transport.set_keepalive(30)`` on SSH.

.. autoclass:: SessionDisconnectListener
    :members: callback

Malformed messages
------------------

NETCONF messages must be well-formed XML in UTF-8 (:rfc:`6241` section 3). A received message that isn't fails
only the RPC it answers, at once, with :exc:`UnicodeDecodeError` or lxml's :exc:`~lxml.etree.XMLSyntaxError`, and
the session carries on. A message without a ``message-id``, such as a notification, is logged and dropped.
So is a well-formed ``<rpc-reply>`` that no pending RPC is waiting for: one without a ``message-id``, which
leaves the RPC it answers to time out, or a late reply to an RPC that has already timed out.
Before the server's ``<hello>``, a message that isn't UTF-8 ends the session. For a device that sends another
encoding, see :ref:`decoding_messages`.

SSH session implementation
--------------------------

The default transport, built on paramiko. :func:`~ncclient.manager.connect_ssh` and
:func:`~ncclient.manager.connect` take the keyword arguments of :meth:`SSHSession.connect
<ncclient.transport.ssh.SSHSession.connect>`.

.. autofunction:: ncclient.transport.ssh.default_unknown_host_cb

.. autoclass:: ncclient.transport.ssh.SSHSession
    :show-inheritance:
    :members: connect, load_known_hosts, close, transport

TLS session implementation
--------------------------

NETCONF over TLS (:rfc:`7589`), used by :func:`~ncclient.manager.connect_tls`.

.. autoclass:: ncclient.transport.tls.TLSSession
    :show-inheritance:
    :members: connect

Unix domain socket session implementation
-----------------------------------------

NETCONF over a local Unix domain socket, used by :func:`~ncclient.manager.connect_uds`. Not available on
Windows.

.. autoclass:: ncclient.transport.unixSocket.UnixSocketSession
    :show-inheritance:
    :members: connect

libssh session implementation (provisional)
-------------------------------------------

An alternative SSH transport built on libssh, through the `ssh-python <https://pypi.org/project/ssh-python/>`_
package (``pip install ncclient[libssh]``). Used by :func:`~ncclient.manager.connect_libssh`, or by
:func:`~ncclient.manager.connect` with ``use_libssh=True``.

.. warning::
    The libssh transport is **provisional**: it isn't covered by ncclient's :doc:`API stability <api_stability>`
    guarantees, and may change in any release.

.. autoclass:: ncclient.transport.libssh.LibSSHSession
    :show-inheritance:
    :members: connect, close

Errors
------

.. autoexception:: TransportError
    :show-inheritance:

.. autoexception:: SessionError
    :show-inheritance:

.. autoexception:: SessionCloseError
    :show-inheritance:

.. autoexception:: SSHError
    :show-inheritance:

.. autoexception:: AuthenticationError
    :show-inheritance:

.. autoexception:: SSHUnknownHostError
    :show-inheritance:

.. autoexception:: NetconfFramingError
    :show-inheritance:

.. autoexception:: TLSError
    :show-inheritance:

.. autoexception:: UnixSocketError
    :show-inheritance:

.. autoexception:: TransportPermissionError
    :show-inheritance:

    .. deprecated:: 0.9
       The old name ``ncclient.transport.errors.PermissionError`` (the same class) is deprecated and
       will be removed in ncclient 1.0, because it shadows Python's builtin ``PermissionError`` under
       ``import *``. Catch ``TransportPermissionError`` instead.
