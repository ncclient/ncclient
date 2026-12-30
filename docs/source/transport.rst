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
