from ncclient.operations import OperationError
from ncclient.xml_ import *

from ncclient.namespaces import Nokia
from ncclient.operations.retrieve import GetData
from ncclient.operations.rpc import RPC

def global_operations(node):
    """Instantiate an SR OS global operation action element

    Args:
        node: A string representing the top-level action for a
            given global operation.
    Returns:
        A tuple of 'lxml.etree._Element' values.  The first value
        represents the top-level YANG action element and the second
        represents the caller supplied initial node.
    """
    parent, child = yang_action('global-operations',
            attrs={'xmlns': Nokia.nsmap['oper-global']})
    ele = sub_ele(child, node)
    return (parent, ele)

class SrosGetData(GetData):
    """Override RFC8526 get-data RPC for SR OS datastore ns handling
    """

    def request(self, datastore, filter=None, config_filter=False,
            origin_filters=[], negated_origin_filters=[], max_depth=None,
            with_origin=None, with_defaults=None):
        """Construct the request for an SR OS specific get-data RPC

        See operations.retrieve.GetData.request for the parent
        implementation.

        This method marshals all inputs from the caller prepending an
        additional argument for special handling of the namespace
        element.

        NOTE: This helper method will be deprecated at some point in the
        future.

        Args:
            datastore: A valid _types.Datastore enum value representing
                a datastore to query [mandatory]
            filter: A tuple, list or string representing filter data
            config_filter: A boolean value representing to only return
                config=true (r/w) nodes from the requested datastore
            origin_filters: A list of _types.Origin values
            negated_origin_filters: A list of _types.Origin values
            max_depth: None for 'unbounded', otherwise an integer value
                between 1-65535
            with_origin: A boolean value representing to return origin
                metadata in responses
            with_defaults: A _types.WithDefaults enum value
                representing to return default data according to
                RFC6243
        Returns:
            A modified call to the parent class request which returns a
            ncclient.xml_.NCElement representing the serialized NETCONF
            RPC request.
        """
        ## Ensure call to super() is python2 compatible
        return super(SrosGetData, self).request(datastore, filter, config_filter,
                origin_filters, negated_origin_filters, max_depth,
                with_origin, with_defaults, strip_ns=True)

class MdCliRawCommand(RPC):
    def request(self, command=None):
        """Construct the request for the <md-cli-raw-command> RPC

        Marshal an SR OS MD-CLI command over NETCONF.  The returned
        results will be the raw CLI output encapsulated within XML
        elements for deserialization.

        Args:
            command: A string value representing an MD-CLI command to
                be invoked
        Returns:
            An ncclient.xml_.NCElement object representing the
            serialized NETCONF RPC request.
        """
        node, raw_cmd_node = global_operations('md-cli-raw-command')
        sub_ele(raw_cmd_node, 'md-cli-input-line').text = command
        self._huge_tree = True
        return self._request(node)


class Commit(RPC):
    "`commit` RPC. Depends on the `:candidate` capability, and the `:confirmed-commit`."

    DEPENDS = [':candidate']

    def request(self, confirmed=False, timeout=None, persist=None, persist_id=None, comment=None):
        """Commit the candidate configuration as the device's new current configuration. Depends on the `:candidate` capability.

        A confirmed commit (i.e. if *confirmed* is `True`) is reverted if there is no followup commit within the *timeout* interval. If no timeout is specified the confirm timeout defaults to 600 seconds (10 minutes). A confirming commit may have the *confirmed* parameter but this is not required. Depends on the `:confirmed-commit` capability.

        *confirmed* whether this is a confirmed commit

        *timeout* specifies the confirm timeout in seconds

        *persist* make the confirmed commit survive a session termination, and set a token on the ongoing confirmed commit

        *persist_id* value must be equal to the value given in the <persist> parameter to the original <commit> operation.

        *comment* a descriptive text comment that will be associated with the commit action. This is useful for logging or audit purposes.
        """

        node = new_ele("commit")
        if comment and comment.strip():
            sub_ele(node, "comment",
                    attrs={'xmlns': "urn:nokia.com:sros:ns:yang:sr:ietf-netconf-augments"}).text = comment

        if persist and persist_id:
            raise OperationError("Invalid operation as persist cannot be present with persist-id")
        if confirmed:
            self._assert(":confirmed-commit")
            sub_ele(node, "confirmed")
            if timeout is not None:
                sub_ele(node, "confirm-timeout").text = timeout
            if persist is not None:
                sub_ele(node, "persist").text = persist
        if persist_id:
            sub_ele(node, "persist-id").text = persist_id

        return self._request(node)
