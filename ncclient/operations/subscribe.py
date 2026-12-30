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
from datetime import datetime

from lxml import etree

from ncclient.operations.rpc import RPC, RPCReply

from ncclient.xml_ import NETCONF_NOTIFICATION_NS, new_ele_ns, qualify, sub_ele_ns, to_ele

from ncclient.operations import util
from ncclient._types import Datastore
from ncclient.namespaces import IETF

class CreateSubscription(RPC):
    "`create-subscription` RPC. Depends on the `:notification` capability."

    DEPENDS = [':notification']

    def request(self, filter=None, stream_name=None, start_time=None, stop_time=None):
        """Creates a subscription for notifications from the server.

        *filter* specifies the subset of notifications to receive (by
        default all notificaitons are received)

        :seealso: :ref:`filter_params`

        *stream_name* specifies the notification stream name. The
        default is None meaning all streams.

        *start_time* triggers the notification replay feature to
        replay notifications from the given time. The default is None,
        meaning that this is not a replay subscription. The format is
        an RFC 3339/ISO 8601 date and time.

        *stop_time* indicates the end of the notifications of
        interest. This parameter must be used with *start_time*. The
        default is None, meaning that (if *start_time* is present) the
        notifications will continue until the subscription is
        terminated. The format is an RFC 3339/ISO 8601 date and time.

        """
        node = new_ele_ns("create-subscription", NETCONF_NOTIFICATION_NS)
        if filter is not None:
            node.append(util.build_filter(filter, ns=NETCONF_NOTIFICATION_NS))
        if stream_name is not None:
            sub_ele_ns(node, "stream", NETCONF_NOTIFICATION_NS).text = stream_name

        if start_time is not None:
            sub_ele_ns(node, "startTime", NETCONF_NOTIFICATION_NS).text = start_time

        if stop_time is not None:
            if start_time is None:
                raise ValueError("You must provide start_time if you provide stop_time")
            sub_ele_ns(node, "stopTime", NETCONF_NOTIFICATION_NS).text = stop_time

        return self._request(node)


# Subscribed notifications (RFC 8639) and YANG Push (RFC 8641)

_SN = IETF.nsmap["sn"]
_YP = IETF.nsmap["yp"]
_DATASTORES = [d.name.lower() for d in Datastore]


def _datastore_identity(datastore):
    if isinstance(datastore, enum.Enum):
        datastore = datastore.name.lower()
    if datastore not in _DATASTORES:
        raise ValueError("Invalid datastore %r; must be one of: %s"
                         % (datastore, ", ".join(_DATASTORES)))
    return "ds:" + datastore


def _date_and_time(value):
    return value.isoformat() if isinstance(value, datetime) else value


def _subscription_filter(spec, names):
    if not isinstance(spec, (tuple, list)):
        raise ValueError("filter must be a tuple ('subtree', criteria) or ('xpath', criteria), "
                         "or a list of subtree criteria")
    return util.build_filter(spec, names=names)


def _add_target(node, datastore, stream, filter, replay_start_time):
    """Add the target of a subscription: an event stream (RFC 8639) or a
    datastore (RFC 8641), with its filter."""
    if datastore is not None:
        ds = sub_ele_ns(node, "datastore", _YP, nsmap={"ds": IETF.nsmap["ds"]})
        ds.text = _datastore_identity(datastore)
        if filter is not None:
            node.append(_subscription_filter(
                filter, (_YP, "datastore-xpath-filter", "datastore-subtree-filter")))
    else:
        if stream is not None:
            sub_ele_ns(node, "stream", _SN).text = stream
        if filter is not None:
            node.append(_subscription_filter(
                filter, (_SN, "stream-xpath-filter", "stream-subtree-filter")))
        if replay_start_time is not None:
            sub_ele_ns(node, "replay-start-time", _SN).text = _date_and_time(replay_start_time)


