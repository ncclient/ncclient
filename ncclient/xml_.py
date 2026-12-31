# Copyright 2009 Shikhar Bhushan
# Copyright 2011 Leonidas Poulopoulos
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"Methods for creating, parsing, and dealing with XML and ElementTree objects."


import io
import types
from io import BytesIO, StringIO

from lxml import etree

# In case issues come up with XML generation/parsing
# make sure you have the ElementTree v1.2.7+ lib as
# well as lxml v3.0+

from ncclient import NCClientError
from ncclient.namespaces import IETF

# NETCONF doesn't use DTDs, so one must not make ncclient read local files,
# use the network or expand entities. Older lxml resolves external entities by
# default.
_NO_ENTITIES = dict(resolve_entities=False, no_network=True)

# ncclient parses a str by encoding it as UTF-8, so the parsers are told so: an
# encoding declaration in the str is stale, and must not override it (#718).
parser = etree.XMLParser(recover=False, encoding='UTF-8', **_NO_ENTITIES)
huge_parser = etree.XMLParser(recover=False, huge_tree=True, encoding='UTF-8', **_NO_ENTITIES)


def _get_parser(huge_tree=False):
    return huge_parser if huge_tree else parser


class XMLError(NCClientError):
    pass

### Namespace-related

#: Base NETCONF namespace
BASE_NS_1_0 = "urn:ietf:params:xml:ns:netconf:base:1.0"
#: YANG (RFC 6020/RFC 7950) namespace
YANG_NS_1_0 = "urn:ietf:params:xml:ns:yang:1"
#: NXOS_1_0
NXOS_1_0 = "http://www.cisco.com/nxos:1.0"
#: NXOS_IF
NXOS_IF = "http://www.cisco.com/nxos:1.0:if_manager"
#: Namespace for Tail-f core data model
TAILF_AAA_1_1 = "http://tail-f.com/ns/aaa/1.1"
#: Namespace for Tail-f execd data model
TAILF_EXECD_1_1 = "http://tail-f.com/ns/execd/1.1"
#: Namespace for Cisco data model
CISCO_CPI_1_0 = "http://www.cisco.com/cpi_10/schema"
#: Namespace for Flowmon data model
FLOWMON_1_0 = "http://www.liberouter.org/ns/netopeer/flowmon/1.0"
#: Namespace for Juniper 9.6R4. Tested with Junos 9.6R4+
JUNIPER_1_1 = "http://xml.juniper.net/xnm/1.1/xnm"
#: Namespace for Huawei data model
HUAWEI_NS = "http://www.huawei.com/netconf/vrp"
#: Namespace for Huawei private
HW_PRIVATE_NS = "http://www.huawei.com/netconf/capability/base/1.0"
#: Namespace for H3C data model
H3C_DATA_1_0 = "http://www.h3c.com/netconf/data:1.0"
#: Namespace for H3C config model
H3C_CONFIG_1_0 = "http://www.h3c.com/netconf/config:1.0"
#: Namespace for H3C action model
H3C_ACTION_1_0 = "http://www.h3c.com/netconf/action:1.0"
#: Namespace for netconf monitoring
NETCONF_MONITORING_NS = "urn:ietf:params:xml:ns:yang:ietf-netconf-monitoring"
#: Namespace for netconf notifications
NETCONF_NOTIFICATION_NS = "urn:ietf:params:xml:ns:netconf:notification:1.0"
#: Namespace for netconf with-defaults (RFC 6243)
NETCONF_WITH_DEFAULTS_NS = "urn:ietf:params:xml:ns:yang:ietf-netconf-with-defaults"
#: Namespace for Alcatel-Lucent SR OS Base r13 YANG models
ALU_CONFIG = "urn:alcatel-lucent.com:sros:ns:yang:conf-r13"
#: Namespace for Nokia SR OS global operations
SROS_GLOBAL_OPS_NS = "urn:nokia.com:sros:ns:yang:sr:oper-global"


register_namespace = etree.register_namespace

for (ns, pre) in {
    BASE_NS_1_0: 'nc',
    NETCONF_MONITORING_NS: 'ncm',
    NXOS_1_0: 'nxos',
    NXOS_IF: 'if',
    TAILF_AAA_1_1: 'aaa',
    TAILF_EXECD_1_1: 'execd',
    CISCO_CPI_1_0: 'cpi',
    FLOWMON_1_0: 'fm',
    JUNIPER_1_1: 'junos',
}.items():
    register_namespace(pre, ns)

qualify = lambda tag, ns=BASE_NS_1_0: tag if ns is None else "{%s}%s" % (ns, tag)
"""Qualify a *tag* name with a *namespace*, in :mod:`~xml.etree.ElementTree` fashion i.e. *{namespace}tagname*."""


