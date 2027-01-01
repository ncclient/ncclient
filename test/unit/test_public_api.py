"""Snapshot of ncclient's public API (see PUBLIC_API_DRAFT.md).

These tests fail when a public name, parameter or operation disappears, is
renamed or changes position, or when an ``__all__`` list changes. If a
failure is an intentional, compatible change (e.g. a new name or a new
trailing parameter), update the snapshot here in the same change.
Removals and reorderings break callers: they need a deprecation first and a
major release.
"""
import importlib
import inspect
import sys
import unittest
import warnings

import ncclient
from ncclient import manager
from ncclient.transport.ssh import SSHSession
from ncclient.transport.tls import TLSSession
from ncclient.xml_ import NCElement

# Names each public module must provide (Tier 1 and Tier 2, PUBLIC_API_DRAFT.md §2-§3).
PUBLIC_NAMES = {
    "ncclient": ["NCClientError", "__version__"],
    "ncclient.manager": [
        "connect", "connect_ssh", "connect_tls", "connect_uds", "connect_ioproc",
        "call_home", "connect_libssh", "Manager", "OPERATIONS",
    ],
    "ncclient.xml_": [
        "to_ele", "to_xml", "new_ele", "new_ele_ns", "new_ele_nsmap", "sub_ele",
        "sub_ele_ns", "qualify", "parse_root", "validated_element", "NCElement",
        "XMLError", "XPATH_NAMESPACES",
        "BASE_NS_1_0", "YANG_NS_1_0", "NETCONF_MONITORING_NS", "NETCONF_NOTIFICATION_NS",
        "NETCONF_WITH_DEFAULTS_NS", "NXOS_1_0", "NXOS_IF", "TAILF_AAA_1_1",
        "TAILF_EXECD_1_1", "CISCO_CPI_1_0", "FLOWMON_1_0", "JUNIPER_1_1", "HUAWEI_NS",
        "HW_PRIVATE_NS", "H3C_DATA_1_0", "H3C_CONFIG_1_0", "H3C_ACTION_1_0",
        "ALU_CONFIG", "SROS_GLOBAL_OPS_NS",
    ],
    "ncclient.capabilities": ["Capabilities", "Capability"],
    "ncclient.devices": ["get_supported_devices", "get_supported_device_labels"],
    "ncclient.devices.default": ["DefaultDeviceHandler"],
    "ncclient.transport.errors": [
        "TransportError", "SessionError", "AuthenticationError", "TransportPermissionError",
        "PermissionError", "SessionCloseError", "SSHError", "SSHUnknownHostError",
        "NetconfFramingError", "TLSError", "UnixSocketError",
    ],
}

# Exact __all__ contents. Names that depend on the platform or on optional
# packages are listed separately.
OPERATIONS_ALL = {
    "RPC", "RPCReply", "RPCError", "RaiseMode", "GenericRPC", "Get", "GetConfig", "GetData",
    "GetSchema", "Dispatch", "GetReply", "GetDataReply", "GetSchemaReply", "EditConfig", "CopyConfig",
    "Validate", "Commit", "DiscardChanges", "CancelCommit", "DeleteConfig", "Lock",
    "Unlock", "LockContext", "CreateSubscription", "EstablishSubscription",
    "EstablishSubscriptionReply", "ModifySubscription", "DeleteSubscription", "KillSubscription",
    "PoweroffMachine", "RebootMachine",
    "CloseSession", "KillSession", "OperationError", "TimeoutExpiredError",
    "MissingCapabilityError", "WithDefaultsError", "GetDataError",
}
TRANSPORT_ALL = {
    "Session", "SessionListener", "SessionDisconnectListener", "HelloHandler", "NetconfBase",
    "TransportError", "SessionError", "AuthenticationError", "TransportPermissionError", "SessionCloseError",
    "NetconfFramingError", "SSHError", "SSHUnknownHostError", "TLSError",
    "UnixSocketError", "SSHSession", "TLSSession",
}
TRANSPORT_ALL_OPTIONAL = {"UnixSocketSession", "LibSSHSession"}

