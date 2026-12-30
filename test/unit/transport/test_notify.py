"""Notification parsing, including YANG Push (RFC 8641) and subscription
state notifications (RFC 8639), in the RFC and the pre-RFC (IOS XE) forms.

The RFC samples are as sent by netopeer2 2.8.
"""
import unittest
from unittest.mock import MagicMock
from datetime import datetime, timedelta, timezone
from queue import Queue

from ncclient.transport.notify import (
    Notification, SubscriptionStateNotification, YangPushNotification,
    YangPushNotificationType, make_notification)
from ncclient.transport.session import NotificationHandler, _Subscriptions
from ncclient.xml_ import parse_root

NOTIF = '<notification xmlns="urn:ietf:params:xml:ns:netconf:notification:1.0">%s</notification>'

PUSH_UPDATE = NOTIF % (
    '<eventTime>2026-12-30T15:14:53.691994758+00:00</eventTime>'
    '<push-update xmlns="urn:ietf:params:xml:ns:yang:ietf-yang-push"><id>1</id>'
    '<datastore-contents><settings xmlns="urn:ncclient:test"><greeting>hi</greeting></settings>'
    '</datastore-contents></push-update>')

PUSH_CHANGE_UPDATE = NOTIF % (
    '<eventTime>2026-12-30T15:15:30.618902053+00:00</eventTime>'
    '<push-change-update xmlns="urn:ietf:params:xml:ns:yang:ietf-yang-push"><id>2</id>'
    '<datastore-changes><yang-patch><patch-id>patch-1</patch-id><edit><edit-id>edit-1</edit-id>'
    '<operation>replace</operation><target>/ncclient-test:settings/greeting</target>'
    '<value><greeting xmlns="urn:ncclient:test">hi</greeting></value></edit></yang-patch>'
    '</datastore-changes></push-change-update>')

TERMINATED = NOTIF % (
    '<eventTime>2026-12-30T15:14:54.817322050+00:00</eventTime>'
    '<subscription-terminated xmlns="urn:ietf:params:xml:ns:yang:ietf-subscribed-notifications">'
    '<id>1</id><reason>no-such-subscription</reason></subscription-terminated>')

# Pre-RFC (draft-ietf-netconf-yang-push), as IOS XE sends them
DRAFT_PUSH_UPDATE = NOTIF % (
    '<eventTime>2017-04-27T10:59:12.10Z</eventTime>'
    '<push-update xmlns="urn:ietf:params:xml:ns:yang:ietf-yang-push">'
    '<subscription-id>2147484452</subscription-id><datastore-contents-xml>'
    '<interfaces-state xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces"/>'
    '</datastore-contents-xml></push-update>')

DRAFT_TERMINATED = NOTIF % (
    '<eventTime>2017-04-27T10:59:12.10Z</eventTime>'
    '<subscription-terminated xmlns="urn:ietf:params:xml:ns:yang:ietf-event-notifications">'
    '<subscription-id>2147484452</subscription-id><reason>other</reason>'
    '</subscription-terminated>')

CONFIG_CHANGE = NOTIF % (
    '<eventTime>2026-12-30T15:15:30Z</eventTime>'
    '<netconf-config-change xmlns="urn:ietf:params:xml:ns:yang:ietf-netconf-notifications">'
    '<datastore>running</datastore></netconf-config-change>')


