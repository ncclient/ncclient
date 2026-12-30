Extending ncclient
==================

ncclient has three extension points, all covered by its API stability guarantees:

* **operations**: new RPCs, by subclassing :class:`~ncclient.operations.RPC`;
* **device handlers**: vendor quirks and vendor operations, by subclassing
  :class:`~ncclient.devices.default.DefaultDeviceHandler`;
* **session listeners**: every message the server sends, through
  :class:`~ncclient.transport.SessionListener`.

Custom operations
-----------------

Every :class:`~ncclient.manager.Manager` operation is an :class:`~ncclient.operations.RPC` subclass whose
:meth:`~ncclient.operations.RPC.request` builds the request element and sends it with
:meth:`~ncclient.operations.RPC._request`. To add one, subclass :class:`~ncclient.operations.RPC`:

.. code-block:: python

    from ncclient.operations import RPC
    from ncclient.xml_ import new_ele_ns, sub_ele_ns

    NS = "urn:example:maintenance"

    class Restart(RPC):
        "The <restart> RPC of the example:maintenance YANG module."

        DEPENDS = [":candidate"]    # capabilities the server must advertise

        def request(self, component, delay=None):
            node = new_ele_ns("restart", NS)
            sub_ele_ns(node, "component", NS).text = component
            if delay is not None:
                sub_ele_ns(node, "delay", NS).text = str(delay)
            return self._request(node)

The members meant for subclasses, documented in :class:`~ncclient.operations.RPC`, are part of the public
extension API despite their leading underscores:

* :meth:`~ncclient.operations.RPC._request` sends the element. It returns the reply, or the :class:`RPC` itself in
  asynchronous mode, and raises according to the :class:`~ncclient.operations.RaiseMode`.
* :meth:`~ncclient.operations.RPC._assert` raises :exc:`~ncclient.operations.MissingCapabilityError` unless the
  server advertises a capability, for checks that depend on the arguments.
* :attr:`~ncclient.operations.RPC.DEPENDS` lists capabilities checked when the operation is created.
* :attr:`~ncclient.operations.RPC.REPLY_CLS` is the :class:`~ncclient.operations.RPCReply` subclass that parses
  the reply. Override :meth:`~ncclient.operations.RPCReply._parsing_hook` in it to pull out the parts you need,
  as :class:`~ncclient.operations.GetReply` does for ``<data>``.

Run it with :meth:`Manager.execute() <ncclient.manager.Manager.execute>`, which passes the session, device handler
and the manager's settings (timeout, raise mode, async mode, ``huge_tree``) along with the arguments:

.. code-block:: python

    reply = m.execute(Restart, "routing", delay=5)

For a one-off RPC there's no need for a class: :meth:`m.rpc(element) <ncclient.manager.Manager.rpc>` sends any
element as it is, and :meth:`~ncclient.manager.Manager.dispatch` does the same with ``source`` and ``filter``
helpers.

To make an operation available as a method on every :class:`~ncclient.manager.Manager`, add it to
:data:`ncclient.manager.OPERATIONS`; for a single vendor, return it from a device handler instead (below).

Device handlers
---------------

A device handler adapts ncclient to a kind of server: extra capabilities, SSH subsystem names, errors to
ignore, reply transformations and vendor operations. The built-in ones are selected by name with
``device_params={'name': 'junos'}`` (see :ref:`device_handlers`). Your own is a subclass of
:class:`~ncclient.devices.default.DefaultDeviceHandler`, passed as the class:

.. code-block:: python

    from ncclient import manager
    from ncclient.devices.default import DefaultDeviceHandler

    class ExampleDeviceHandler(DefaultDeviceHandler):

        def add_additional_operations(self):
            return {"restart": Restart}

        def get_capabilities(self):
            return super().get_capabilities() + ["urn:example:capability:fast-restart:1.0"]

    with manager.connect(host="router", username="admin", password="admin",
                         device_params={"handler": ExampleDeviceHandler}) as m:
        m.restart("routing", delay=5)

The handler receives the whole ``device_params`` dictionary as ``self.device_params``, so it can take its own
options there too.

Override only the hooks you need; the defaults leave ncclient's standard behaviour unchanged.

=================================================  ===============================================================
Hook                                               Purpose
=================================================  ===============================================================
``add_additional_operations()``                    Returns ``{name: RPC subclass}``: vendor operations on ``Manager``
``get_capabilities()``                             The client capabilities sent in ``<hello>``
``add_additional_ssh_connect_params(kwargs)``      Adjusts the ``SSHSession.connect()`` arguments in place
``add_additional_netconf_params(kwargs)``          Adjusts the ``nc_params`` (e.g. ``capabilities``) in place
``get_ssh_subsystem_names()``                      SSH subsystem names to try, in order (default ``["netconf"]``)
``get_xml_base_namespace_dict()``                  Namespace map for the ``<hello>`` element
``get_xml_extra_prefix_kwargs()``                  Extra keyword arguments (e.g. ``nsmap``) for the ``<rpc>``
                                                   element
