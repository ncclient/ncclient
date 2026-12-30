API stability and versioning
============================

This page says which parts of ncclient you can rely on across releases, and how changes to them are made.

Versioning
----------

From 1.0.0, ncclient follows `semantic versioning <https://semver.org/>`_ for the **public API** defined below:

* **patch** releases (1.0.x) fix bugs;
* **minor** releases (1.x.0) add features without breaking the public API;
* **major** releases (2.0.0) are the only ones that may break it.

Before 1.0, ncclient already keeps backwards compatibility in practice; 0.9.0 is the release that prepares for
1.0, warning about everything 1.0 will remove.

What a minor release may do
^^^^^^^^^^^^^^^^^^^^^^^^^^^

* Add modules, names, ``Manager`` operations, device handlers and device-handler hooks.
* Add parameters, with defaults, at the end of a signature.
* Fix behaviour that contradicts the documentation or the RFCs. These fixes are listed in the release notes.

What needs a major release
^^^^^^^^^^^^^^^^^^^^^^^^^^

* Removing or renaming a public name.
* Changing a public signature incompatibly.
* Changing documented behaviour, or the types and attributes of returned objects.

Deprecation policy
^^^^^^^^^^^^^^^^^^

Anything a major release removes or changes is deprecated first: at least one minor release emits a
:exc:`DeprecationWarning` (or, where a runtime warning isn't possible, says so in the documentation and the
release notes). Run your tests with warnings enabled (``python -W error::DeprecationWarning``) to catch them.

What a signature covers
^^^^^^^^^^^^^^^^^^^^^^^

* Parameter **names** are public, for passing by keyword.
* Passing by position is only guaranteed for the leading parameters: *host* and *port* of the transports'
  ``connect()``, and the documented positional arguments of operations. From 1.0, the other ``connect()``
  parameters are keyword-only.

Exceptions and logging
^^^^^^^^^^^^^^^^^^^^^^

* Exception **classes** and their inheritance are public. Their message text isn't.
* The logger hierarchy (``ncclient``, ``ncclient.transport.ssh``, ``ncclient.operations.rpc``, …) is public, so you
  can configure it. Log messages aren't. ncclient attaches a :class:`~logging.NullHandler` to the ``ncclient``
  logger and configures nothing else.

Python versions
^^^^^^^^^^^^^^^

ncclient supports the Python versions that are still maintained upstream: 3.11 and later from ncclient 0.9.0. A
minor release may drop a Python version that has reached its end of life. That doesn't break anyone: pip won't
install the new release on the old Python, so those users stay on the last release that supports it.

Release notes
^^^^^^^^^^^^^

Every release's notes are on `GitHub releases <https://github.com/ncclient/ncclient/releases>`_. Behaviour
changes, deprecations and security fixes are listed separately from the rest.

What's public
-------------

Only the names listed here are covered. Anything else, and any name beginning with ``_`` (except the extension
members of :class:`~ncclient.operations.RPC`), is private and may change in any release.

Public: the end-user API
^^^^^^^^^^^^^^^^^^^^^^^^

:mod:`ncclient.manager`
    :func:`~ncclient.manager.connect`, :func:`~ncclient.manager.connect_ssh`,
    :func:`~ncclient.manager.connect_tls`, :func:`~ncclient.manager.connect_uds`,
    :func:`~ncclient.manager.call_home`, :func:`~ncclient.manager.connect_ioproc`, and their ``device_params``,
    ``manager_params``, ``nc_params``, ``errors_params`` and ``disconnect_listener`` arguments.
    :data:`~ncclient.manager.OPERATIONS`, as a customisation point.

Disconnect notification
    :class:`~ncclient.transport.SessionDisconnectListener`, subclassed and passed as ``disconnect_listener``
    (see :ref:`disconnect_listener`).

:class:`~ncclient.manager.Manager`
    Every operation in :data:`~ncclient.manager.OPERATIONS` (``get``, ``get_config``, ``get_data``,
    ``edit_config``, ``copy_config``, ``delete_config``, ``dispatch``, ``lock``, ``unlock``, ``close_session``,
    ``kill_session``, ``commit``, ``cancel_commit``, ``discard_changes``, ``validate``, ``create_subscription``,
    ``get_schema``, ``poweroff_machine``, ``reboot_machine``, ``rpc``) and the vendor operations a device handler
    adds; each takes the arguments of its operation class's ``request()``. The methods ``execute``, ``locked``,
    ``take_notification``, ``session`` and ``force_close``; the context-manager protocol; and the properties
    ``timeout``, ``async_mode``, ``raise_mode``, ``huge_tree``, ``HUGE_TREE_DEFAULT``, ``client_capabilities``,
    ``server_capabilities``, ``session_id``, ``connected``, ``channel_id``, ``channel_name`` and
    ``device_handler``.