class TestMakeNotification(unittest.TestCase):

    def test_push_update(self):
        n = make_notification(PUSH_UPDATE)
        self.assertIsInstance(n, YangPushNotification)
        self.assertEqual(n.kind, "push-update")
        self.assertEqual(n.type, YangPushNotificationType.PUSH_UPDATE)
        self.assertEqual(n.subscription_id, 1)
        # nanoseconds are truncated to microseconds
        self.assertEqual(n.event_time,
                         datetime(2026, 12, 30, 15, 14, 53, 691994, tzinfo=timezone.utc))
        self.assertEqual(n.datastore_ele[0].tag, "{urn:ncclient:test}settings")
        self.assertIsNone(n.changes_ele)
        self.assertEqual(n.notification_xml, PUSH_UPDATE)

    def test_push_change_update(self):
        n = make_notification(PUSH_CHANGE_UPDATE)
        self.assertIsInstance(n, YangPushNotification)
        self.assertEqual(n.kind, "push-change-update")
        self.assertEqual(n.type, YangPushNotificationType.PUSH_CHANGE_UPDATE)
        self.assertEqual(n.subscription_id, 2)
        # as in the CiscoDevNet fork
        self.assertIs(n.datastore_ele, n.changes_ele)
        # yang-patch comes from a grouping, so it is in yang-push's namespace
        patch = n.changes_ele[0]
        self.assertEqual(patch.tag, "{urn:ietf:params:xml:ns:yang:ietf-yang-push}yang-patch")

    def test_subscription_terminated(self):
        n = make_notification(TERMINATED)
        self.assertIsInstance(n, SubscriptionStateNotification)
        self.assertEqual(n.kind, "subscription-terminated")
        self.assertEqual(n.subscription_id, 1)
        self.assertEqual(n.reason, "no-such-subscription")

    def test_draft_push_update(self):
        n = make_notification(DRAFT_PUSH_UPDATE)
        self.assertIsInstance(n, YangPushNotification)
        self.assertEqual(n.subscription_id, 2147484452)
        self.assertEqual(n.event_time,
                         datetime(2017, 4, 27, 10, 59, 12, 100000, tzinfo=timezone.utc))
        self.assertEqual(n.datastore_ele[0].tag,
                         "{urn:ietf:params:xml:ns:yang:ietf-interfaces}interfaces-state")

    def test_draft_subscription_terminated(self):
        n = make_notification(DRAFT_TERMINATED)
        self.assertIsInstance(n, SubscriptionStateNotification)
        self.assertEqual(n.subscription_id, 2147484452)
        self.assertEqual(n.reason, "other")

    def test_other_notification(self):
        n = make_notification(CONFIG_CHANGE)
        self.assertIs(type(n), Notification)
        self.assertEqual(n.notification_xml, CONFIG_CHANGE)
        self.assertEqual(n.notification_ele.tag,
                         "{urn:ietf:params:xml:ns:netconf:notification:1.0}notification")

    def test_comment_before_body(self):
        n = make_notification(NOTIF % (
            '<eventTime>2026-12-30T15:14:53Z</eventTime><!-- c -->'
            '<push-update xmlns="urn:ietf:params:xml:ns:yang:ietf-yang-push"><id>3</id>'
            '</push-update>'))
        self.assertIsInstance(n, YangPushNotification)
        self.assertEqual(n.subscription_id, 3)
        self.assertIsNone(n.datastore_ele)

    def test_missing_id_and_event_time(self):
        n = make_notification(NOTIF % (
            '<push-update xmlns="urn:ietf:params:xml:ns:yang:ietf-yang-push"/>'))
        self.assertIsNone(n.subscription_id)
        self.assertIsNone(n.event_time)

    def test_event_time_offset(self):
        n = make_notification(PUSH_UPDATE.replace("+00:00", "+01:00"))
        self.assertEqual(n.event_time.utcoffset(), timedelta(hours=1))

    def test_unknown_push_kind_type(self):
        n = make_notification(PUSH_UPDATE)
        n._kind = "push-something-else"
        self.assertEqual(n.type, YangPushNotificationType.UNKNOWN)

    def test_notification_still_parses_raw(self):
        # Notification(raw) keeps working for code that builds one itself
        self.assertEqual(Notification(CONFIG_CHANGE).notification_ele[1][0].text, "running")


class TestNotificationHandler(unittest.TestCase):

    def test_queues_specific_types(self):
        q = Queue()
        handler = NotificationHandler(q)
        for raw in (PUSH_UPDATE, TERMINATED, CONFIG_CHANGE):
            handler.callback(parse_root(raw), raw)
        self.assertEqual([type(q.get_nowait()) for _ in range(3)],
                         [YangPushNotification, SubscriptionStateNotification, Notification])


SUSPENDED = TERMINATED.replace("subscription-terminated", "subscription-suspended")
COMPLETED = NOTIF % (
    '<eventTime>2026-12-30T15:14:54Z</eventTime>'
    '<subscription-completed xmlns="urn:ietf:params:xml:ns:yang:ietf-subscribed-notifications">'
    '<id>1</id></subscription-completed>')