``is_rpc_error_exempt(error_text)``                Whether an ``rpc-error`` message is ignored (also see
                                                   ``errors_params={'ignore_errors': [...]}``)
``perform_qualify_check()``                        Whether to check that the reply root is a qualified
                                                   ``<rpc-reply>``
``transform_reply()``                              An XSLT string applied to replies, or ``False``; replies are then
                                                   returned as :class:`~ncclient.xml_.NCElement`
``transform_edit_config(node)``                    Rewrites the ``<edit-config>`` element before it's sent
``reply_parsing_error_transform(reply_cls)``       A function that repairs a reply root that failed to parse
``decode_message(data)``                           Decodes a received message's bytes; UTF-8 by default (see
                                                   :ref:`decoding_messages`)
``handle_raw_dispatch(raw)``                       Repairs a received message that fails to parse: returns fixed
                                                   text, an exception to report to every pending RPC, or
                                                   ``False``: the RPC the message answers then fails with the
                                                   parse error
``handle_connection_exceptions(sshsession)``       Called when the server rejects the SSH subsystem request; return
                                                   ``True`` if handled, ``False`` to try the next subsystem name
``get_xml_parser(session)``                        The parser for incoming messages
=================================================  ===============================================================

.. _decoding_messages:

Devices that don't send UTF-8
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

NETCONF messages must be UTF-8 (:rfc:`6241` section 3). A received message that isn't, or that isn't well-formed
XML, fails only the RPC it answers, with :exc:`UnicodeDecodeError` or lxml's :exc:`~lxml.etree.XMLSyntaxError`;
the session carries on. For a device that sends something else, override ``decode_message()``, which turns each
message's bytes into a ``str``. For example, to accept ISO-8859-1 where the device declares it:

.. code-block:: python

    import codecs
    import re

    from ncclient import manager
    from ncclient.devices.default import DefaultDeviceHandler

    DECLARED = re.compile(rb'\s*<\?xml\s[^>]*?encoding\s*=\s*["\']([A-Za-z][\w.-]*)["\']')

    class Latin1DeviceHandler(DefaultDeviceHandler):

        def decode_message(self, data):
            match = DECLARED.match(data)
            if match and codecs.lookup(match.group(1).decode()).name == "iso8859-1":
                return data.decode("iso8859-1")
            return super().decode_message(data)  # strict UTF-8

    m = manager.connect(host="router", username="admin", password="admin",
                        device_params={"handler": Latin1DeviceHandler})

Other choices: ``data.decode("UTF-8", errors="replace")`` for a device that puts invalid bytes in free text such
as interface descriptions, or stripping control characters that XML doesn't allow. To keep a built-in handler's
other behaviour, subclass it, e.g. :class:`~ncclient.devices.iosxe.IosxeDeviceHandler`, rather than
``DefaultDeviceHandler``. ``examples/base/nc14.py`` is a complete example.

Vendor operations
^^^^^^^^^^^^^^^^^

Operations returned by ``add_additional_operations()`` are looked up **before**
:data:`~ncclient.manager.OPERATIONS`, so a handler can replace a standard operation as well as add new ones. The
built-in handlers do both: ``junos`` replaces ``commit`` and ``rpc`` with Junos versions that take different
arguments, and ``sros`` replaces ``commit`` and ``get_data``. The vendor classes live in
``ncclient.operations.third_party.<vendor>.rpc``, and they're public: import them to subclass or to pass to
:meth:`~ncclient.manager.Manager.execute`.

An attribute that's neither a vendor operation nor in :data:`~ncclient.manager.OPERATIONS` is sent as an RPC of
that name, with underscores turned into hyphens: ``m.get_chassis_inventory()`` sends
``<get-chassis-inventory/>``. Prefer :meth:`~ncclient.manager.Manager.rpc` in new code; a typo in a method name
isn't caught.

Session listeners
-----------------

A :class:`~ncclient.transport.SessionListener` sees every message the session receives and every transport
error, on the session's thread. Attach one through :meth:`Manager.session()
<ncclient.manager.Manager.session>`:

.. code-block:: python

    from ncclient.transport import SessionListener

    class Logger(SessionListener):

        def callback(self, root, raw):
            # root is (tag, attributes) of the document element; raw is the message text.
            tag, attrs = root
            print("received", tag, attrs.get("message-id"))

        def errback(self, ex):
            print("session error:", ex)

    m.session().add_listener(Logger())

Keep callbacks short and don't make RPCs from them: they run on the thread that reads from the server, so a slow
callback delays every reply.

New transports
--------------

A transport is a :class:`~ncclient.transport.Session` subclass. The built-in ones (SSH, TLS, Unix domain socket,
libssh) are documented in :mod:`ncclient.transport`. The methods a transport implements to plug into
:class:`~ncclient.transport.Session`'s I/O loop aren't public yet, so a new transport may need changes between
minor releases. If you need one, please open an issue.