def to_xml(ele, encoding="UTF-8", pretty_print=False):
    """Convert and return the XML for an *ele* (:class:`~xml.etree.ElementTree.Element`) as a
    string, starting with an XML declaration that names *encoding*.

    A string has no encoding of its own: the declaration describes the bytes you get by encoding
    it with *encoding* yourself. ncclient sends and parses strings as UTF-8, whatever their
    declaration says. ``None`` (ASCII, with character references) and ``"unicode"`` give a
    declaration without an encoding."""
    xml = etree.tostring(ele, encoding=encoding, pretty_print=pretty_print)
    if isinstance(xml, bytes):
        # The bytes are in the requested encoding (ASCII for None), not necessarily UTF-8 (#717)
        xml = xml.decode(encoding or 'ASCII')
        declared = '' if encoding is None else ' encoding="%s"' % encoding
    else:
        declared = ''  # encoding="unicode": lxml returned a str
    return xml if xml.startswith('<?xml') else '<?xml version="1.0"%s?>%s' % (declared, xml)


def to_ele(x, huge_tree=False):
    """Convert and return the :class:`~xml.etree.ElementTree.Element` for the XML document *x*. If *x* is already an :class:`~xml.etree.ElementTree.Element` simply returns that.

    *huge_tree*: parse XML with very deep trees and very long text content
    """
    return x if etree.iselement(x) else etree.fromstring(x.encode('UTF-8'), parser=_get_parser(huge_tree))


def parse_root(raw):
    "Efficiently parses the root element of a *raw* XML document, returning a tuple of its qualified name and attribute dictionary."
    fp = BytesIO(raw.encode('UTF-8'))
    for event, element in etree.iterparse(fp, events=('start',), encoding='UTF-8', **_NO_ENTITIES):
        return (element.tag, element.attrib)

def validated_element(x, tags=None, attrs=None):
    """Checks if the root element of an XML document or Element meets the supplied criteria.

    *tags* if specified is either a single allowable tag name or sequence of allowable alternatives

    *attrs* if specified is a sequence of required attributes, each of which may be a sequence of several allowable alternatives

    Raises :exc:`XMLError` if the requirements are not met.
    """
    ele = to_ele(x)
    if tags:
        if isinstance(tags, (str, bytes)):
            tags = [tags]
        if ele.tag not in tags:
            raise XMLError("Element [%s] does not meet requirement" % ele.tag)
    if attrs:
        for req in attrs:
            if isinstance(req, (str, bytes)): req = [req]
            for alt in req:
                if alt in ele.attrib:
                    break
            else:
                raise XMLError("Element [%s] does not have required attributes" % ele.tag)
    return ele

XPATH_NAMESPACES = {
    're':'http://exslt.org/regular-expressions'
}