class TestSubscriptions(unittest.TestCase):
    """Delivery of a session's notifications to its subscriptions' callbacks."""

    def setUp(self):
        self.q = Queue()
        self.subscriptions = _Subscriptions()
        self.handler = NotificationHandler(self.q, self.subscriptions)
        self.callback, self.errback = MagicMock(), MagicMock()

    def receive(self, raw):
        self.handler.callback(parse_root(raw), raw)

    def test_callback(self):
        self.subscriptions.add(1, self.callback, self.errback)
        self.receive(PUSH_UPDATE)
        (n,), _ = self.callback.call_args
        self.assertIsInstance(n, YangPushNotification)
        self.errback.assert_not_called()
        self.assertTrue(self.q.empty())
        self.assertIn(1, self.subscriptions._by_id)

    def test_other_subscriptions_and_notifications_are_queued(self):
        self.subscriptions.add(1, self.callback, self.errback)
        for raw in (PUSH_CHANGE_UPDATE, CONFIG_CHANGE): # id 2; no id
            self.receive(raw)
        self.assertEqual(self.q.qsize(), 2)
        self.callback.assert_not_called()

    def test_terminated_goes_to_errback_and_ends_subscription(self):
        self.subscriptions.add(1, self.callback, self.errback)
        self.receive(TERMINATED)
        (n,), _ = self.errback.call_args
        self.assertEqual(n.reason, "no-such-subscription")
        self.callback.assert_not_called()
        self.assertNotIn(1, self.subscriptions._by_id)
        # The id is no longer ours: what follows is queued
        self.receive(PUSH_UPDATE)
        self.assertEqual(self.q.qsize(), 1)

    def test_suspended_goes_to_errback(self):
        self.subscriptions.add(1, self.callback, self.errback)
        self.receive(SUSPENDED)
        self.errback.assert_called_once()
        self.assertIn(1, self.subscriptions._by_id)

    def test_completed_goes_to_callback_and_ends_subscription(self):
        self.subscriptions.add(1, self.callback, self.errback)
        self.receive(COMPLETED)
        (n,), _ = self.callback.call_args
        self.assertEqual(n.kind, "subscription-completed")
        self.assertNotIn(1, self.subscriptions._by_id)

    def test_missing_handler_queues(self):
        self.subscriptions.add(1, self.callback, None)
        self.receive(TERMINATED)
        self.assertEqual(self.q.qsize(), 1)
        self.subscriptions.add(1, None, self.errback)
        self.receive(PUSH_UPDATE)
        self.assertEqual(self.q.qsize(), 2)

    def test_closing_drops_everything(self):
        self.subscriptions.add(1, self.callback, self.errback)
        self.subscriptions.set_closing(1, True)
        self.receive(PUSH_UPDATE)
        self.receive(TERMINATED)
        self.callback.assert_not_called()
        self.errback.assert_not_called()
        self.assertTrue(self.q.empty())
        self.assertNotIn(1, self.subscriptions._by_id)

    def test_closing_reset(self):
        self.subscriptions.add(1, self.callback, self.errback)
        self.subscriptions.set_closing(1, True)
        self.subscriptions.set_closing(1, False)
        self.subscriptions.set_closing(2, True) # unknown: ignored
        self.receive(PUSH_UPDATE)
        self.callback.assert_called_once()

    def test_callback_exception_is_logged(self):
        self.subscriptions.add(1, MagicMock(side_effect=ValueError("boom")), self.errback)
        with self.assertLogs("ncclient.transport.session", "ERROR") as logs:
            self.receive(PUSH_UPDATE)
        self.assertIn("callback of subscription 1", logs.output[0])
        self.assertTrue(self.q.empty())

    def test_fail_all(self):
        err = Exception("gone")
        closing_errback, failing_errback = MagicMock(), MagicMock(side_effect=ValueError)
        self.subscriptions.add(1, self.callback, self.errback)
        self.subscriptions.add(2, self.callback, closing_errback)
        self.subscriptions.set_closing(2, True)
        self.subscriptions.add(3, self.callback, None)
        self.subscriptions.add(4, self.callback, failing_errback)
        with self.assertLogs("ncclient.transport.session", "ERROR") as logs:
            self.subscriptions.fail_all(err)
        self.errback.assert_called_once_with(err)
        closing_errback.assert_not_called()
        failing_errback.assert_called_once_with(err)
        self.assertIn("errback of subscription 4", logs.output[0])
        self.assertEqual(self.subscriptions._by_id, {})