# Import paths used by major downstream projects (PyEZ, NAPALM, Ansible netcommon).
DOWNSTREAM_IMPORTS = [
    ("ncclient", "manager"),
    ("ncclient", "__version__"),
    ("ncclient.xml_", "NCElement"),
    ("ncclient.xml_", "to_ele"),
    ("ncclient.xml_", "to_xml"),
    ("ncclient.xml_", "new_ele"),
    ("ncclient.xml_", "sub_ele"),
    ("ncclient.operations", "RPCError"),
    ("ncclient.operations.rpc", "RPCError"),
    ("ncclient.operations.rpc", "RPCReply"),
    ("ncclient.operations.errors", "TimeoutExpiredError"),
    ("ncclient.transport.errors", "AuthenticationError"),
    ("ncclient.transport.errors", "SSHUnknownHostError"),
    ("ncclient.transport.session", "SessionListener"),
    ("ncclient.transport.session", "HelloHandler"),
    ("ncclient.devices.junos", "JunosDeviceHandler"),
    ("ncclient.operations.third_party.juniper.rpc", "ExecuteRpc"),
]

# Public device_params names (PUBLIC_API_DRAFT.md). csr is deprecated and warns.
DEVICE_HANDLERS = ["default", "junos", "nexus", "iosxr", "iosxe", "huawei", "huaweiyang", "h3c",
                   "hpcomware", "alu", "sros", "ericsson", "ciena"]

# The public attributes of the NCElement that operations return when the
# device handler transforms replies.
NCELEMENT_ATTRIBUTES = {
    "ok", "error", "errors", "xml", "data", "root", "xpath", "find", "findtext", "findall",
    "tostring", "data_xml",
}

MANAGER_ATTRIBUTES = {
    "execute", "locked", "take_notification", "session", "force_close", "scp",
    "timeout", "async_mode", "raise_mode", "huge_tree", "HUGE_TREE_DEFAULT",
    "client_capabilities", "server_capabilities", "session_id", "connected",
    "channel_id", "channel_name", "device_handler", "__enter__", "__exit__",
}

# Manager operation -> parameters of its request() method, in order.
OPERATIONS = {
    "cancel_commit": ["persist_id"],
    "close_session": [],
    "commit": ["confirmed", "timeout", "persist", "persist_id"],
    "copy_config": ["source", "target"],
    "create_subscription": ["filter", "stream_name", "start_time", "stop_time"],
    "delete_config": ["target"],
    "delete_subscription": ["id"],
    "discard_changes": [],
    "dispatch": ["rpc_command", "source", "filter"],
    "edit_config": ["config", "format", "target", "default_operation", "test_option", "error_option"],
    "establish_subscription": ["callback", "errback", "datastore", "stream", "filter", "period",
                               "dampening_period", "sync_on_start", "replay_start_time", "stop_time"],
    "get": ["filter", "with_defaults"],
    "get_config": ["source", "filter", "with_defaults"],
    "get_data": ["datastore", "filter", "config_filter", "origin_filters", "negated_origin_filters",
                 "max_depth", "with_origin", "with_defaults"],
    "get_schema": ["identifier", "version", "format"],
    "kill_session": ["session_id"],
    "kill_subscription": ["id"],
    "lock": ["target"],
    "modify_subscription": ["id", "datastore", "filter", "period", "dampening_period", "stop_time"],
    "poweroff_machine": [],
    "reboot_machine": [],
    "rpc": ["rpc_command", "source", "filter", "config", "target", "format"],
    "unlock": ["target"],
    "validate": ["source"],
}

# Transport connect() parameters, in order. New parameters may only be appended.
CONNECT_PARAMETERS = {
    SSHSession: [
        "host", "port", "timeout", "unknown_host_cb", "username", "password",
        "key_filename", "allow_agent", "hostkey_verify", "hostkey_b64", "look_for_keys",
        "ssh_config", "sock_fd", "bind_addr", "sock", "keepalive", "environment",
        "banner_timeout", "auth_timeout", "auth_handler", "disabled_algorithms", "channel",
        "hostkey_host",
    ],
    TLSSession: [
        "host", "port", "keyfile", "certfile", "ca_certs", "protocol", "check_hostname",
        "server_hostname", "timeout",
    ],
}


def _parameters(func):
    return [name for name in inspect.signature(func).parameters if name != "self"]


