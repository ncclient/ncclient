import unittest
try:
    from unittest.mock import MagicMock, patch  # Python 3.4 and later
except ImportError:
    from mock import MagicMock, patch
from ncclient import manager
import ncclient.transport
from ncclient.operations.third_party.iosxe.rpc import *
from ncclient.operations import TimeoutExpiredError
from ncclient.xml_ import to_xml


class TestRPC(unittest.TestCase):
    def setUp(self):
        self.device_handler = manager.make_device_handler({'name': 'iosxe'})
    
    @patch('ncclient.operations.third_party.iosxe.rpc.RPC._request')
    def test_saveConfig(self, mock_request):
        mock_request.return_value = 'iosxe'
        expected = 'iosxe'
        session = ncclient.transport.SSHSession(self.device_handler)
        obj = SaveConfig(session, self.device_handler)
        actual = obj.request()
        self.assertEqual(expected, actual)


EVN = "urn:ietf:params:xml:ns:yang:ietf-event-notifications"
YP = "urn:ietf:params:xml:ns:yang:ietf-yang-push"

def reply(body):
    return ('<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="101">%s'
            '</rpc-reply>' % body)

RESULT = ('<subscription-result xmlns="%s" xmlns:notif-bis="%s">notif-bis:%%s'
          '</subscription-result>' % (EVN, EVN))
ESTABLISHED = reply(RESULT % "ok" + '<subscription-id xmlns="%s">2147484452</subscription-id>' % EVN)
REFUSED = reply(RESULT % "error-insufficient-resources")
DELETED = reply(RESULT % "ok")


class TestSubscriptions(unittest.TestCase):
    """The pre-RFC subscription operations, as in the CiscoDevNet fork."""

    def setUp(self):
        self.device_handler = manager.make_device_handler({'name': 'iosxe'})
        self.session = ncclient.transport.SSHSession(self.device_handler)
        patcher = patch('ncclient.operations.rpc.RPC._request')
        self.request = patcher.start()
        self.addCleanup(patcher.stop)

    def sent(self, cls, *args, **kwargs):
        op = cls(self.session, self.device_handler)
        op.request(*args, **kwargs)
        (node,), _ = self.request.call_args
        return op, node

    def test_periodic(self):
        _, node = self.sent(EstablishSubscription, None, None, xpath="/if:interfaces", period=500)
        self.assertEqual(node.tag, "{%s}establish-subscription" % EVN)
        self.assertEqual([(c.tag, c.text) for c in node], [
            ("{%s}stream" % EVN, "yp:yang-push"),
            ("{%s}xpath-filter" % YP, "/if:interfaces"),
            ("{%s}period" % YP, "500")])
        # The identity's prefix is declared
        self.assertIn('xmlns:yp="%s"' % YP, to_xml(node))

    def test_on_change(self):
        _, node = self.sent(EstablishSubscription, None, None, xpath="/x", dampening_period=0)
        self.assertEqual((node[2].tag, node[2].text), ("{%s}dampening-period" % YP, "0"))

    def test_custom_stream(self):
        _, node = self.sent(EstablishSubscription, None, None, xpath="/x",
                            streamns="urn:s", streamident="native")
        self.assertEqual(node[0].text, "ns1:native")
        self.assertEqual(node[0].nsmap["ns1"], "urn:s")
        self.assertEqual(len(node), 2)

    def test_invalid(self):
        for kwargs in ({"period": 1},
                       {"xpath": "/x"},
                       {"xpath": "/x", "period": 1, "dampening_period": 1},
                       {"xpath": "/x", "period": 1, "streamns": "urn:s", "streamident": "s"},
                       {"xpath": "/x", "streamident": "s"}):
            with self.subTest(kwargs=kwargs):
                self.assertRaises(ValueError, EstablishSubscription(
                    self.session, self.device_handler).request, None, None, **kwargs)
        self.request.assert_not_called()

    def test_established(self):
        callback, errback = MagicMock(), MagicMock()
        op, _ = self.sent(EstablishSubscription, callback, errback, xpath="/x", period=100)
        op.deliver_reply(ESTABLISHED)
        self.assertEqual(op.reply.subscription_result, "notif-bis:ok")
        self.assertEqual(op.reply.subscription_id, 2147484452)
        self.assertEqual(op.reply.id, 2147484452)
        subscription = self.session._subscriptions._by_id[2147484452]
        self.assertIs(subscription.callback, callback)
        self.assertIs(subscription.errback, errback)

    def test_reply(self):
        self.assertEqual(SubscriptionResultReply(ESTABLISHED).subscription_id, 2147484452)

    def test_refused(self):
        op, _ = self.sent(EstablishSubscription, MagicMock(), None, xpath="/x", period=100)
        op.deliver_reply(REFUSED)
        self.assertEqual(op.reply.subscription_result, "notif-bis:error-insufficient-resources")
        self.assertIsNone(op.reply.subscription_id)
        self.assertEqual(self.session._subscriptions._by_id, {})

    def test_delete(self):
        self.session._subscriptions.add(7, MagicMock(), None)
        subscription = self.session._subscriptions._by_id[7]
        op, node = self.sent(DeleteSubscription, 7)
        self.assertEqual(node.tag, "{%s}delete-subscription" % EVN)
        self.assertEqual([(c.tag, c.text) for c in node], [("{%s}subscription-id" % EVN, "7")])
        self.assertTrue(subscription.closing)
        op.deliver_reply(DELETED)
        self.assertEqual(op.reply.subscription_result, "notif-bis:ok")
        # IOS XE sends no subscription-terminated: forgotten at once
        self.assertEqual(self.session._subscriptions._by_id, {})

    def test_delete_ok(self):
        # <ok/> also counts as success
        self.session._subscriptions.add(7, MagicMock(), None)
        op, _ = self.sent(DeleteSubscription, 7)
        op.deliver_reply(reply("<ok/>"))
        self.assertEqual(self.session._subscriptions._by_id, {})

    def test_delete_failed(self):
        self.session._subscriptions.add(7, MagicMock(), None)
        op, _ = self.sent(DeleteSubscription, subscription_id=7)
        op.deliver_reply(reply(RESULT % "error-no-such-subscription"))
        self.assertFalse(self.session._subscriptions._by_id[7].closing)

    def test_delete_timeout(self):
        self.session._subscriptions.add(7, MagicMock(), None)
        self.request.side_effect = TimeoutExpiredError("timeout")
        self.assertRaises(TimeoutExpiredError, DeleteSubscription(
            self.session, self.device_handler).request, 7)
        self.assertFalse(self.session._subscriptions._by_id[7].closing)
