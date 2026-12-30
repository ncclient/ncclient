from lxml import etree

from ncclient.xml_ import qualify, sub_ele_ns, to_ele
from ncclient.namespaces import IETF
from ncclient.operations import subscribe
from ncclient.operations.rpc import RPC, RPCReply

class SaveConfig(RPC):
    def request(self):
        node = etree.Element(qualify('save-config', "http://cisco.com/yang/cisco-ia"))
        return self._request(node)


# Dynamic subscriptions as IOS XE implements them: the pre-RFC drafts of
# subscribed notifications and YANG Push, with the API of the CiscoDevNet
# fork of ncclient. Notifications are routed as for the RFC operations
# (see ncclient.operations.subscribe).

_EVN = IETF.event_notifications
_YP = IETF.nsmap["yp"]


def _result_ok(result):
    return result is not None and result.split(":")[-1] == "ok"


class SubscriptionResultReply(RPCReply):

    """Reply to IOS XE's :class:`EstablishSubscription` and
    :class:`DeleteSubscription`."""

    def _parsing_hook(self, root):
        self._subscription_result = root.findtext(qualify("subscription-result", _EVN))
        id = root.findtext(qualify("subscription-id", _EVN))
        self._subscription_id = int(id) if id else None

    @property
    def subscription_result(self):
        """The ``subscription-result``, e.g. ``notif-bis:ok``, or ``None``."""
        if not self._parsed:
            self.parse()
        return self._subscription_result

    @property
    def subscription_id(self):
        """The id of the new subscription, as an int, or ``None``."""
        if not self._parsed:
            self.parse()
        return self._subscription_id

    id = subscription_id
    "Same as :attr:`subscription_id`, as in the RFC reply."


class EstablishSubscription(subscribe.EstablishSubscription):

    """IOS XE's (pre-RFC) *establish-subscription*.

    **Provisional:** may change in any 0.9.x release."""

    REPLY_CLS = SubscriptionResultReply

    def request(self, callback, errback, xpath=None, period=None, dampening_period=None,
                streamns=None, streamident=None):
        """Subscribe to the YANG Push stream, or to the stream *streamident*
        in the namespace *streamns*, filtered by the XPath expression
        *xpath*. YANG Push subscriptions need *period*, for periodic updates,
        or *dampening_period*, for on-change updates, both in centiseconds.

        *callback* and *errback* are as for
        :meth:`ncclient.operations.EstablishSubscription.request`. The reply's
        :attr:`~SubscriptionResultReply.subscription_result` ends in ``ok`` if
        the subscription was made."""
        if xpath is None:
            raise ValueError("Must have xpath")
        if period is not None and dampening_period is not None:
            raise ValueError("Can only have one of period and dampening_period")
        if streamident is not None:
            if period is not None or dampening_period is not None:
                raise ValueError("Cannot combine custom stream with periodic or on-change")
            if streamns is None:
                raise ValueError("Must specify namespace for custom stream")
        elif period is None and dampening_period is None:
            raise ValueError("Must have at least one of period, dampening_period or "
                             "streamident")

        node = etree.Element(qualify("establish-subscription", _EVN),
                             nsmap={None: _EVN, "yp": _YP})
        if streamident is not None:
            stream = etree.SubElement(node, qualify("stream", _EVN), nsmap={"ns1": streamns})
            stream.text = "ns1:" + streamident
        else:
            sub_ele_ns(node, "stream", _EVN).text = "yp:yang-push"
        sub_ele_ns(node, "xpath-filter", _YP).text = xpath
        if period is not None:
            sub_ele_ns(node, "period", _YP).text = str(int(period))
        elif dampening_period is not None:
            sub_ele_ns(node, "dampening-period", _YP).text = str(int(dampening_period))

        self._callback, self._errback = callback, errback
        return self._request(node)

    def _subscription_id_in(self, raw):
        id = to_ele(raw).findtext(qualify("subscription-id", _EVN))
        return int(id) if id else None


class DeleteSubscription(subscribe.DeleteSubscription):

    """IOS XE's (pre-RFC) *delete-subscription*.

    **Provisional:** may change in any 0.9.x release."""

    REPLY_CLS = SubscriptionResultReply

    def request(self, subscription_id):
        """Delete the subscription *subscription_id*, as for
        :meth:`ncclient.operations.DeleteSubscription.request`."""
        return super().request(subscription_id)

    def _build(self, id):
        node = etree.Element(qualify("delete-subscription", _EVN), nsmap={None: _EVN})
        sub_ele_ns(node, "subscription-id", _EVN).text = str(id)
        return node

    def _succeeded(self, raw):
        root = to_ele(raw)
        return (root.find(qualify("ok")) is not None
                or _result_ok(root.findtext(qualify("subscription-result", _EVN))))

    def deliver_reply(self, raw):
        # IOS XE sends nothing more for a deleted subscription, not even
        # subscription-terminated, and its updates arrive before this reply:
        # forget it now rather than keep it closing.
        if self._succeeded(raw):
            self._session._subscriptions.remove(self._subscription_id)
        super().deliver_reply(raw)
