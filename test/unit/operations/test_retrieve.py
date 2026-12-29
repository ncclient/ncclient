import copy
import unittest
from unittest.mock import patch

from xml.etree import ElementTree
from lxml import etree

import ncclient.manager
import ncclient.transport
from ncclient import manager
from ncclient._types import Datastore
from ncclient._types import FilterType
from ncclient._types import WithDefaults
from ncclient.capabilities import Capabilities
from ncclient.namespaces import IETF
from ncclient.operations import RaiseMode
from ncclient.operations.errors import MissingCapabilityError
from ncclient.operations.retrieve import *
from ncclient.xml_ import *

class TestRetrieve(unittest.TestCase):
    def setUp(self):
        self.device_handler = manager.make_device_handler({'name': 'junos'})

    @patch('ncclient.operations.retrieve.RPC._request')
    def test_get(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        obj = Get(session, self.device_handler, raise_mode=RaiseMode.ALL)
        root_filter = new_ele('filter')
        config_filter = sub_ele(root_filter, 'configuration')
        system_filter = sub_ele(config_filter, 'system')
        sub_ele(system_filter, 'services')
        obj.request(copy.deepcopy(root_filter))
        node = new_ele("get")
        node.append(util.build_filter(root_filter))
        xml = ElementTree.tostring(node)
        call = mock_request.call_args_list[0][0][0]
        call = ElementTree.tostring(call)
        self.assertEqual(call, xml)

    @patch('ncclient.operations.retrieve.RPC._request')
    def test_get_with_defaults_basic_mode(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        session._server_capabilities = Capabilities([
            "urn:ietf:params:netconf:capability:with-defaults:1.0"
            "?basic-mode=explicit"
        ])
        obj = Get(session, self.device_handler, raise_mode=RaiseMode.ALL)
        obj.request(with_defaults='explicit')

        expected_xml = etree.fromstring(
            '<nc:get xmlns:nc="{base}">'
            '<ns0:with-defaults xmlns:ns0="{defaults}">explicit</ns0:with-defaults>'
            '</nc:get>'.format(
                base=BASE_NS_1_0,
                defaults=NETCONF_WITH_DEFAULTS_NS
            )
        )

        call = mock_request.call_args_list[0][0][0]
        self.assertEqual(etree.tostring(call), etree.tostring(expected_xml))

    @patch('ncclient.operations.retrieve.RPC._request')
    def test_get_with_defaults_also_supported(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        session._server_capabilities = Capabilities([
            "urn:ietf:params:netconf:capability:with-defaults:1.0"
            "?basic-mode=explicit"
            "&also-supported=report-all,trim"
        ])
        obj = Get(session, self.device_handler, raise_mode=RaiseMode.ALL)
        obj.request(with_defaults='report-all')

        expected_xml = etree.fromstring(
            '<nc:get xmlns:nc="{base}">'
            '<ns0:with-defaults xmlns:ns0="{defaults}">report-all</ns0:with-defaults>'
            '</nc:get>'.format(
                base=BASE_NS_1_0,
                defaults=NETCONF_WITH_DEFAULTS_NS
            )
        )

        call = mock_request.call_args_list[0][0][0]
        self.assertEqual(etree.tostring(call), etree.tostring(expected_xml))

    @patch('ncclient.operations.retrieve.RPC._request')
    def test_get_with_defaults_not_supported(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        session._server_capabilities = Capabilities([
            "urn:ietf:params:netconf:capability:with-defaults:1.0"
            "?basic-mode=explicit"
            "&also-supported=report-all,trim"
        ])
        obj = Get(session, self.device_handler, raise_mode=RaiseMode.ALL)

        expected_error = (
            "Invalid 'with-defaults' mode 'report-all-tagged'; the server "
            "only supports the following: explicit, report-all, trim"
        )
        self.assertRaisesRegex(
            WithDefaultsError,
            expected_error,
            obj.request,
            with_defaults='report-all-tagged'
        )

    @patch('ncclient.operations.retrieve.RPC._request')
    def test_get_with_defaults_missing_capability(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        session._server_capabilities = Capabilities([])
        obj = Get(session, self.device_handler, raise_mode=RaiseMode.ALL)
        self.assertRaises(
            MissingCapabilityError,
            obj.request,
            with_defaults='report-all'
        )

    @patch('ncclient.operations.retrieve.RPC._request')
    def test_get_config(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        obj = GetConfig(session, self.device_handler, raise_mode=RaiseMode.ALL)
        source = "candidate"
        obj.request(source)
        node = new_ele("get-config")
        node.append(util.datastore_or_url("source", source))
        xml = ElementTree.tostring(node)
        call = mock_request.call_args_list[0][0][0]
        call = ElementTree.tostring(call)
        self.assertEqual(call, xml)

    @patch('ncclient.operations.retrieve.RPC._request')
    def test_get_config_with_defaults(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        session._server_capabilities = Capabilities([
            "urn:ietf:params:netconf:capability:with-defaults:1.0"
            "?basic-mode=explicit"
        ])
        obj = GetConfig(session, self.device_handler, raise_mode=RaiseMode.ALL)
        source = 'candidate'
        obj.request(source, with_defaults='explicit')

        expected_xml = etree.fromstring(
            '<nc:get-config xmlns:nc="{base}">'
            '<nc:source><nc:candidate /></nc:source>'
            '<ns0:with-defaults xmlns:ns0="{defaults}">explicit</ns0:with-defaults>'
            '</nc:get-config>'.format(
                base=BASE_NS_1_0,
                defaults=NETCONF_WITH_DEFAULTS_NS
            )
        )

        call = mock_request.call_args_list[0][0][0]
        self.assertEqual(etree.tostring(call), etree.tostring(expected_xml))

    @patch('ncclient.operations.retrieve.RPC._request')
    def test_get_config_with_defaults_missing_capability(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        session._server_capabilities = Capabilities([])
        obj = GetConfig(session, self.device_handler, raise_mode=RaiseMode.ALL)
        source = 'candidate'
        self.assertRaises(
            MissingCapabilityError,
            obj.request,
            source,
            with_defaults='explicit'
        )

    @patch('ncclient.operations.retrieve.RPC._request')
    def test_get_schema(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        obj = GetSchema(session, self.device_handler, raise_mode=RaiseMode.ALL)
        identifier = "foo"
        version = "1.0"
        reqformat = "xsd"
        obj.request(identifier, version, reqformat)
        node = etree.Element(qualify("get-schema", NETCONF_MONITORING_NS))
        id = etree.SubElement(node,
                              qualify("identifier", NETCONF_MONITORING_NS))
        id.text = identifier
        ver = etree.SubElement(node, qualify("version", NETCONF_MONITORING_NS))
        ver.text = version
        formt = etree.SubElement(node,
                                 qualify("format", NETCONF_MONITORING_NS))
        formt.text = reqformat
        xml = ElementTree.tostring(node)
        call = mock_request.call_args_list[0][0][0]
        call = ElementTree.tostring(call)
        self.assertEqual(call, xml)

    @patch('ncclient.operations.retrieve.RPC._request')
    def test_dispatch(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        obj = Dispatch(session, self.device_handler, raise_mode=RaiseMode.ALL)
        rpc = 'get-software-information'
        source = "candidate"
        root_filter = new_ele('filter')
        config_filter = sub_ele(root_filter, 'configuration')
        system_filter = sub_ele(config_filter, 'system')
        sub_ele(system_filter, 'services')
        a = copy.deepcopy(root_filter)
        obj.request(rpc, source=source, filter=a)
        node = new_ele(rpc)
        node.append(util.datastore_or_url("source", source))
        node.append(util.build_filter(root_filter))
        xml = ElementTree.tostring(node)
        call = mock_request.call_args_list[0][0][0]
        call = ElementTree.tostring(call)
        self.assertEqual(call, xml)

    @patch('ncclient.operations.retrieve.RPC._request')
    def test_dispatch_2(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        obj = Dispatch(session, self.device_handler, raise_mode=RaiseMode.ALL)
        node = new_ele('get-software-information')
        source = "candidate"
        root_filter = new_ele('filter')
        config_filter = sub_ele(root_filter, 'configuration')
        system_filter = sub_ele(config_filter, 'system')
        sub_ele(system_filter, 'services')
        a = copy.deepcopy(root_filter)
        obj.request(node, source=source, filter=a)
        node.append(util.datastore_or_url("source", source))
        node.append(util.build_filter(root_filter))
        xml = ElementTree.tostring(node)
        call = mock_request.call_args_list[0][0][0]
        call = ElementTree.tostring(call)
        self.assertEqual(call, xml)

    @patch('ncclient.operations.retrieve.RPC._request')
    def test_get_with_multi_subtree_filters(self, mock_request):
        result = '''
                <?xml version="1.0" encoding="UTF-8"?>
                <data xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"
                      xmlns:nc="urn:ietf:params:xml:ns:netconf:base:1.0">
                    <cont1 xmlns="urn:mod1">
                        <le1>test_mod1_001</le1>
                        <le2>this is a test-one example</le2>
                    </cont1>
                    <cont2 xmlns="urn:mod2">
                        <le1>test_mod2_002</le1>
                        <le2>this is a test-two example</le2>
                        <lst>
                            <le3>a list of mod2</le3>
                        </lst>
                    </cont2>
                </data>'''
        mock_request.return_value = result
        session = ncclient.transport.SSHSession(self.device_handler)
        obj = Get(session, self.device_handler, raise_mode=RaiseMode.ALL)

        multi_subtree_filters = [
            '<cont1 xmlns="urn:mod1"> \
                <le1/> \
                <le2/> \
             </cont1>',
             '<cont2 xmlns="urn:mod2"/>'
        ]

        ret = obj.request(copy.deepcopy(multi_subtree_filters))
        node = new_ele("get")
        node.append(util.build_filter(multi_subtree_filters))
        xml = ElementTree.tostring(node)
        call = mock_request.call_args_list[0][0][0]
        call = ElementTree.tostring(call)
        self.assertEqual(call, xml)
        self.assertEqual(ret, result)


NCDS = IETF.nsmap["ncds"]
GET_DATA_NS = {"ncds": NCDS}
WITH_DEFAULTS_CAP = ("urn:ietf:params:netconf:capability:with-defaults:1.0"
                     "?basic-mode=explicit&also-supported=report-all,trim")


class TestGetData(unittest.TestCase):

    def setUp(self):
        self.device_handler = manager.make_device_handler({'name': 'default'})
        self.session = ncclient.transport.SSHSession(self.device_handler)
        self.session._server_capabilities = Capabilities([
            WITH_DEFAULTS_CAP, "urn:ietf:params:netconf:capability:xpath:1.0"])

    def request(self, *args, cls=GetData, **kwargs):
        with patch('ncclient.operations.retrieve.RPC._request') as mock_request:
            cls(self.session, self.device_handler, raise_mode=RaiseMode.ALL).request(
                *args, **kwargs)
        return mock_request.call_args[0][0]

    def children(self, node):
        return [(etree.QName(child).namespace, etree.QName(child).localname, child.text)
                for child in node]

    def test_datastore(self):
        for datastore in ("running", Datastore.RUNNING):
            with self.subTest(datastore=datastore):
                node = self.request(datastore)
                self.assertEqual(node.tag, "{%s}get-data" % NCDS)
                self.assertEqual(self.children(node), [(NCDS, "datastore", "ds:running")])
                self.assertEqual(node[0].nsmap["ds"], IETF.nsmap["ds"])
        # With the default namespace, so it serializes without a prefix.
        self.assertTrue(etree.tostring(self.request("operational")).startswith(
            b'<get-data xmlns="%s">' % NCDS.encode()))

    def test_all_arguments_in_rfc_8526_order(self):
        node = self.request(
            "operational", filter=("subtree", '<a xmlns="urn:a"/>'), config_filter=False,
            origin_filters=["intended", Origin.SYSTEM], max_depth=3, with_origin=True,
            with_defaults=WithDefaults.REPORT_ALL)
        self.assertEqual(self.children(node), [
            (NCDS, "datastore", "ds:operational"),
            (NCDS, "subtree-filter", None),
            (NCDS, "config-filter", "false"),
            (NCDS, "origin-filter", "or:intended"),
            (NCDS, "origin-filter", "or:system"),
            (NCDS, "max-depth", "3"),
            (NCDS, "with-origin", None),
            (NCDS, "with-defaults", "report-all"),
        ])
        self.assertEqual(node[1][0].tag, "{urn:a}a")
        self.assertEqual(node[3].nsmap["or"], IETF.nsmap["or"])

    def test_config_filter_and_negated_origin_filters(self):
        node = self.request("operational", config_filter=True,
                            negated_origin_filters=("default", Origin.LEARNED))
        self.assertEqual(self.children(node)[1:], [
            (NCDS, "config-filter", "true"),
            (NCDS, "negated-origin-filter", "or:default"),
            (NCDS, "negated-origin-filter", "or:learned"),
        ])

    def test_xpath_filter(self):
        node = self.request("running", filter=("xpath", ({"t": "urn:t"}, "/t:a")))
        self.assertEqual(self.children(node)[1], (NCDS, "xpath-filter", "/t:a"))
        self.assertEqual(node[1].nsmap["t"], "urn:t")
        node = self.request("running", filter=(FilterType.XPATH, "/a"))
        self.assertEqual(self.children(node)[1], (NCDS, "xpath-filter", "/a"))
        self.session._server_capabilities = Capabilities([])
        with self.assertRaises(MissingCapabilityError):
            self.request("running", filter=("xpath", "/a"))

    def test_with_defaults_needs_capability(self):
        self.session._server_capabilities = Capabilities([])
        with self.assertRaises(MissingCapabilityError):
            self.request("running", with_defaults="report-all")

    def test_rejects_invalid_arguments(self):
        invalid = [
            dict(datastore="ds:running"), dict(datastore="Running"), dict(datastore=None),
            dict(datastore="running", max_depth=0), dict(datastore="running", max_depth=65536),
            dict(datastore="running", max_depth="5"), dict(datastore="running", max_depth=True),
            dict(datastore="running", origin_filters=["bogus"]),
            dict(datastore="running", origin_filters="intended"),
            dict(datastore="running", negated_origin_filters=Origin.INTENDED),
        ]
        for kwargs in invalid:
            with self.subTest(**kwargs):
                with patch('ncclient.operations.retrieve.RPC._request') as mock_request:
                    with self.assertRaises(GetDataError):
                        GetData(self.session, self.device_handler).request(**kwargs)
                    mock_request.assert_not_called()
        self.assertIsInstance(GetDataError(), OperationError)

    def test_sros_datastore_without_prefix(self):
        from ncclient.operations.third_party.sros.rpc import SrosGetData
        node = self.request("candidate", cls=SrosGetData, max_depth=1)
        self.assertEqual(self.children(node), [(NCDS, "datastore", "candidate"),
                                               (NCDS, "max-depth", "1")])
        self.assertNotIn("ds", node[0].nsmap)

    def test_manager_get_data(self):
        self.assertIs(ncclient.manager.OPERATIONS["get_data"], GetData)

    def test_reply(self):
        reply = GetDataReply(
            '<rpc-reply xmlns="%s" message-id="1"><data xmlns="%s"><a xmlns="urn:a"/></data>'
            '</rpc-reply>' % (BASE_NS_1_0, NCDS))
        self.assertEqual(reply.data_ele.tag, "{%s}data" % NCDS)
        self.assertEqual(reply.data_ele[0].tag, "{urn:a}a")
        self.assertIn("urn:a", reply.data_xml)
        # Servers that put <data> in the base namespace.
        reply = GetDataReply('<rpc-reply xmlns="%s" message-id="1"><data><b/></data></rpc-reply>'
                             % BASE_NS_1_0)
        self.assertEqual(reply.data_ele[0].tag, qualify("b"))
        reply = GetDataReply(
            '<rpc-reply xmlns="%s" message-id="1"><rpc-error><error-type>application'
            '</error-type><error-tag>invalid-value</error-tag><error-severity>error'
            '</error-severity></rpc-error></rpc-reply>' % BASE_NS_1_0)
        self.assertIsNone(reply.data_ele)
