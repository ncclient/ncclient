# Copyright 2009 Shikhar Bhushan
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

import enum

from ncclient._types import Datastore
from ncclient._types import Origin
from ncclient.namespaces import IETF
from ncclient.operations.errors import OperationError
from ncclient.operations.rpc import RPC, RPCReply

from ncclient.xml_ import (
    NETCONF_MONITORING_NS, NETCONF_WITH_DEFAULTS_NS, new_ele, qualify, sub_ele_ns, to_xml)
from lxml import etree

from ncclient.operations import util


class GetDataError(OperationError):
    """Generic error class returned from invalid GetData requests"""

class WithDefaultsError(OperationError):

    """Invalid 'with-defaults' mode or capability URI"""


class GetReply(RPCReply):

    """Adds attributes for the *data* element to `RPCReply`."""

    def _parsing_hook(self, root):
        self._data = None
        if not self._errors:
            self._data = root.find(qualify("data"))

    @property
    def data_ele(self):
        "*data* element as an :class:`~xml.etree.ElementTree.Element`"
        if not self._parsed:
            self.parse()
        return self._data

    @property
    def data_xml(self):
        "*data* element as an XML string"
        if not self._parsed:
            self.parse()
        return to_xml(self._data)

    data = data_ele
    "Same as :attr:`data_ele`"


class GetSchemaReply(GetReply):
    """Reply for GetSchema called with specific parsing hook."""

    def _parsing_hook(self, root):
        self._data = None
        if not self._errors:
            self._data = root.find(qualify("data", NETCONF_MONITORING_NS)).text


class Get(RPC):

    "The *get* RPC."

    REPLY_CLS = GetReply
    "See :class:`GetReply`."

    def request(self, filter=None, with_defaults=None):
        """Retrieve running configuration and device state information.

        *filter* specifies the portion of the configuration to retrieve (by default entire configuration is retrieved)

        *with_defaults* defines an explicit method of retrieving default values from the configuration (see :rfc:`6243`)

        :seealso: :ref:`filter_params`
        """
        node = new_ele("get")
        if filter is not None:
            node.append(util.build_filter(filter))
        if with_defaults is not None:
            self._assert(":with-defaults")
            _append_with_defaults_mode(
                node,
                with_defaults,
                self._session.server_capabilities,
            )
        return self._request(node)


def _append_with_defaults_mode(node, mode, capabilities, ns=NETCONF_WITH_DEFAULTS_NS):
    _validate_with_defaults_mode(mode, capabilities)
    with_defaults_element = sub_ele_ns(
        node,
        "with-defaults",
        ns,
    )
    with_defaults_element.text = mode


def _validate_with_defaults_mode(mode, capabilities):
    valid_modes = _get_valid_with_defaults_modes(capabilities)
    if mode.strip().lower() not in valid_modes:
        raise WithDefaultsError(
            "Invalid 'with-defaults' mode '{provided}'; the server only "
            "supports the following: {options}".format(
                provided=mode,
                options=', '.join(valid_modes)
            )
        )


def _get_valid_with_defaults_modes(capabilities):
    """Reference: https://tools.ietf.org/html/rfc6243#section-4.3"""
    capability = capabilities[":with-defaults"]

    try:
        valid_modes = [capability.parameters["basic-mode"]]
    except KeyError:
        raise WithDefaultsError(
            "Invalid 'with-defaults' capability URI advertised by the server; "
            "missing 'basic-mode' parameter"
        )

    try:
        also_supported = capability.parameters["also-supported"]
    except KeyError:
        return valid_modes

    valid_modes.extend(also_supported.split(","))

    return valid_modes


class GetConfig(RPC):

    """The *get-config* RPC."""

    REPLY_CLS = GetReply
    """See :class:`GetReply`."""

    def request(self, source, filter=None, with_defaults=None):
        """Retrieve all or part of a specified configuration.

        *source* name of the configuration datastore being queried

        *filter* specifies the portion of the configuration to retrieve (by default entire configuration is retrieved)

        *with_defaults* defines an explicit method of retrieving default values from the configuration (see :rfc:`6243`)

        :seealso: :ref:`filter_params`"""
        node = new_ele("get-config")
        node.append(util.datastore_or_url("source", source, self._assert))
        if filter is not None:
            node.append(util.build_filter(filter))
        if with_defaults is not None:
            self._assert(":with-defaults")
            _append_with_defaults_mode(
                node,
                with_defaults,
                self._session.server_capabilities,
            )
        return self._request(node)


class GetDataReply(GetReply):

    """Adds attributes for the *data* element of a *get-data* reply."""

    def _parsing_hook(self, root):
        self._data = None
        if not self._errors:
            # RFC 8526 puts <data> in the ietf-netconf-nmda namespace; accept
            # the base namespace too, for servers that get it wrong.
            self._data = root.find(qualify("data", IETF.nsmap["ncds"]))
            if self._data is None:
                self._data = root.find(qualify("data"))


def _get_data_name(value, choices, what):
    """Return the name of *value*, a string or `ncclient._types` enum, if it's in *choices*."""
    if isinstance(value, enum.Enum):
        value = value.name.lower().replace("_", "-")
    if value not in choices:
        raise GetDataError("Invalid %s %r; must be one of: %s" % (what, value, ", ".join(choices)))
    return value


