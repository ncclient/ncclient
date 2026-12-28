from ncclient.operations.edit import *
from ncclient.operations.subscribe import *
import unittest
try:
    from unittest.mock import patch, MagicMock  # Python 3.4 and later
except ImportError:
    from mock import patch, MagicMock
from ncclient import manager
import ncclient.manager
import ncclient.transport
from ncclient.xml_ import *
from ncclient.operations import RaiseMode
from xml.etree import ElementTree
from ncclient.operations.errors import MissingCapabilityError
import copy

start_time = "1990-12-31T23:59:60Z"
stop_time = "1996-12-19T16:39:57-08:00"

class TestSubscribe(unittest.TestCase):

    def setUp(self):
        self.device_handler = manager.make_device_handler({'name': 'junos'})

    @patch('ncclient.operations.edit.RPC._request')
    def test_subscribe_all(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        session._server_capabilities = [":notification"]
        obj = CreateSubscription(
            session,
            self.device_handler,
            raise_mode=RaiseMode.ALL)
        obj.request()
        node = new_ele_ns("create-subscription", NETCONF_NOTIFICATION_NS)
        xml = ElementTree.tostring(node)
        call = mock_request.call_args_list[0][0][0]
        call = ElementTree.tostring(call)
        self.assertEqual(call, xml)

    @patch('ncclient.operations.edit.RPC._request')
    def test_subscribe_stream(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        session._server_capabilities = [":notification"]
        obj = CreateSubscription(
            session,
            self.device_handler,
            raise_mode=RaiseMode.ALL)
        obj.request(filter=None, stream_name="nameofstream")
        node = new_ele_ns("create-subscription", NETCONF_NOTIFICATION_NS)
        sub_ele_ns(node, "stream", NETCONF_NOTIFICATION_NS).text = "nameofstream"
        xml = ElementTree.tostring(node)
        call = mock_request.call_args_list[0][0][0]
        call = ElementTree.tostring(call)
        self.assertEqual(call, xml)

    @patch('ncclient.operations.edit.RPC._request')
    def test_subscribe_times(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        session._server_capabilities = [":notification"]
        obj = CreateSubscription(
            session,
            self.device_handler,
            raise_mode=RaiseMode.ALL)
        obj.request(filter=None, start_time=start_time, stop_time=stop_time)
        node = new_ele_ns("create-subscription", NETCONF_NOTIFICATION_NS)
        sub_ele_ns(node, "startTime", NETCONF_NOTIFICATION_NS).text = start_time
        sub_ele_ns(node, "stopTime", NETCONF_NOTIFICATION_NS).text = stop_time
        xml = ElementTree.tostring(node)
        call = mock_request.call_args_list[0][0][0]
        call = ElementTree.tostring(call)
        self.assertEqual(call, xml)

    @patch('ncclient.operations.edit.RPC._request')
    def test_subscribe_filter_subtree(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        session._server_capabilities = [":notification"]
        obj = CreateSubscription(
            session,
            self.device_handler,
            raise_mode=RaiseMode.ALL)
        criteria = (
            "<alarm-notification xmlns='urn:ietf:params:xml:ns:yang:ietf-alarms'>"
            "<resource>my-resource</resource></alarm-notification>"
        )
        obj.request(filter=("subtree", criteria))
        call = mock_request.call_args_list[0][0][0]
        self.assertEqual(call.tag, qualify("create-subscription", NETCONF_NOTIFICATION_NS))
        self.assertEqual(len(call), 1)
        filter_ele = call[0]
        self.assertEqual(filter_ele.tag, qualify("filter", NETCONF_NOTIFICATION_NS))
        self.assertEqual(filter_ele.attrib["type"], "subtree")
        self.assertEqual(
            filter_ele[0].tag,
            "{urn:ietf:params:xml:ns:yang:ietf-alarms}alarm-notification",
        )
        parsed = etree.fromstring(to_xml(call).encode("utf-8"))
        self.assertEqual(parsed[0].tag, qualify("filter", NETCONF_NOTIFICATION_NS))

    @patch('ncclient.operations.edit.RPC._request')
    def test_subscribe_filter_xpath(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        session._server_capabilities = [":notification"]
        obj = CreateSubscription(
            session,
            self.device_handler,
            raise_mode=RaiseMode.ALL)
        obj.request(filter=("xpath", "/o-ran-sync:*"))
        call = mock_request.call_args_list[0][0][0]
        filter_ele = call[0]
        self.assertEqual(filter_ele.tag, qualify("filter", NETCONF_NOTIFICATION_NS))
        self.assertEqual(filter_ele.attrib["type"], "xpath")
        self.assertEqual(filter_ele.attrib["select"], "/o-ran-sync:*")

    @patch('ncclient.operations.edit.RPC._request')
    def test_subscribe_filter_xpath_ns(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        session._server_capabilities = [":notification"]
        obj = CreateSubscription(
            session,
            self.device_handler,
            raise_mode=RaiseMode.ALL)
        nsmap = {"o-ran-sync": "urn:o-ran:sync:1.0"}
        obj.request(filter=("xpath", (nsmap, "/o-ran-sync:*")))
        call = mock_request.call_args_list[0][0][0]
        filter_ele = call[0]
        self.assertEqual(filter_ele.tag, qualify("filter", NETCONF_NOTIFICATION_NS))
        self.assertEqual(filter_ele.attrib["type"], "xpath")
        self.assertEqual(filter_ele.attrib["select"], "/o-ran-sync:*")
        self.assertEqual(filter_ele.nsmap["o-ran-sync"], "urn:o-ran:sync:1.0")
        rpc = new_ele("rpc", {"message-id": "1"})
        rpc.append(call)
        parsed = etree.fromstring(to_xml(rpc).encode("utf-8"))
        self.assertEqual(parsed[0].tag, qualify("create-subscription", NETCONF_NOTIFICATION_NS))
        self.assertEqual(parsed[0][0].tag, qualify("filter", NETCONF_NOTIFICATION_NS))
        self.assertEqual(parsed[0][0].nsmap["o-ran-sync"], "urn:o-ran:sync:1.0")

    @patch('ncclient.operations.edit.RPC._request')
    def test_subscribe_filter_list(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        session._server_capabilities = [":notification"]
        obj = CreateSubscription(
            session,
            self.device_handler,
            raise_mode=RaiseMode.ALL)
        obj.request(filter=["<a/>", "<b/>"])
        call = mock_request.call_args_list[0][0][0]
        filter_ele = call[0]
        self.assertEqual(filter_ele.tag, qualify("filter", NETCONF_NOTIFICATION_NS))
        self.assertEqual(filter_ele.attrib["type"], "subtree")
        self.assertEqual([child.tag for child in filter_ele], ["a", "b"])

    @patch('ncclient.operations.edit.RPC._request')
    def test_subscribe_filter_raw_xml(self, mock_request):
        session = ncclient.transport.SSHSession(self.device_handler)
        session._server_capabilities = [":notification"]
        obj = CreateSubscription(
            session,
            self.device_handler,
            raise_mode=RaiseMode.ALL)
        raw_filter = (
            '<filter xmlns="urn:ietf:params:xml:ns:netconf:notification:1.0" '
            'type="subtree"><event/></filter>'
        )
        obj.request(filter=raw_filter)
        call = mock_request.call_args_list[0][0][0]
        filter_ele = call[0]
        self.assertEqual(filter_ele.tag, qualify("filter", NETCONF_NOTIFICATION_NS))
        self.assertEqual(filter_ele.attrib["type"], "subtree")
        self.assertEqual(filter_ele[0].tag, qualify("event", NETCONF_NOTIFICATION_NS))
