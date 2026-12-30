"""Subscribed notifications (RFC 8639) and YANG Push (RFC 8641) operations."""
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import ncclient.transport
from ncclient import manager
from ncclient.operations import (
    DeleteSubscription, EstablishSubscription, EstablishSubscriptionReply,
    KillSubscription, ModifySubscription, RPCError, TimeoutExpiredError)
from ncclient.xml_ import to_xml

SN = "urn:ietf:params:xml:ns:yang:ietf-subscribed-notifications"
YP = "urn:ietf:params:xml:ns:yang:ietf-yang-push"
DS = "urn:ietf:params:xml:ns:yang:ietf-datastores"

ID_REPLY = ('<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="101">'
            '<id xmlns="%s">7</id></rpc-reply>' % SN)
OK_REPLY = ('<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="101">'
            '<ok/></rpc-reply>')
ERROR_REPLY = (
    '<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="101"><rpc-error>'
    '<error-type>application</error-type><error-tag>invalid-value</error-tag>'
    '<error-severity>error</error-severity>'
    '<error-app-tag>ietf-subscribed-notifications:no-such-subscription</error-app-tag>'
    '</rpc-error></rpc-reply>')


def children(node):
    """(namespace-qualified tag, text) of each child of *node*."""
    return [(c.tag, c.text) for c in node]


class _OperationTest(unittest.TestCase):

    def setUp(self):
        self.device_handler = manager.make_device_handler({'name': 'default'})
        self.session = ncclient.transport.SSHSession(self.device_handler)
        patcher = patch('ncclient.operations.rpc.RPC._request')
        self.request = patcher.start()
        self.addCleanup(patcher.stop)

    def sent(self, cls, *args, **kwargs):
        op = cls(self.session, self.device_handler)
        op.request(*args, **kwargs)
        (node,), _ = self.request.call_args
        return op, node


class TestEstablishSubscription(_OperationTest):

    def test_periodic_xpath(self):
        _, node = self.sent(EstablishSubscription, datastore="operational",
                            filter=("xpath", ({"if": "urn:if"}, "/if:interfaces")), period=500)
        self.assertEqual(node.tag, "{%s}establish-subscription" % SN)
        datastore, xpath, periodic = node
        self.assertEqual(datastore.tag, "{%s}datastore" % YP)
        self.assertEqual(datastore.text, "ds:operational")
        self.assertEqual(datastore.nsmap["ds"], DS)
        self.assertEqual(xpath.tag, "{%s}datastore-xpath-filter" % YP)
        self.assertEqual(xpath.text, "/if:interfaces")
        self.assertEqual(xpath.nsmap["if"], "urn:if")
        self.assertEqual(children(periodic), [("{%s}period" % YP, "500")])

    def test_on_change_subtree(self):
        _, node = self.sent(EstablishSubscription, datastore="running",
                            filter=("subtree", '<settings xmlns="urn:t"/>'),
                            dampening_period=0, sync_on_start=False,
                            stop_time=datetime(2027, 1, 1, tzinfo=timezone.utc))
        datastore, subtree, stop_time, on_change = node
        self.assertEqual(datastore.text, "ds:running")
        self.assertEqual(subtree.tag, "{%s}datastore-subtree-filter" % YP)
        self.assertEqual(subtree[0].tag, "{urn:t}settings")
        # stop-time is in sn's namespace, before yang-push's augmentation
        self.assertEqual(children(stop_time), [])
        self.assertEqual((stop_time.tag, stop_time.text),
                         ("{%s}stop-time" % SN, "2027-01-01T00:00:00+00:00"))
        self.assertEqual(children(on_change), [("{%s}dampening-period" % YP, "0"),
                                               ("{%s}sync-on-start" % YP, "false")])

    def test_on_change_sync_only(self):
        _, node = self.sent(EstablishSubscription, datastore="running", sync_on_start=True)
        self.assertEqual(children(node[1]), [("{%s}sync-on-start" % YP, "true")])

    def test_datastore_enum(self):
        from ncclient.operations.retrieve import Datastore
        _, node = self.sent(EstablishSubscription, datastore=Datastore.INTENDED, period=1)
        self.assertEqual(node[0].text, "ds:intended")

    def test_stream(self):
        _, node = self.sent(EstablishSubscription, stream="NETCONF",
                            filter=("xpath", "/a:b"), replay_start_time="2026-12-30T00:00:00Z")
        self.assertEqual(children(node), [
            ("{%s}stream" % SN, "NETCONF"),
            ("{%s}stream-xpath-filter" % SN, "/a:b"),
            ("{%s}replay-start-time" % SN, "2026-12-30T00:00:00Z")])
        self.assertEqual(to_xml(node).count("yang-push"), 0)

    def test_stream_subtree(self):
        _, node = self.sent(EstablishSubscription, stream="NETCONF",
                            filter=("subtree", '<x xmlns="urn:x"/>'))
        self.assertEqual(node[1].tag, "{%s}stream-subtree-filter" % SN)

    def test_invalid(self):
        for kwargs in (
                {},
                {"datastore": "running", "stream": "NETCONF", "period": 1},
                {"datastore": "running"},
                {"datastore": "running", "period": 1, "dampening_period": 1},
                {"datastore": "running", "period": 1, "sync_on_start": True},
                {"datastore": "running", "period": 1, "replay_start_time": "x"},
                {"datastore": "nosuch", "period": 1},
                {"datastore": "running", "period": 1, "filter": "/a:b"},
                {"stream": "NETCONF", "period": 1},
                {"stream": "NETCONF", "sync_on_start": True}):
            with self.subTest(kwargs=kwargs):
                self.assertRaises(ValueError, EstablishSubscription(
                    self.session, self.device_handler).request, **kwargs)
        self.request.assert_not_called()

    def test_reply(self):
        reply = EstablishSubscriptionReply(ID_REPLY)
        self.assertEqual(reply.id, 7)
        self.assertEqual(reply.subscription_id, 7)
        self.assertIsNone(EstablishSubscriptionReply(OK_REPLY).id)

    def test_reply_registers_callbacks(self):
        callback, errback = MagicMock(), MagicMock()
        op, _ = self.sent(EstablishSubscription, callback, errback,
                          datastore="running", period=100)
        op.deliver_reply(ID_REPLY)
        subscription = self.session._subscriptions._by_id[7]
        self.assertIs(subscription.callback, callback)
        self.assertIs(subscription.errback, errback)
        self.assertEqual(op.reply.id, 7)

    def test_reply_without_callbacks_does_not_register(self):
        op, _ = self.sent(EstablishSubscription, stream="NETCONF")
        op.deliver_reply(ID_REPLY)
        self.assertEqual(self.session._subscriptions._by_id, {})

    def test_error_reply_does_not_register(self):
        op, _ = self.sent(EstablishSubscription, MagicMock(), stream="NETCONF")
        op.deliver_reply(ERROR_REPLY)
        self.assertEqual(self.session._subscriptions._by_id, {})
        self.assertIsInstance(op.reply.error, RPCError)