class TestPublicNames(unittest.TestCase):

    def test_public_names_exist(self):
        for module_name, names in PUBLIC_NAMES.items():
            module = importlib.import_module(module_name)
            for name in names:
                with self.subTest(module=module_name, name=name):
                    self.assertTrue(hasattr(module, name))

    def test_downstream_import_paths(self):
        for module_name, name in DOWNSTREAM_IMPORTS:
            with self.subTest(module=module_name, name=name):
                module = importlib.import_module(module_name)
                self.assertTrue(hasattr(module, name))

    def test_operations_all(self):
        import ncclient.operations
        self.assertEqual(set(ncclient.operations.__all__), OPERATIONS_ALL)

    def test_transport_all(self):
        import ncclient.transport
        names = set(ncclient.transport.__all__)
        self.assertEqual(names - TRANSPORT_ALL_OPTIONAL, TRANSPORT_ALL)

    def test_all_names_resolve(self):
        # Every listed name must exist, or "from ... import *" fails. This
        # used to break on Windows, where UnixSocketSession is unavailable.
        for module_name in ("ncclient.operations", "ncclient.transport"):
            namespace = {}
            exec("from %s import *" % module_name, namespace)
            module = importlib.import_module(module_name)
            for name in module.__all__:
                with self.subTest(module=module_name, name=name):
                    self.assertIn(name, namespace)

    def test_transport_star_import_does_not_shadow_builtin_permission_error(self):
        namespace = {}
        exec("from ncclient.transport import *", namespace)
        self.assertNotIn("PermissionError", namespace)


class TestLogging(unittest.TestCase):

    def test_ncclient_logger_has_null_handler(self):
        # #561: no output on stderr unless the application configures logging.
        import logging
        handlers = logging.getLogger("ncclient").handlers
        self.assertTrue(any(isinstance(h, logging.NullHandler) for h in handlers))


class TestManagerSurface(unittest.TestCase):

    def test_manager_attributes(self):
        for name in MANAGER_ATTRIBUTES:
            with self.subTest(name=name):
                self.assertTrue(hasattr(manager.Manager, name))

    def test_ncelement_attributes(self):
        for name in NCELEMENT_ATTRIBUTES:
            with self.subTest(name=name):
                self.assertTrue(hasattr(NCElement, name))

    def test_ncelement_private_doc_still_works(self):
        # PyEZ and NAPALM read the name-mangled _NCElement__doc. Keep it, the
        # same element as the public root, until they have moved to root (#732).
        handler = manager.make_device_handler({"name": "junos"})
        result = NCElement("<rpc-reply><ok/></rpc-reply>", handler.transform_reply())
        self.assertIs(result._NCElement__doc, result.root)

    def test_session_and_device_handler(self):
        # Public replacements for the private _session and _device_handler
        # attributes that PyEZ reaches into.
        session, handler = object(), manager.make_device_handler({"name": "junos"})
        m = manager.Manager(session, handler)
        self.assertIs(m.session(), session)
        self.assertIs(m.device_handler, handler)
        self.assertIsInstance(manager.Manager.device_handler, property)
        with self.assertRaises(AttributeError):
            m.device_handler = None

    def test_vendor_operations_take_precedence(self):
        # Manager.__getattr__ looks in the device handler's operations before
        # OPERATIONS, which is how vendors replace base operations. Concrete
        # Manager methods (as #540 proposed) would silently bypass this.
        from ncclient.operations.third_party.juniper.rpc import Commit as JunosCommit, ExecuteRpc
        from ncclient.operations.third_party.sros.rpc import Commit as SrosCommit, SrosGetData

        def resolve(handler, name):
            m = manager.Manager(object(), manager.make_device_handler({"name": handler}))
            return getattr(m, name).args[0]

        for handler, name, cls in (("junos", "commit", JunosCommit), ("junos", "rpc", ExecuteRpc),
                                   ("sros", "commit", SrosCommit), ("sros", "get_data", SrosGetData)):
            with self.subTest(handler=handler, operation=name):
                self.assertIs(resolve(handler, name), cls)
        # And in general: every vendor operation that shadows a base one wins.
        for handler in DEVICE_HANDLERS:
            vendor = manager.make_device_handler({"name": handler}).add_additional_operations()
            for name in set(vendor) & set(manager.OPERATIONS):
                with self.subTest(handler=handler, operation=name):
                    self.assertIs(resolve(handler, name), vendor[name])

    def test_operations_and_signatures(self):
        self.assertEqual(set(manager.OPERATIONS), set(OPERATIONS))
        for name, parameters in OPERATIONS.items():
            with self.subTest(operation=name):
                self.assertEqual(_parameters(manager.OPERATIONS[name].request), parameters)

    def test_connect_signatures(self):
        for cls, parameters in CONNECT_PARAMETERS.items():
            with self.subTest(transport=cls.__name__):
                self.assertEqual(_parameters(cls.connect), parameters)

    @unittest.skipIf(sys.platform == "win32", "Unix domain sockets are not available on Windows")
    def test_unix_socket_connect_signature(self):
        from ncclient.transport.unixSocket import UnixSocketSession
        self.assertEqual(_parameters(UnixSocketSession.connect), ["path", "timeout"])

    def test_signatures_pyez_depends_on(self):
        # Keep these until PyEZ has moved (Juniper/py-junos-eznc#1441).
        # PyEZ calls NCElement(reply, transform_reply) and, by position,
        # NCElement(reply, transform_reply, huge_tree).
        self.assertEqual(_parameters(NCElement), ["result", "transform_reply", "huge_tree"])
        self.assertIs(inspect.signature(NCElement).parameters["huge_tree"].default, False)
        # PyEZ only passes filter_xml if ExecuteRpc.request has exactly three
        # parameters, self included, so adding an optional one would turn it
        # off without an error.
        from ncclient.operations.third_party.juniper.rpc import ExecuteRpc
        self.assertEqual(len(inspect.signature(ExecuteRpc.request).parameters), 3)
        self.assertEqual(_parameters(ExecuteRpc.request), ["rpc", "filter_xml"])


