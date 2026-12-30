import unittest
import os
import sys

from ncclient import manager
from ncclient.xml_ import *
file_path = os.path.join(os.getcwd(), "test", "unit", "reply1")


class Test_NCElement(unittest.TestCase):

    def test_ncelement_reply_001(self):
        """test parse rpc_reply and string/data_xml"""
        # read in reply1 contents
        with open(file_path, 'r') as f:
            reply = f.read()
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(reply, transform_reply)
        result_str = result.tostring
        result_str = result_str.decode('UTF-8')
        self.assertEqual(str(result), result_str)
        #data_xml != tostring
        self.assertNotEqual(result_str, result.data_xml)

    def test_ncelement_reply_002(self):
        """test parse rpc_reply and xpath"""
        # read in reply1 contents
        with open(file_path, 'r') as f:
            reply = f.read()
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(reply, transform_reply)
        # XPATH checks work
        self.assertEqual(result.xpath("//host-name")[0].text, "R1")
        self.assertEqual(
            result.xpath("/rpc-reply/software-information/host-name")[0].text,
            "R1")
        self.assertEqual(
            result.xpath("software-information/host-name")[0].text,
            "R1")

    def test_ncelement_reply_003(self):
        """test parse rpc_reply and find"""
        # read in reply1 contents
        with open(file_path, 'r') as f:
            reply = f.read()
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(reply, transform_reply)
        # find
        self.assertEqual(result.findtext(".//host-name"), "R1")
        self.assertEqual(result.find(".//host-name").tag, "host-name")
        self.assertEqual(result.find(".//host-name"), result.findall(".//host-name")[0])
        self.assertEqual(result.findall(".//host-name")[0].tag, "host-name")

    def test_ncelement_reply_004(self):
        """test parse rpc_reply and xpath with XPath variables"""
        # read in reply1 contents
        with open(file_path, 'r') as f:
            reply = f.read()
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(reply, transform_reply)
        # XPath variables are passed through to lxml
        self.assertEqual(
            result.xpath("//software-information[host-name=$host]/product-model",
                         host="R1")[0].text,
            "firefly-perimeter")
        self.assertEqual(
            result.xpath("//software-information[host-name=$host]", host="R2"),
            [])
        # existing positional namespaces argument still works alongside variables
        self.assertEqual(
            result.xpath("//package-information[name=$pkg]/name", {}, pkg="junos")[0].text,
            "junos")

    def test_xpath_namespaces_are_local_to_each_call(self):
        with open(file_path, 'r') as f:
            reply = f.read()
        transform = manager.make_device_handler({'name': 'junos'}).transform_reply()
        first = NCElement(reply, transform)
        second = NCElement(reply, transform)
        query = "//host-name[rx:test(., '^R1$')]"
        namespaces = {'rx': XPATH_NAMESPACES['re'], 're': 'urn:example'}

        self.assertEqual(first.xpath(query, namespaces)[0].text, 'R1')
        for element in (first, second):
            with self.assertRaises(etree.XPathEvalError):
                element.xpath(query)
            self.assertEqual(
                element.xpath("//host-name[re:test(., '^R1$')]")[0].text, 'R1')