class TestModifySubscription(_OperationTest):

    def test_datastore(self):
        _, node = self.sent(ModifySubscription, 7, datastore="running",
                            filter=("xpath", "/a:b"), period=20, stop_time="2027-01-01T00:00:00Z")
        self.assertEqual(node.tag, "{%s}modify-subscription" % SN)
        self.assertEqual([c.tag for c in node], [
            "{%s}id" % SN, "{%s}datastore" % YP, "{%s}datastore-xpath-filter" % YP,
            "{%s}stop-time" % SN, "{%s}periodic" % YP])
        self.assertEqual(node[0].text, "7")
        self.assertEqual(children(node[4]), [("{%s}period" % YP, "20")])

    def test_dampening_period(self):
        _, node = self.sent(ModifySubscription, "7", datastore="running", dampening_period=5)
        self.assertEqual(children(node[2]), [("{%s}dampening-period" % YP, "5")])

    def test_stream(self):
        _, node = self.sent(ModifySubscription, 7, filter=("xpath", "/a:b"))
        self.assertEqual(children(node), [("{%s}id" % SN, "7"),
                                          ("{%s}stream-xpath-filter" % SN, "/a:b")])

    def test_invalid(self):
        for kwargs in ({},
                       {"period": 20},
                       {"filter": ("xpath", "/a:b"), "dampening_period": 1},
                       {"datastore": "running", "period": 1, "dampening_period": 1}):
            with self.subTest(kwargs=kwargs):
                self.assertRaises(ValueError, ModifySubscription(
                    self.session, self.device_handler).request, 7, **kwargs)
        self.request.assert_not_called()


class TestDeleteSubscription(_OperationTest):

    def setUp(self):
        super().setUp()
        self.session._subscriptions.add(7, MagicMock(), MagicMock())
        self.subscription = self.session._subscriptions._by_id[7]

    def test_delete(self):
        op, node = self.sent(DeleteSubscription, "7")
        self.assertEqual(node.tag, "{%s}delete-subscription" % SN)
        self.assertEqual(children(node), [("{%s}id" % SN, "7")])
        # Closing from before the request is sent
        self.assertTrue(self.subscription.closing)
        op.deliver_reply(OK_REPLY)
        # Kept, closing, until the server's subscription-terminated
        self.assertIs(self.session._subscriptions._by_id[7], self.subscription)
        self.assertTrue(self.subscription.closing)

    def test_kill(self):
        _, node = self.sent(KillSubscription, 7)
        self.assertEqual(node.tag, "{%s}kill-subscription" % SN)
        self.assertTrue(self.subscription.closing)

    def test_error_reply_reopens(self):
        op, _ = self.sent(DeleteSubscription, 7)
        op.deliver_reply(ERROR_REPLY)
        self.assertFalse(self.subscription.closing)

    def test_request_failure_reopens(self):
        self.request.side_effect = TimeoutExpiredError("timeout")
        op = DeleteSubscription(self.session, self.device_handler)
        self.assertRaises(TimeoutExpiredError, op.request, 7)
        self.assertFalse(self.subscription.closing)