:mod:`ncclient.operations`
    The names in ``ncclient.operations.__all__``: the replies (:class:`~ncclient.operations.RPCReply`,
    :class:`~ncclient.operations.GetReply`, :class:`~ncclient.operations.GetDataReply`,
    :class:`~ncclient.operations.GetSchemaReply`), :class:`~ncclient.operations.RPCError`,
    :class:`~ncclient.operations.RaiseMode`, the operation classes, :class:`~ncclient.operations.LockContext`
    (as a type) and the exceptions. A reply's documented attributes are public, including those of the
    :class:`~ncclient.xml_.NCElement` that device handlers with a reply transformation return.

Exceptions
    :exc:`ncclient.NCClientError`, the ``ncclient.transport`` and ``ncclient.operations`` exceptions.

:mod:`ncclient.xml_`
    The builders and converters (``to_ele``, ``to_xml``, ``new_ele``, ``new_ele_ns``, ``new_ele_nsmap``,
    ``sub_ele``, ``sub_ele_ns``, ``qualify``, ``parse_root``, ``validated_element``),
    :class:`~ncclient.xml_.NCElement`, :exc:`~ncclient.xml_.XMLError`, ``XPATH_NAMESPACES`` and the namespace
    constants (``BASE_NS_1_0`` and the others), whose values are stable.

:mod:`ncclient.capabilities`
    :class:`~ncclient.capabilities.Capabilities` and :class:`~ncclient.capabilities.Capability`.

Device handlers
    The ``device_params={'name': ...}`` names listed in :ref:`device_handlers`, and
    ``ncclient.devices.get_supported_devices()`` and ``get_supported_device_labels()``.

``ncclient.__version__``

Extension: for integrators and handler authors
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Stable under the same rules; see :doc:`extending`. Minor releases may add new **optional** hooks.

* Device handlers: subclassing :class:`~ncclient.devices.default.DefaultDeviceHandler`, its hook methods, and
  the built-in handler classes (``JunosDeviceHandler``, …).
* Vendor operations: the classes in ``ncclient.operations.third_party.<vendor>.rpc`` and their ``request()``
  signatures.
* Custom operations: subclassing :class:`~ncclient.operations.RPC`, including its extension members ``_request``,
  ``_assert``, ``DEPENDS`` and ``REPLY_CLS``.
* The session layer: :class:`~ncclient.transport.Session` (``add_listener``, ``remove_listener``,
  ``get_listener_instance``, ``connected``, ``id``, the capabilities), :class:`~ncclient.transport.SessionListener`,
  ``HelloHandler`` and ``NetconfBase``.
* The transport classes :class:`~ncclient.transport.ssh.SSHSession`, :class:`~ncclient.transport.tls.TLSSession`
  and :class:`~ncclient.transport.unixSocket.UnixSocketSession`: their ``connect()`` keyword arguments, and
  ``SSHSession``'s ``close``, ``load_known_hosts`` and ``transport``.

Provisional: no guarantee yet
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

* The libssh transport: :func:`~ncclient.manager.connect_libssh`, ``use_libssh=True``,
  :class:`~ncclient.transport.libssh.LibSSHSession` and the ``ncclient[libssh]`` extra. It may change in any
  release, and becomes public in a 1.x minor release once it has a track record.
* Dynamic subscriptions and YANG Push (see :ref:`yang_push`): the ``establish_subscription``,
  ``modify_subscription``, ``delete_subscription`` and ``kill_subscription`` operations, their classes and
  replies, IOS XE's versions of them, and the notification classes they deliver
  (``YangPushNotification``, ``SubscriptionStateNotification`` and ``YangPushNotificationType`` in
  ``ncclient.transport.notify``). They may change in any 0.9.x release.

Private
^^^^^^^

For example: ``Manager._session`` and the other underscore attributes (use ``Manager.session()``,
``Manager.device_handler`` and ``Manager.timeout``); ``ncclient.operations.util``; ``ncclient.transport.parser``
and ``ncclient.transport.notify`` (except the provisional notification classes); ``manager.make_device_handler``; and the threading model inside sessions.

Deprecated in 0.9, removed in 1.0
---------------------------------

.. list-table::
    :header-rows: 1

    * - Deprecated
      - Use instead
    * - More than two positional arguments to a transport's ``connect()`` (``DeprecationWarning``)
      - Keyword arguments after *host* and *port*
    * - ``ncclient.transport.errors.PermissionError`` (documentation only: a runtime warning would break
        ``import *``)
      - :exc:`~ncclient.transport.TransportPermissionError`, the same class
    * - ``Manager.scp()`` (``DeprecationWarning``)
      - Nothing: it only ever raised ``NotImplementedError``
    * - ``device_params={'name': 'csr'}`` (``DeprecationWarning``)
      - ``device_params={'name': 'iosxe'}``

1.0 also adds ``__all__`` to ``ncclient.manager``, ``xml_``, ``capabilities``, ``devices`` and
``transport.errors``, so ``from ncclient.xml_ import *`` (and the others) will export only the public names listed
here.