class TestXML(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.f = open(file_path, 'r')
        cls.reply = cls.f.read()

    def test_ncelement_reply_001(self):
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(self.reply, transform_reply)
        self.assertEqual(result.xpath("//name")[0].text, "junos")
        self.assertEqual(result.xpath("//name")[0].tag, "name")
        self.assertEqual(
            result.xpath("//package-information")[0].tag,
            "package-information")

    def test_ncelement_find(self):
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(self.reply, transform_reply)
        self.assertEqual(result.find(".//name").tag, "name")
        self.assertEqual(result.find(".//name").text, "junos")

    def test_ncelement_findtext(self):
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(self.reply, transform_reply)
        self.assertEqual(result.findtext(".//name"), "junos")

    def test_ncelement_findall(self):
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(self.reply, transform_reply)
        self.assertEqual(result.findall(".//name")[0].tag, "name")
        self.assertEqual(result.findall(".//name")[0].text, "junos")

    def test_ncelement_remove_namespace(self):
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(self.reply, transform_reply)
        re = result.remove_namespaces(self.reply)
        self.assertEqual(re.tag, "rpc-reply")
        ele = to_ele((result.find(".//name")))
        self.assertEqual(ele.tag, "name")
        self.assertEqual(ele.text, "junos")
        ele = to_ele(self.reply)
        self.assertEqual(ele.tag, "rpc-reply")

    def test_to_ele(self):
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(self.reply, transform_reply)
        ele = to_ele((result.find(".//name")))
        self.assertEqual(ele.tag, "name")
        self.assertEqual(ele.text, "junos")
        ele = to_ele(self.reply)
        self.assertEqual(ele.tag, "rpc-reply")

    def test_parse_root(self):
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(self.reply, transform_reply)
        tag, attrib = parse_root(result.data_xml)
        self.assertEqual(tag, "rpc-reply")
        self.assertEqual(attrib, {'attrib1': 'test'})

    def test_validated_element_pass(self):
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(self.reply, transform_reply)
        result_xml = result.data_xml
        ele = validated_element(
            result_xml, tags=["rpc-reply", "rpc"], attrs=[["attrib1", "attrib2"]])
        self.assertEqual(ele.tag, "rpc-reply")
        ele = validated_element(
            result_xml, attrs=[["attrib1", "attrib2"]])
        self.assertEqual(ele.tag, "rpc-reply")
        ele = validated_element(result_xml)
        self.assertEqual(ele.tag, "rpc-reply")

    def test_validated_element_fail(self):
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(self.reply, transform_reply)
        XMLError.message = "Element does not meet requirement"
        result_xml = result.data_xml
        self.assertRaises(XMLError,
            validated_element,
                result_xml, tags=["rpc"], attrs=[["attrib1", "attrib2"]])

    def test_validated_element_fail_2(self):
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(self.reply, transform_reply)
        XMLError.message = "Element does not meet requirement"
        result_xml = result.data_xml
        self.assertRaises(XMLError,
            validated_element,
                result_xml,
                tags=[
                    "rpc-reply",
                    "rpc"],
                attrs=[
                    ["attrib1"],
                    ["attrib2"]])

    def test_validated_element_fail_3(self):
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(self.reply, transform_reply)
        XMLError.message = "Element does not meet requirement"
        result_xml = result.data_xml
        self.assertRaises(XMLError,
            validated_element, result_xml, tags=["rpc"])

    def test_sub_ele_inherit_parent_namespace(self):
        device_params = {'name': 'junos'}
        device_handler = manager.make_device_handler(device_params)
        transform_reply = device_handler.transform_reply()
        result = NCElement(self.reply, transform_reply)
        ele = new_ele_ns(result.find("./cli").tag, "http://www.xxx.org")
        child = sub_ele(ele, "child")
        sibling = sub_ele(ele, "sibling")
        grandchild = sub_ele(child, "grandchild")
        self.assertEqual(child.tag, "{http://www.xxx.org}child")
        self.assertEqual(sibling.tag, "{http://www.xxx.org}sibling")
        self.assertEqual(grandchild.tag, "{http://www.xxx.org}grandchild")

    def test_sub_ele_inherit_default_namespace(self):
        # A parent parsed from XML usually carries its namespace as the
        # default namespace (no prefix); sub_ele must still inherit it,
        # so the child is in the same namespace in memory, not only
        # after a serialize/reparse round trip.
        ele = to_ele('<config xmlns="urn:example"><child/></config>')
        added = sub_ele(ele, "added")
        self.assertEqual(added.tag, "{urn:example}added")
        grandchild = sub_ele(added, "grandchild")
        self.assertEqual(grandchild.tag, "{urn:example}grandchild")

    def test_replace_namespace_skips_comments_and_pis(self):
        # Comments and processing instructions have no namespace; a
        # device reply containing them must not crash replace_namespace
        # (used by the Junos get-schema workaround).
        ele = to_ele(
            '<data xmlns="urn:old"><!-- note --><?pi data?>'
            '<child xmlns:p="urn:old" p:attr="1"/></data>')
        replace_namespace(ele, "urn:old", "urn:new")
        self.assertEqual(ele.tag, "{urn:new}data")
        child = ele[2]
        self.assertEqual(child.tag, "{urn:new}child")
        self.assertEqual(child.attrib, {"{urn:new}attr": "1"})


class TestEncodings(unittest.TestCase):
    """A str has no encoding: its XML declaration must not change how ncclient
    parses it, and to_xml() must work for any encoding (#717, #718)."""

    def setUp(self):
        self.ele = new_ele("description")
        self.ele.text = "café"

    def test_to_xml_default_unchanged(self):
        self.assertEqual(to_xml(self.ele),
                         '<?xml version="1.0" encoding="UTF-8"?><nc:description '
                         'xmlns:nc="urn:ietf:params:xml:ns:netconf:base:1.0">café</nc:description>')

    def test_to_xml_other_encodings(self):
        for encoding in ("ISO-8859-1", "utf-16", "US-ASCII", None, "unicode"):
            with self.subTest(encoding=encoding):
                xml = to_xml(self.ele, encoding=encoding)
                self.assertTrue(xml.startswith("<?xml"), xml)
                self.assertNotIn("None", xml)
                self.assertNotIn('encoding="unicode"', xml)
                # ncclient parses its own output back correctly...
                self.assertEqual(to_ele(xml).text, "café")
                # ...and the declaration is true of the bytes in that encoding
                if encoding not in (None, "unicode", "US-ASCII"):
                    self.assertEqual(etree.fromstring(xml.encode(encoding)).text, "café")

    def test_to_ele_ignores_stale_declaration(self):
        for declared in ("ISO-8859-1", "utf-16", "UTF-8"):
            with self.subTest(declared=declared):
                xml = '<?xml version="1.0" encoding="%s"?><a>café</a>' % declared
                self.assertEqual(to_ele(xml).text, "café")
                self.assertEqual(to_ele(xml, huge_tree=True).text, "café")
                self.assertEqual(parse_root(xml), ("a", {}))

    def test_ncelement_reply_with_declaration(self):
        # The Junos transform used to raise ValueError for any XML declaration
        transform_reply = manager.make_device_handler({'name': 'junos'}).transform_reply()
        for declared in ("UTF-8", "ISO-8859-1"):
            with self.subTest(declared=declared):
                reply = ('<?xml version="1.0" encoding="%s"?><rpc-reply xmlns="%s" message-id="1">'
                         '<data><a>café</a></data></rpc-reply>' % (declared, BASE_NS_1_0))
                self.assertEqual(NCElement(reply, transform_reply).xpath("//a")[0].text, "café")
