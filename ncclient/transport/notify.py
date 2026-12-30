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


from datetime import datetime

from lxml import etree

from ncclient.namespaces import IETF
from ncclient.xml_ import to_ele

class Notification:
    def __init__(self, raw, root=None):
        self._raw = raw
        self._root_ele = to_ele(raw) if root is None else root

    @property
    def notification_ele(self):
        return self._root_ele

    @property
    def notification_xml(self):
        return self._raw


# YANG Push (RFC 8641) and subscribed notifications (RFC 8639). The pre-RFC
# drafts that IOS XE implements use other namespaces and element names in
# places; both are recognised.

_YP = IETF.nsmap['yp']
_SN = IETF.nsmap['sn']
_EVN = IETF.event_notifications

_PUSH_KINDS = ('push-update', 'push-change-update')
_STATE_KINDS = ('subscription-started', 'subscription-modified', 'subscription-terminated',
                'subscription-suspended', 'subscription-resumed', 'subscription-completed',
                'replay-completed')


class YangPushNotificationType:

    """The kinds of :class:`YangPushNotification`, as integers. Kept for
    code written against the CiscoDevNet fork of ncclient; prefer
    :attr:`YangPushNotification.kind`."""

    UNKNOWN = 0
    PUSH_UPDATE = 1
    PUSH_CHANGE_UPDATE = 2


class _SubscriptionNotification(Notification):

    def __init__(self, raw, root, body):
        super().__init__(raw, root)
        self._body = body
        qname = etree.QName(body)
        self._ns = qname.namespace
        self._kind = qname.localname
        # RFC 8639/8641 call it "id", the drafts "subscription-id"
        id = self._find('id', 'subscription-id')
        self._subscription_id = int(id.text) if id is not None and id.text else None

    def _find(self, *names):
        for name in names:
            found = self._body.find('{%s}%s' % (self._ns, name))
            if found is not None:
                return found
        return None

    @property
    def kind(self):
        """The notification's element name, e.g. ``push-update`` or
        ``subscription-terminated``."""
        return self._kind

    @property
    def subscription_id(self):
        """The id of the subscription the notification belongs to, as an int,
        or ``None``."""
        return self._subscription_id

    @property
    def event_time(self):
        """``eventTime`` as a :class:`~datetime.datetime`, or ``None``."""
        text = self._root_ele.findtext('{%s}eventTime' % IETF.notif)
        return datetime.fromisoformat(text) if text else None


class YangPushNotification(_SubscriptionNotification):

    """A YANG Push update (:rfc:`8641`): a ``push-update`` or a
    ``push-change-update``."""

    @property
    def datastore_ele(self):
        """The ``datastore-contents`` element of a ``push-update``. As in the
        CiscoDevNet fork of ncclient, for a ``push-change-update`` this is
        :attr:`changes_ele`. Pre-RFC servers send ``datastore-contents-xml``,
        which this also returns. ``None`` if there is neither."""
        found = self._find('datastore-contents', 'datastore-contents-xml')
        return found if found is not None else self.changes_ele

    @property
    def changes_ele(self):
        """The ``datastore-changes`` element of a ``push-change-update``, which
        holds a YANG Patch (:rfc:`8072`), or ``None``. Pre-RFC servers send
        ``datastore-changes-xml``, which this also returns."""
        return self._find('datastore-changes', 'datastore-changes-xml')

    @property
    def type(self):
        """:attr:`kind` as a :class:`YangPushNotificationType` value."""
        return {'push-update': YangPushNotificationType.PUSH_UPDATE,
                'push-change-update': YangPushNotificationType.PUSH_CHANGE_UPDATE,
                }.get(self._kind, YangPushNotificationType.UNKNOWN)


class SubscriptionStateNotification(_SubscriptionNotification):

    """A subscription state change notification (:rfc:`8639` section 2.7),
    e.g. ``subscription-terminated``."""

    @property
    def reason(self):
        """The ``reason`` given, e.g. ``no-such-subscription``, or ``None``."""
        return self._body.findtext('{%s}reason' % self._ns)


def make_notification(raw):
    """Parse *raw* into a :class:`YangPushNotification`, a
    :class:`SubscriptionStateNotification` or, for anything else, a
    :class:`Notification`."""
    root = to_ele(raw)
    for body in root:
        if not isinstance(body.tag, str):
            continue
        qname = etree.QName(body)
        if qname.namespace == _YP and qname.localname in _PUSH_KINDS:
            return YangPushNotification(raw, root, body)
        if qname.namespace in (_SN, _EVN) and qname.localname in _STATE_KINDS:
            return SubscriptionStateNotification(raw, root, body)
    return Notification(raw, root)