class TestPermissionErrorAlias(unittest.TestCase):

    def test_alias_is_the_same_class(self):
        from ncclient.transport import errors
        import ncclient.transport
        self.assertIs(errors.PermissionError, errors.TransportPermissionError)
        self.assertIs(ncclient.transport.PermissionError, errors.TransportPermissionError)
        self.assertIs(ncclient.transport.TransportPermissionError, errors.TransportPermissionError)
        self.assertTrue(issubclass(errors.TransportPermissionError, errors.TransportError))

    def test_old_name_still_catches(self):
        from ncclient.transport.errors import PermissionError as OldName
        from ncclient.transport.errors import TransportPermissionError
        with self.assertRaises(OldName):
            raise TransportPermissionError("restricted")

    def test_errors_star_import_still_exports_old_name(self):
        namespace = {}
        exec("from ncclient.transport.errors import *", namespace)
        self.assertIs(namespace["PermissionError"], namespace["TransportPermissionError"])


class TestPositionalConnectDeprecation(unittest.TestCase):
    """Arguments after host and port become keyword-only in 1.0 (PUBLIC_API_DRAFT.md decision C)."""

    def _warnings(self, func, *args, **kwargs):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            # host=None and no socket: connect() fails at once with SSHError/TLSError.
            with self.assertRaises(ncclient.NCClientError):
                func(*args, **kwargs)
        return [w for w in caught if issubclass(w.category, DeprecationWarning)]

    def test_ssh_extra_positional_arguments_warn(self):
        session = SSHSession(manager.make_device_handler({}))
        caught = self._warnings(session.connect, None, 830, 5)
        self.assertEqual(len(caught), 1)
        self.assertIn("SSHSession.connect()", str(caught[0].message))
        self.assertIn("1.0", str(caught[0].message))
        self.assertEqual(caught[0].filename, __file__)

    def test_ssh_host_and_port_positional_do_not_warn(self):
        session = SSHSession(manager.make_device_handler({}))
        self.assertEqual(self._warnings(session.connect, None, 830, timeout=5), [])

    def test_manager_entry_point_warning_points_at_caller(self):
        # connect_ssh() forwards *args to SSHSession.connect(); the warning must
        # be attributed to the caller's code, not to ncclient.manager.
        caught = self._warnings(manager.connect_ssh, None, 830, 5)
        self.assertEqual(len(caught), 1)
        self.assertEqual(caught[0].filename, __file__)

    def test_tls_extra_positional_arguments_warn(self):
        session = TLSSession(manager.make_device_handler({}))
        caught = self._warnings(session.connect, None, 6513, None)
        self.assertEqual(len(caught), 1)
        self.assertIn("TLSSession.connect()", str(caught[0].message))



class TestDeprecations(unittest.TestCase):
    """Names that 0.9 deprecates and 1.0 removes (PREPARE_FOR_1_0_0.md 1.3)."""

    def test_manager_scp_warns_and_still_raises(self):
        from ncclient.transport.session import Session
        m = manager.Manager(Session(None), None)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            with self.assertRaises(NotImplementedError):
                m.scp()
        deprecations = [w for w in caught if issubclass(w.category, DeprecationWarning)]
        self.assertEqual(len(deprecations), 1)
        self.assertIn("Manager.scp()", str(deprecations[0].message))
        self.assertIn("1.0", str(deprecations[0].message))
        self.assertEqual(deprecations[0].filename, __file__)

    def test_csr_handler_warning_names_removal(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            manager.make_device_handler({"name": "csr"})
        messages = [str(w.message) for w in caught if issubclass(w.category, DeprecationWarning)]
        self.assertTrue(any("removed in ncclient 1.0" in m and "IosxeDeviceHandler" in m
                            for m in messages), messages)


if __name__ == "__main__":
    unittest.main()