class GetData(RPC):

    """The *get-data* RPC (:rfc:`8526`), for servers that support NMDA (:rfc:`8342`)."""

    REPLY_CLS = GetDataReply
    """See :class:`GetDataReply`."""

    # Send the datastore as the identity "ds:running", as RFC 8526 requires,
    # rather than as just "running".
    _DATASTORE_PREFIX = True

    def request(self, datastore, filter=None, config_filter=None, origin_filters=None,
                negated_origin_filters=None, max_depth=None, with_origin=False,
                with_defaults=None):
        """Retrieve data from an NMDA datastore.

        *datastore* is the name of the datastore: ``running``, ``candidate``, ``startup``,
        ``intended`` or ``operational``.

        *filter* specifies the portion of the data to retrieve, as for :meth:`Get.request`

        *config_filter* ``True`` retrieves only configuration (``config true``) nodes and
        ``False`` only state (``config false``) nodes; by default, both are retrieved

        *origin_filters* or *negated_origin_filters* is a list of origins (``intended``,
        ``dynamic``, ``system``, ``learned``, ``default`` or ``unknown``): retrieve only nodes
        with, or without, one of them. Only for the ``operational`` datastore.

        *max_depth* limits the number of levels of the data tree retrieved, from 1 to 65535

        *with_origin* annotates the data retrieved with its origin. Only for the
        ``operational`` datastore.

        *with_defaults* defines an explicit method of retrieving default values (see
        :rfc:`6243`)

        :seealso: :ref:`filter_params`"""
        datastore = _get_data_name(datastore, [d.name.lower() for d in Datastore], "datastore")
        origins = [o.name.lower() for o in Origin]
        if max_depth is not None and (type(max_depth) is not int or not 1 <= max_depth <= 65535):
            raise GetDataError("Invalid max_depth %r; must be an int from 1 to 65535" % (max_depth,))

        ncds = IETF.nsmap["ncds"]
        node = etree.Element(qualify("get-data", ncds), nsmap={None: ncds})
        if self._DATASTORE_PREFIX:
            ds = sub_ele_ns(node, "datastore", ncds, nsmap={"ds": IETF.nsmap["ds"]})
            ds.text = "ds:" + datastore
        else:
            sub_ele_ns(node, "datastore", ncds).text = datastore
        if filter is not None:
            node.append(util.build_filter(filter, capcheck=self._assert, nmda=True))
        if config_filter is not None:
            sub_ele_ns(node, "config-filter", ncds).text = "true" if config_filter else "false"
        for name, tag, values in (
                ("origin_filters", "origin-filter", origin_filters),
                ("negated_origin_filters", "negated-origin-filter", negated_origin_filters)):
            if values is None:
                continue
            if isinstance(values, (str, enum.Enum)):
                raise GetDataError("%s must be a list of origins" % name)
            for value in values:
                sub_ele_ns(node, tag, ncds, nsmap={"or": IETF.nsmap["or"]}).text = (
                    "or:" + _get_data_name(value, origins, "origin"))
        if max_depth is not None:
            sub_ele_ns(node, "max-depth", ncds).text = str(max_depth)
        if with_origin:
            sub_ele_ns(node, "with-origin", ncds)
        if with_defaults is not None:
            self._assert(":with-defaults")
            if isinstance(with_defaults, enum.Enum):
                with_defaults = with_defaults.name.lower().replace("_", "-")
            # Not NETCONF_WITH_DEFAULTS_NS: get-data uses the grouping, so the
            # leaf is in ietf-netconf-nmda's namespace.
            _append_with_defaults_mode(node, with_defaults, self._session.server_capabilities,
                                       ns=ncds)
        return self._request(node)


class GetSchema(RPC):

    """The *get-schema* RPC."""

    REPLY_CLS = GetSchemaReply
    """See :class:`GetReply`."""

    def request(self, identifier, version=None, format=None):
        """Retrieve a named schema, with optional revision and type.

        *identifier* name of the schema to be retrieved

        *version* version of schema to get

        *format* format of the schema to be retrieved, yang is the default

        :seealso: :ref:`filter_params`"""
        self._huge_tree = True
        node = etree.Element(qualify("get-schema",NETCONF_MONITORING_NS))
        if identifier is not None:
            elem = etree.Element(qualify("identifier",NETCONF_MONITORING_NS))
            elem.text = identifier
            node.append(elem)
        if version is not None:
            elem = etree.Element(qualify("version",NETCONF_MONITORING_NS))
            elem.text = version
            node.append(elem)
        if format is not None:
            elem = etree.Element(qualify("format",NETCONF_MONITORING_NS))
            elem.text = format
            node.append(elem)
        return self._request(node)

class Dispatch(RPC):

    """Generic retrieving wrapper"""

    REPLY_CLS = RPCReply
    """See :class:`RPCReply`."""

    def request(self, rpc_command, source=None, filter=None):
        """
        *rpc_command* specifies rpc command to be dispatched either in plain text or in xml element format (depending on command)

        *source* name of the configuration datastore being queried

        *filter* specifies the portion of the configuration to retrieve (by default entire configuration is retrieved)

        :seealso: :ref:`filter_params`

        Examples of usage::

            dispatch('clear-arp-table')

        or dispatch element like ::

            xsd_fetch = new_ele('get-xnm-information')
            sub_ele(xsd_fetch, 'type').text="xml-schema"
            sub_ele(xsd_fetch, 'namespace').text="junos-configuration"
            dispatch(xsd_fetch)
        """


        if etree.iselement(rpc_command):
            node = rpc_command
        else:
            node = new_ele(rpc_command)
        if source is not None:
            node.append(util.datastore_or_url("source", source, self._assert))
        if filter is not None:
            node.append(util.build_filter(filter))

        return self._request(node)
