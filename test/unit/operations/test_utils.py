import unittest
from xml.etree import ElementTree
from ncclient.operations.util import *
from ncclient.xml_ import new_ele_nsmap
try:
    from unittest.mock import MagicMock  # Python 3.4 and later
except ImportError:
    from mock import MagicMock

xml = """<filter type="xpath">
        <configuration>
            <system>
                <services/>
            </system>
        </configuration>
    </filter>"""


class TestUtils(unittest.TestCase):

    def test_one_of_1(self):
        self.assertEqual(one_of(None, 10, None), None)

    def test_one_of_2(self):
        self.assertRaises(OperationError,
            one_of, None, 10, 10)

    def test_one_of_3(self):
        self.assertRaises(OperationError,
            one_of, None, None)

    def test_datastore_url(self):
        node = new_ele("target")
        sub_ele(node, "candidate")
        result = ElementTree.tostring(
            datastore_or_url(
                "target",
                "candidate"))
        self.assertEqual(result, ElementTree.tostring(node))

    def test_datastore_url_2(self):
        node = new_ele("web")
        sub_ele(node, "url").text = "http://juniper.net"
        result = ElementTree.tostring(
            datastore_or_url(
                "web",
                "http://juniper.net",
                capcheck=MagicMock()))
        self.assertEqual(result, ElementTree.tostring(node))

    def test_datastore_url_3(self):
        node = new_ele("web")
        result = ElementTree.tostring(
            datastore_or_url(
                "web",
                "http://juniper.net"))
        self.assertEqual(result, ElementTree.tostring(node))

    def test_build_filter(self):
        reply = build_filter(xml)
        call = ElementTree.tostring(reply)
        self.assertEqual(call, ElementTree.tostring(to_ele(xml)))

    def test_build_filter_xpath(self):
        criteria = "configuration/system"
        filter = ("xpath", criteria)
        reply = build_filter(filter)
        call = ElementTree.tostring(reply)
        node = new_ele("filter", type="xpath")
        node.attrib["select"] = criteria
        self.assertEqual(call, ElementTree.tostring(node))

    def test_build_filter_xpath_ns(self):
        select = "configuration/system"
        ns = {"ns0": "http://www.xxx.org"}
        criteria = (ns, select)
        filter = ("xpath", criteria)
        reply = build_filter(filter)
        call = ElementTree.tostring(reply)
        node = new_ele_nsmap("filter", ns, type="xpath")
        node.attrib["select"] = select
        self.assertEqual(call, ElementTree.tostring(node))

    def test_build_filter_subtree(self):
        criteria =  """<configuration>
            <system>
                <services/>
            </system>
        </configuration>"""
        filter = ("subtree", criteria)
        reply = build_filter(filter)
        call = ElementTree.tostring(reply)
        node = new_ele("filter", type="subtree")
        node.append(to_ele(criteria))
        self.assertEqual(call, ElementTree.tostring(node))

    def test_build_filter_other(self):
        criteria =  """<configuration>
            <system>
                <services/>
            </system>
        </configuration>"""
        filter = ("text", criteria)
        self.assertRaises(OperationError,
            build_filter, filter, capcheck="cap")

    def test_build_filter_custom_ns_xpath(self):
        reply = build_filter(("xpath", "/events"), ns=NETCONF_NOTIFICATION_NS)
        self.assertEqual(reply.tag, qualify("filter", NETCONF_NOTIFICATION_NS))
        self.assertEqual(reply.attrib["type"], "xpath")
        self.assertEqual(reply.attrib["select"], "/events")

    def test_build_filter_custom_ns_xpath_nsmap(self):
        nsmap = {"o-ran-sync": "urn:o-ran:sync:1.0"}
        reply = build_filter(("xpath", (nsmap, "/o-ran-sync:*")), ns=NETCONF_NOTIFICATION_NS)
        self.assertEqual(reply.tag, qualify("filter", NETCONF_NOTIFICATION_NS))
        self.assertEqual(reply.attrib["type"], "xpath")
        self.assertEqual(reply.attrib["select"], "/o-ran-sync:*")
        self.assertEqual(reply.nsmap["o-ran-sync"], "urn:o-ran:sync:1.0")

    def test_build_filter_custom_ns_subtree(self):
        reply = build_filter(("subtree", "<event/>"), ns=NETCONF_NOTIFICATION_NS)
        self.assertEqual(reply.tag, qualify("filter", NETCONF_NOTIFICATION_NS))
        self.assertEqual(reply.attrib["type"], "subtree")
        self.assertEqual(reply[0].tag, "event")

    def test_build_filter_nmda_list(self):
        reply = build_filter(["<a/>", "<b/>"], nmda=True)
        self.assertEqual(reply.tag, qualify("subtree-filter", "urn:ietf:params:xml:ns:yang:ietf-netconf-nmda"))
        self.assertEqual([child.tag for child in reply], ["a", "b"])

    def test_build_filter_custom_ns_list(self):
        reply = build_filter(["<a/>", "<b/>"], ns=NETCONF_NOTIFICATION_NS)
        self.assertEqual(reply.tag, qualify("filter", NETCONF_NOTIFICATION_NS))
        self.assertEqual(reply.attrib["type"], "subtree")
        self.assertEqual([child.tag for child in reply], ["a", "b"])