class NCElement:
    """What a synchronous operation returns instead of an
    :class:`~ncclient.operations.RPCReply` when the device handler transforms
    replies (``transform_reply()``), as the Junos handler does."""

    def __init__(self, result, transform_reply, huge_tree=False):
        self.__result = result
        self.__transform_reply = transform_reply
        self.__huge_tree = huge_tree
        if isinstance(transform_reply, types.FunctionType):
            self.__doc = self.__transform_reply(result._root)
        else:
            self.__doc = self.remove_namespaces(self.__result)

    # Synchronous operations return an NCElement instead of an RPCReply for
    # device handlers that transform replies (#593). These delegate to the
    # original, untransformed reply so code written for RPCReply still works.

    @property
    def ok(self):
        """Same as :attr:`RPCReply.ok <ncclient.operations.RPCReply.ok>` of the original reply."""
        return self.__result.ok

    @property
    def error(self):
        """Same as :attr:`RPCReply.error <ncclient.operations.RPCReply.error>` of the original reply."""
        return self.__result.error

    @property
    def errors(self):
        """Same as :attr:`RPCReply.errors <ncclient.operations.RPCReply.errors>` of the original reply."""
        return self.__result.errors

    @property
    def xml(self):
        """Same as :attr:`RPCReply.xml <ncclient.operations.RPCReply.xml>`: the original *rpc-reply* as received."""
        return self.__result.xml

    @property
    def data(self):
        """Same as :attr:`GetReply.data <ncclient.operations.GetReply.data>`: the untransformed *data*
        element, for replies that have one (e.g. ``get`` and ``get_config``)."""
        return self.__result.data

    @property
    def root(self):
        """The transformed reply, as an lxml element: the one :meth:`xpath`, :meth:`find`,
        :meth:`findtext` and :meth:`findall` search, and :attr:`data_xml` serializes. It is
        not a copy, so changes to it change what they see.

        With an XSLT transform, such as the Junos handler's, it is the transformation's
        result. With a transform function, it is what the function returns: for the ALU and
        SR OS handlers, the reply's own root element. :attr:`xml` and :attr:`data` give the
        untransformed reply."""
        return self.__doc

    def xpath(self, expression, namespaces={}, **kwargs):
        """Perform XPath navigation on an object

        Args:
            expression: A string representing a compliant XPath
                expression.
            namespaces: Prefix mappings that extend or override the
                default XPath namespaces for this call only.
            ``**kwargs``: Passed through to lxml's xpath(), e.g. XPath
                variables (``val=...`` for ``$val``), ``extensions``
                or ``smart_strings``.
        Returns:
            A list of 'lxml.etree._Element' should a match on the
            expression be successful.  Otherwise, an empty list will
            be returned to the caller.
        """
        prefixes = XPATH_NAMESPACES
        if namespaces:
            prefixes = XPATH_NAMESPACES.copy()
            prefixes.update(namespaces)
        return self.__doc.xpath(expression, namespaces=prefixes, **kwargs)

    def find(self, expression):
        """return result for a call to lxml ElementPath find()"""
        self.__expression = expression
        return self.__doc.find(self.__expression)

    def findtext(self, expression):
        """return result for a call to lxml ElementPath findtext()"""
        self.__expression = expression
        return self.__doc.findtext(self.__expression)

    def findall(self, expression):
        """return result for a call to lxml ElementPath findall()"""
        self.__expression = expression
        return self.__doc.findall(self.__expression)

    def __str__(self):
        """syntactic sugar for str() - alias to tostring"""
        return self.tostring.decode('UTF-8')

    @property
    def tostring(self):
        """return a pretty-printed string output for rpc reply"""
        parser = etree.XMLParser(remove_blank_text=True, huge_tree=self.__huge_tree,
                                 **_NO_ENTITIES)
        outputtree = etree.XML(etree.tostring(self.__doc), parser)
        return etree.tostring(outputtree, pretty_print=True)

    @property
    def data_xml(self):
        """return an unmodified output for rpc reply"""
        return to_xml(self.__doc)

    def remove_namespaces(self, rpc_reply):
        """remove xmlns attributes from rpc reply"""
        self.__xslt=self.__transform_reply
        self.__parser = etree.XMLParser(remove_blank_text=True, huge_tree=self.__huge_tree,
                                        **_NO_ENTITIES)
        self.__xslt_doc = etree.parse(io.BytesIO(self.__xslt), self.__parser)
        self.__transform = etree.XSLT(self.__xslt_doc)
        # As bytes: lxml rejects a str that has an encoding declaration (#718)
        reply_parser = etree.XMLParser(remove_blank_text=True, huge_tree=self.__huge_tree,
                                       encoding='UTF-8', **_NO_ENTITIES)
        reply = etree.parse(io.BytesIO(str(rpc_reply).encode('UTF-8')), parser=reply_parser)
        self.__root = etree.fromstring(str(self.__transform(reply)), parser=self.__parser)
        return self.__root

def parent_ns(node):
    # A parsed element usually carries its namespace as the default
    # namespace, which lxml keys by None rather than a prefix.
    return node.nsmap.get(node.prefix)

def yang_action(name, attrs):
    """Instantiate a YANG action element

    Args:
        name: A string representing the first descendant name of the
            XML element for the YANG action.
        attrs: A dict of attributes to apply to the XML element
            (e.g. namespaces).
    Returns:
        A tuple of 'lxml.etree._Element' values.  The first value
        represents the top-level YANG action element and the second
        represents the caller supplied initial node.
    """
    node = new_ele('action', attrs={'xmlns': IETF.yang})
    return (node, sub_ele(node, name, attrs))


def replace_namespace(root, old_ns, new_ns):
    """
    Substitute old_ns with new_ns for all the xml elements including and below root
    :param root: top element (root for this change)
    :param old_ns: old namespace
    :param new_ns: new namespace
    :return:
    """
    for elem in root.getiterator():
        # Comments and processing instructions don't have a namespace;
        # their tag is a factory function, not a string
        if isinstance(elem.tag, str):
            # handle tag
            qtag = etree.QName(elem)
            if qtag.namespace == old_ns:
                elem.tag = etree.QName(new_ns, qtag.localname)

            # handle attributes
            attribs_dict = elem.attrib
            for attr in attribs_dict.keys():
                qattr = etree.QName(attr)
                if qattr.namespace == old_ns:
                    attribs_dict[etree.QName(new_ns, qattr.localname)] = attribs_dict.pop(attr)


new_ele_nsmap = lambda tag, nsmap, attrs={}, **extra: etree.Element(qualify(tag), attrs, nsmap, **extra)

new_ele = lambda tag, attrs={}, **extra: etree.Element(qualify(tag), attrs, **extra)

new_ele_ns = lambda tag, ns, attrs={}, **extra: etree.Element(qualify(tag,ns), attrs, **extra)

sub_ele = lambda parent, tag, attrs={}, **extra: etree.SubElement(parent, qualify(tag, parent_ns(parent)), attrs, **extra)

sub_ele_ns = lambda parent, tag, ns, attrs={}, **extra: etree.SubElement(parent, qualify(tag, ns), attrs, **extra)

sub_ele_nsmap = lambda parent, tag, nsmap, attrs={}, **extra: etree.SubElement(parent, qualify(tag), attrs, nsmap, **extra)