def _add_update_trigger(node, period, dampening_period, sync_on_start):
    """Add RFC 8641's update trigger: periodic or on-change."""
    if period is not None:
        periodic = sub_ele_ns(node, "periodic", _YP)
        sub_ele_ns(periodic, "period", _YP).text = str(int(period))
    elif dampening_period is not None or sync_on_start is not None:
        on_change = sub_ele_ns(node, "on-change", _YP)
        if dampening_period is not None:
            sub_ele_ns(on_change, "dampening-period", _YP).text = str(int(dampening_period))
        if sync_on_start is not None:
            sub_ele_ns(on_change, "sync-on-start", _YP).text = "true" if sync_on_start else "false"


def _reply_ok(raw):
    return to_ele(raw).find(qualify("ok")) is not None


class EstablishSubscriptionReply(RPCReply):

    """Reply to :class:`EstablishSubscription`."""

    def _parsing_hook(self, root):
        id = root.find(qualify("id", _SN))
        self._subscription_id = int(id.text) if id is not None and id.text else None

    @property
    def id(self):
        """The id of the new subscription, as an int, or ``None`` if the
        request failed."""
        if not self._parsed:
            self.parse()
        return self._subscription_id

    subscription_id = id
    "Same as :attr:`id`, as in the CiscoDevNet fork of ncclient."


class EstablishSubscription(RPC):

    """The *establish-subscription* RPC: a dynamic subscription to an event
    stream (:rfc:`8639`) or to a datastore (YANG Push, :rfc:`8641`).

    **Provisional:** may change in any 0.9.x release."""

    REPLY_CLS = EstablishSubscriptionReply
    """See :class:`EstablishSubscriptionReply`."""

    _callback = None
    _errback = None

    def request(self, callback=None, errback=None, *, datastore=None, stream=None, filter=None,
                period=None, dampening_period=None, sync_on_start=None,
                replay_start_time=None, stop_time=None):
        """Establish a subscription and return the reply, whose
        :attr:`~EstablishSubscriptionReply.id` is the subscription's id.

        *callback* is called with each of the subscription's notifications,
        a :class:`~ncclient.transport.notify.YangPushNotification` or a
        :class:`~ncclient.transport.notify.SubscriptionStateNotification`.
        *errback* is called instead with ``subscription-terminated`` and
        ``subscription-suspended`` notifications, and with the exception if the
        session ends unexpectedly. Both run on the session thread, so they
        should return quickly. Notifications without a callback or errback to
        go to are queued for :meth:`~ncclient.manager.Manager.take_notification`.

        Give one of:

        * *datastore*, the name of an NMDA datastore (``running``,
          ``operational``, …), for YANG Push. Also give *period*, the interval
          between periodic updates, or *dampening_period* (which may be 0)
          and/or *sync_on_start*, for on-change updates. Both periods are in
          centiseconds (hundredths of a second).
        * *stream*, the name of an event stream, e.g. ``NETCONF``.
          *replay_start_time* replays the stream's events from that time.

        *filter* selects what to subscribe to, as for
        :meth:`~ncclient.manager.Manager.get`: ``("subtree", criteria)``,
        ``("xpath", expression)`` or ``("xpath", (nsmap, expression))``.

        *stop_time* ends the subscription at that time.

        Times are :class:`~datetime.datetime` objects or RFC 3339 strings.

        :seealso: :ref:`filter_params`
        """
        if (datastore is None) == (stream is None):
            raise ValueError("Give one of datastore or stream")
        if datastore is not None:
            if replay_start_time is not None:
                raise ValueError("replay_start_time is for stream subscriptions")
            if period is not None and (dampening_period is not None or sync_on_start is not None):
                raise ValueError("Give period for periodic updates, or dampening_period and/or "
                                 "sync_on_start for on-change updates, not both")
            if period is None and dampening_period is None and sync_on_start is None:
                raise ValueError("A datastore subscription needs period, dampening_period or "
                                 "sync_on_start")
        elif period is not None or dampening_period is not None or sync_on_start is not None:
            raise ValueError("period, dampening_period and sync_on_start are for datastore "
                             "subscriptions")

        node = etree.Element(qualify("establish-subscription", _SN), nsmap={None: _SN})
        _add_target(node, datastore, stream, filter, replay_start_time)
        if stop_time is not None:
            sub_ele_ns(node, "stop-time", _SN).text = _date_and_time(stop_time)
        _add_update_trigger(node, period, dampening_period, sync_on_start)

        self._callback, self._errback = callback, errback
        return self._request(node)

    def deliver_reply(self, raw):
        # On the session thread, before the next message is dispatched: the
        # subscription is registered before its first notification arrives.
        if self._callback is not None or self._errback is not None:
            id = self._subscription_id_in(raw)
            if id is not None:
                self._session._subscriptions.add(id, self._callback, self._errback)
        super().deliver_reply(raw)

    def _subscription_id_in(self, raw):
        id = to_ele(raw).find(qualify("id", _SN))
        return int(id.text) if id is not None and id.text else None


