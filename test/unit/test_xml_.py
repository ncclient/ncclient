import unittest
import os
import pathlib
import shutil
import sys
import tempfile

from ncclient import manager
from ncclient.operations.rpc import RPCReply
from ncclient.xml_ import *
from ncclient.transport.third_party.junos.parser import _get_sax_parser_root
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

    REPLY = ('<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="101">'
             '<software-information><host-name>R1</host-name></software-information>'
             '</rpc-reply>')

    def ncelement(self, handler_name):
        """REPLY as an operation returns it with the named device handler."""
        reply = RPCReply(self.REPLY)
        reply.parse()
        transform = manager.make_device_handler({'name': handler_name}).transform_reply()
        return NCElement(reply, transform)

    def test_root_is_the_transformed_reply(self):
        result = self.ncelement('junos')
        # The Junos transform strips namespaces; the original reply keeps them.
        self.assertEqual(result.root.tag, 'rpc-reply')
        self.assertEqual(result.root.findtext('software-information/host-name'), 'R1')
        self.assertIn('xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"', result.xml)
        # The element find() and xpath() search, not a copy.
        self.assertIs(result.find('.'), result.root)
        self.assertIs(result.xpath('/rpc-reply')[0], result.root)
        self.assertEqual(to_xml(result.root), result.data_xml)

    def test_root_with_a_transform_function(self):
        # ALU strips namespaces from the reply's own root; SR OS passes it through.
        for handler_name, tag in (('alu', 'rpc-reply'), ('sros', qualify('rpc-reply'))):
            with self.subTest(handler=handler_name):
                result = self.ncelement(handler_name)
                self.assertEqual(result.root.tag, tag)
                self.assertIs(result.find('.'), result.root)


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


class TestEntities(unittest.TestCase):
    """A NETCONF peer's DTD must not make ncclient read local files or expand
    entities, whichever lxml is installed: older ones resolve external
    entities by default."""

    SECRET = "s3cret-file-content"

    def setUp(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        secret = os.path.join(tmp, "secret.txt")
        with open(secret, "w") as f:
            f.write(self.SECRET)
        dtd = os.path.join(tmp, "evil.dtd")
        with open(dtd, "w") as f:
            f.write('<!ENTITY loaded "%s">' % self.SECRET)
        self.secret_uri = pathlib.Path(secret).as_uri()
        self.dtd_uri = pathlib.Path(dtd).as_uri()

    def reply(self, dtd, body="", attrs=""):
        return ('<?xml version="1.0"?><!DOCTYPE rpc-reply [%s]>'
                '<rpc-reply xmlns="%s" message-id="1"%s>%s</rpc-reply>'
                % (dtd, BASE_NS_1_0, attrs, body))

    def assertParsedSafely(self, xml, check):
        """Parse *xml* every way ncclient parses a peer's XML. Each must refuse
        it, or return output that passes *check*."""
        junos = manager.make_device_handler({'name': 'junos'}).transform_reply()
        parsers = {
            "to_ele": lambda: "".join(to_ele(xml).itertext()),
            "to_ele huge_tree": lambda: "".join(to_ele(xml, huge_tree=True).itertext()),
            "parse_root": lambda: str(parse_root(xml)),
            "NCElement": lambda: NCElement(xml, junos).tostring.decode(),
            "NCElement huge_tree": lambda: NCElement(xml, junos, huge_tree=True).tostring.decode(),
            "Junos SAX filter": lambda: "".join(_get_sax_parser_root(xml).itertext()),
        }
        for name, parse in parsers.items():
            with self.subTest(parser=name):
                try:
                    output = parse()
                except etree.XMLSyntaxError:
                    continue
                check(output)

    def assertNoSecret(self, output):
        self.assertNotIn(self.SECRET, output)

    def test_external_entity_not_read(self):
        xml = self.reply('<!ENTITY x SYSTEM "%s">' % self.secret_uri,
                         '<rpc-error><error-message>&x;</error-message></rpc-error>')
        self.assertParsedSafely(xml, self.assertNoSecret)

    def test_external_parameter_entity_not_loaded(self):
        # The loaded DTD would define &loaded; for the body and the attribute
        xml = self.reply('<!ENTITY %% p SYSTEM "%s"> %%p;' % self.dtd_uri,
                         '<data>&loaded;</data>', ' a="&loaded;"')
        self.assertParsedSafely(xml, self.assertNoSecret)

    def test_entities_not_expanded(self):
        # "Billion laughs": 3MB of text from a few hundred bytes. lxml before
        # 5.0 expands it all when huge_tree is set.
        dtd = '<!ENTITY l0 "lol">' + "".join(
            '<!ENTITY l%d "%s">' % (i, "&l%d;" % (i - 1) * 10) for i in range(1, 7))
        xml = self.reply(dtd, '<data>&l6;</data>')
        self.assertParsedSafely(xml, lambda output: self.assertLess(len(output), 10000))

    def test_predefined_entities_and_character_references(self):
        xml = ('<rpc-reply xmlns="%s" message-id="1" a="&lt;&#65;">'
               '<data>&amp;&#x263A;</data></rpc-reply>' % BASE_NS_1_0)
        self.assertEqual(to_ele(xml).findtext("{%s}data" % BASE_NS_1_0), "&\u263a")
        self.assertEqual(parse_root(xml)[1]["a"], "<A")
        junos = manager.make_device_handler({'name': 'junos'}).transform_reply()
        self.assertEqual(NCElement(xml, junos).findtext("data"), "&\u263a")
        self.assertEqual(_get_sax_parser_root(xml).findtext("{%s}data" % BASE_NS_1_0), "&\u263a")