class ModifySubscription(RPC):

    """The *modify-subscription* RPC (:rfc:`8639`, :rfc:`8641`).

    **Provisional:** may change in any 0.9.x release."""

    def request(self, id, *, datastore=None, filter=None, period=None, dampening_period=None,
                stop_time=None):
        """Change the subscription *id*.

        The RFCs require the subscription's target: give *datastore* for a
        datastore subscription, with an optional new *filter*, or a new
        *filter* (an event stream filter) for a stream subscription.

        *period* or *dampening_period* changes a datastore subscription's
        update interval (some servers require one of them), and *stop_time*
        its end time. See :meth:`EstablishSubscription.request`."""
        if datastore is None and filter is None:
            raise ValueError("Give datastore for a datastore subscription, or filter for a "
                             "stream subscription")
        if datastore is None and (period is not None or dampening_period is not None):
            raise ValueError("period and dampening_period are for datastore subscriptions")
        if period is not None and dampening_period is not None:
            raise ValueError("Give period or dampening_period, not both")
        node = etree.Element(qualify("modify-subscription", _SN), nsmap={None: _SN})
        sub_ele_ns(node, "id", _SN).text = str(int(id))
        _add_target(node, datastore, None, filter, None)
        if stop_time is not None:
            sub_ele_ns(node, "stop-time", _SN).text = _date_and_time(stop_time)
        _add_update_trigger(node, period, dampening_period, None)
        return self._request(node)


class DeleteSubscription(RPC):

    """The *delete-subscription* RPC (:rfc:`8639`), for a subscription of this
    session.

    **Provisional:** may change in any 0.9.x release."""

    _NAME = "delete-subscription"

    def request(self, id):
        """Delete the subscription *id*. Its callbacks aren't told about it,
        nor called with what the server still sends for it."""
        self._subscription_id = int(id)
        node = self._build(self._subscription_id)
        # Before sending: the server may send subscription-terminated as soon
        # as it has replied.
        self._session._subscriptions.set_closing(self._subscription_id, True)
        try:
            return self._request(node)
        except Exception:
            self._session._subscriptions.set_closing(self._subscription_id, False)
            raise

    def _build(self, id):
        node = etree.Element(qualify(self._NAME, _SN), nsmap={None: _SN})
        sub_ele_ns(node, "id", _SN).text = str(id)
        return node

    def _succeeded(self, raw):
        return _reply_ok(raw)

    def deliver_reply(self, raw):
        # On success the subscription stays registered, marked closing, until
        # the server's subscription-terminated (if any) removes it.
        if not self._succeeded(raw):
            self._session._subscriptions.set_closing(self._subscription_id, False)
        super().deliver_reply(raw)


class KillSubscription(DeleteSubscription):

    """The *kill-subscription* RPC (:rfc:`8639`), for any session's
    subscription; needs more privileges than *delete-subscription*.

    **Provisional:** may change in any 0.9.x release."""

    _NAME = "kill-subscription"

    def request(self, id):
        """Kill the subscription *id*."""
        return super().request(id)

