"""Integration tests against a real NETCONF server: netopeer2/sysrepo.

They only run when NCCLIENT_NETOPEER2 is set to the server's host:port; see
the Dockerfile in this directory for how to start one:

    docker build -t ncclient-netopeer2 test/integration/netopeer2
    docker run -d --name ncclient-netopeer2 -p 127.0.0.1:8830:830 ncclient-netopeer2
    NCCLIENT_NETOPEER2=127.0.0.1:8830 pytest test/integration
"""
import importlib.util
import os
import queue
import time
import unittest

from lxml import etree

from ncclient import manager
from ncclient.operations import RPCError
from ncclient.transport import SessionCloseError
from ncclient.transport.notify import SubscriptionStateNotification, YangPushNotification

SERVER = os.environ.get("NCCLIENT_NETOPEER2")
TEST_NS = "urn:ncclient:test"
BASE_NS = "urn:ietf:params:xml:ns:netconf:base:1.0"
NACM_NS = "urn:ietf:params:xml:ns:yang:ietf-netconf-acm"


def connect(**kwargs):
    host, _, port = SERVER.rpartition(":")
    params = dict(host=host, port=int(port), username="netconf", password="netconf",
                  hostkey_verify=False, allow_agent=False, look_for_keys=False, timeout=30)
    params.update(kwargs)
    return manager.connect(**params)


def settings(*children):
    return ('<config xmlns="%s"><settings xmlns="%s">%s</settings></config>'
            % (BASE_NS, TEST_NS, "".join(children)))


@unittest.skipUnless(SERVER, "set NCCLIENT_NETOPEER2=host:port to run against netopeer2")
class TestNetopeer2(unittest.TestCase):

    def setUp(self):
        self.m = connect()
        self.addCleanup(self.m.close_session)

    def _settings(self, source="running", **kwargs):
        reply = self.m.get_config(
            source=source,
            filter=("subtree", '<settings xmlns="%s"/>' % TEST_NS), **kwargs)
        return etree.fromstring(reply.data_xml.encode())

    def _reset(self):
        """Remove the test configuration from running, whatever state it's in."""
        self.m.discard_changes()
        self.m.edit_config(target="candidate", default_operation="none",
                           config='<nc:config xmlns:nc="%s"><settings xmlns="%s" '
                                  'nc:operation="remove"/></nc:config>' % (BASE_NS, TEST_NS))
        self.m.commit()

    def test_hello_advertises_nmda(self):
        self.assertTrue(self.m.connected)
        self.assertIsNotNone(self.m.session_id)
        self.assertIn(":candidate", self.m.server_capabilities)
        caps = list(self.m.server_capabilities)
        self.assertTrue(any(c.startswith("urn:ietf:params:netconf:capability:yang-library:1.1")
                            for c in caps), caps)

    def test_get_config_with_defaults(self):
        self._reset()
        greeting = "{%s}settings/{%s}greeting" % (TEST_NS, TEST_NS)
        # Nothing configured: report-all adds the YANG default, the basic mode doesn't.
        self.assertIsNone(self._settings().find(greeting))
        report_all = self._settings(with_defaults="report-all")
        self.assertEqual(report_all.findtext(greeting), "hello")

    def test_edit_candidate_commit_and_read_back(self):
        self.addCleanup(self._reset)
        with self.m.locked("candidate"):
            self.m.edit_config(target="candidate",
                               config=settings("<greeting>hi</greeting>", "<tags>a</tags>",
                                               "<tags>b</tags>"))
            self.m.validate(source="candidate")
            self.m.commit()
        data = self._settings()
        ns = {"t": TEST_NS}
        self.assertEqual(data.xpath("//t:greeting/text()", namespaces=ns), ["hi"])
        self.assertEqual(data.xpath("//t:tags/text()", namespaces=ns), ["a", "b"])

    def test_discard_changes(self):
        self._reset()
        self.m.edit_config(target="candidate", config=settings("<greeting>draft</greeting>"))
        self.m.discard_changes()
        self.assertEqual(self._settings(source="candidate").xpath(
            "//t:greeting", namespaces={"t": TEST_NS}), [])

    def test_xpath_filter(self):
        self.addCleanup(self._reset)
        self.m.edit_config(target="candidate", config=settings("<greeting>xpath</greeting>"))
        self.m.commit()
        reply = self.m.get_config(source="running",
                                  filter=("xpath", ({"t": TEST_NS}, "/t:settings/t:greeting")))
        data = etree.fromstring(reply.data_xml.encode())
        self.assertEqual(data.xpath("//t:greeting/text()", namespaces={"t": TEST_NS}),
                         ["xpath"])

    def test_lock_conflict_between_sessions(self):
        with self.m.locked("running"):
            with connect() as other:
                with self.assertRaises(RPCError) as ctx:
                    other.lock("running")
                self.assertEqual(ctx.exception.tag, "lock-denied")

    def test_rpc_error_is_raised(self):
        with self.assertRaises(RPCError) as ctx:
            self.m.edit_config(target="candidate",
                               config=settings("<no-such-leaf>x</no-such-leaf>"))
        self.assertEqual(ctx.exception.type, "application")

    def test_create_subscription_with_filter(self):
        # RFC 5277 puts <filter> in the notification namespace (#558).
        reply = self.m.create_subscription(
            filter=("subtree", '<netconf-config-change '
                               'xmlns="urn:ietf:params:xml:ns:yang:ietf-netconf-notifications"/>'))
        self.assertTrue(reply.ok)


@unittest.skipUnless(SERVER, "set NCCLIENT_NETOPEER2=host:port to run against netopeer2")
class TestNetopeer2GetData(unittest.TestCase):
    """<get-data> (RFC 8526) against an NMDA server.

    The operational datastore only holds configuration sysrepo has a
    subscriber for, so those tests read NACM (see nacm.xml) rather than the
    ncclient-test module.
    """

    NS = {"t": TEST_NS, "acm": NACM_NS, "or": "urn:ietf:params:xml:ns:yang:ietf-origin"}
    SETTINGS = ("subtree", '<settings xmlns="%s"/>' % TEST_NS)
    NACM = ("subtree", '<nacm xmlns="%s"/>' % NACM_NS)

    @classmethod
    def setUpClass(cls):
        with connect() as m:
            m.edit_config(target="candidate", config=settings("<greeting>nmda</greeting>"))
            m.commit()

    @classmethod
    def tearDownClass(cls):
        with connect() as m:
            m.edit_config(target="candidate", default_operation="none",
                          config='<nc:config xmlns:nc="%s"><settings xmlns="%s" '
                                 'nc:operation="remove"/></nc:config>' % (BASE_NS, TEST_NS))
            m.commit()

    def setUp(self):
        self.m = connect()
        self.addCleanup(self.m.close_session)

    def xpath(self, reply, path):
        return reply.data_ele.xpath(path, namespaces=self.NS)

    def test_datastores(self):
        for datastore in ("running", "candidate"):
            with self.subTest(datastore=datastore):
                reply = self.m.get_data(datastore, filter=self.SETTINGS)
                self.assertEqual(self.xpath(reply, "t:settings/t:greeting/text()"), ["nmda"])
        reply = self.m.get_data("operational", filter=self.NACM)
        self.assertEqual(self.xpath(reply, "acm:nacm/acm:rule-list/acm:name/text()"),
                         ["ncclient"])

    def test_xpath_filter(self):
        reply = self.m.get_data("running", filter=("xpath", (self.NS, "/t:settings/t:greeting")))
        self.assertEqual(self.xpath(reply, "t:settings/t:greeting/text()"), ["nmda"])

    def test_with_defaults(self):
        # Startup was never configured: the basic mode doesn't report the default.
        reply = self.m.get_data("startup", filter=self.SETTINGS)
        self.assertEqual(self.xpath(reply, "t:settings/t:greeting/text()"), [])
        reply = self.m.get_data("startup", filter=self.SETTINGS, with_defaults="report-all")
        self.assertEqual(self.xpath(reply, "t:settings/t:greeting/text()"), ["hello"])

    def test_with_origin(self):
        reply = self.m.get_data("operational", filter=self.NACM, with_origin=True)
        self.assertEqual(self.xpath(reply, "acm:nacm/@or:origin"), ["or:intended"])
        self.assertEqual(self.xpath(reply, "acm:nacm/acm:enable-nacm/@or:origin"), ["or:default"])

    def test_origin_filters(self):
        # netopeer2 ignores the origin filters unless with-origin is set too.
        reply = self.m.get_data("operational", filter=self.NACM, origin_filters=["intended"],
                                with_origin=True)
        self.assertEqual(len(self.xpath(reply, "acm:nacm/acm:rule-list")), 1)
        self.assertEqual(self.xpath(reply, "acm:nacm/acm:enable-nacm"), [])
        reply = self.m.get_data("operational", filter=self.NACM,
                                negated_origin_filters=["intended"], with_origin=True)
        self.assertEqual(self.xpath(reply, "acm:nacm/acm:rule-list"), [])

    def test_config_filter(self):
        reply = self.m.get_data("operational", filter=self.NACM, config_filter=True)
        self.assertEqual(len(self.xpath(reply, "acm:nacm/acm:rule-list")), 1)
        self.assertEqual(self.xpath(reply, "acm:nacm/acm:denied-operations"), [])
        reply = self.m.get_data("operational", filter=self.NACM, config_filter=False)
        self.assertEqual(self.xpath(reply, "acm:nacm/acm:rule-list"), [])
        self.assertEqual(len(self.xpath(reply, "acm:nacm/acm:denied-operations")), 1)

    def test_max_depth(self):
        reply = self.m.get_data("operational", filter=self.NACM, max_depth=2)
        self.assertEqual(self.xpath(reply, "acm:nacm/acm:rule-list/acm:name/text()"),
                         ["ncclient"])
        self.assertEqual(self.xpath(reply, "acm:nacm/acm:rule-list/acm:group"), [])

    def test_rpc_error(self):
        # with-origin is only valid for the operational datastore.
        with self.assertRaises(RPCError):
            self.m.get_data("running", filter=self.SETTINGS, with_origin=True)


@unittest.skipUnless(SERVER, "set NCCLIENT_NETOPEER2=host:port to run against netopeer2")
class TestNetopeer2Subscriptions(unittest.TestCase):
    """RFC 8639 subscriptions and YANG Push (RFC 8641), #711."""

    SETTINGS = ("xpath", ({"t": TEST_NS}, "/t:settings"))
    CONFIG_CHANGE = ("xpath", ({"n": "urn:ietf:params:xml:ns:yang:ietf-netconf-notifications"},
                               "/n:netconf-config-change"))

    def setUp(self):
        self.m = connect()
        self.addCleanup(self._close)
        self.updates, self.errors = queue.Queue(), queue.Queue()

    def _close(self):
        if self.m.connected:
            self.m.close_session()

    def _subscribe(self, **kwargs):
        return self.m.establish_subscription(self.updates.put, self.errors.put,
                                             datastore="running", filter=self.SETTINGS, **kwargs)

    def _set_greeting(self, text):
        self.m.edit_config(target="candidate", config=settings("<greeting>%s</greeting>" % text))
        self.m.commit()
        self.addCleanup(self._remove_settings)

    def _remove_settings(self):
        if self.m.connected:
            TestNetopeer2._reset(self)

    def _update(self):
        return self.updates.get(timeout=10)

    def test_periodic(self):
        self._set_greeting("periodic")
        reply = self._subscribe(period=10)
        update = self._update()
        self.assertIsInstance(update, YangPushNotification)
        self.assertEqual((update.kind, update.subscription_id), ("push-update", reply.id))
        self.assertEqual(update.datastore_ele.findtext("{%s}settings/{%s}greeting"
                                                       % (TEST_NS, TEST_NS)), "periodic")
        self.m.modify_subscription(reply.id, datastore="running", period=20)
        self._update()

    def test_on_change(self):
        reply = self._subscribe(dampening_period=0, sync_on_start=True)
        self.assertEqual(self._update().kind, "push-update")  # sync-on-start
        self._set_greeting("on-change-%d" % reply.id)
        update = self._update()
        self.assertEqual(update.kind, "push-change-update")
        self.assertEqual(update.changes_ele[0].tag,
                         "{urn:ietf:params:xml:ns:yang:ietf-yang-push}yang-patch")

    def test_delete_drops_what_follows(self):
        reply = self._subscribe(period=10)
        self._update()
        self.m.delete_subscription(reply.id)
        # netopeer2 follows <ok/> with subscription-terminated: neither it nor
        # late updates reach the callbacks or the queue.
        time.sleep(1)
        while not self.updates.empty():
            self.assertEqual(self.updates.get().subscription_id, reply.id)
        self.assertTrue(self.errors.empty())
        self.assertIsNone(self.m.take_notification(block=False))
        with self.assertRaises(RPCError) as cm:
            self.m.delete_subscription(reply.id)
        self.assertEqual(cm.exception.app_tag, "ietf-subscribed-notifications:no-such-subscription")

    def test_killed_by_another_session(self):
        reply = self._subscribe(period=1000)
        with connect() as other:
            other.kill_subscription(reply.id)
        ended = self.errors.get(timeout=10)
        self.assertIsInstance(ended, SubscriptionStateNotification)
        self.assertEqual((ended.kind, ended.subscription_id),
                         ("subscription-terminated", reply.id))

    def test_session_killed(self):
        self._subscribe(period=1000)
        with connect() as other:
            other.kill_session(self.m.session_id)
        self.assertIsInstance(self.errors.get(timeout=10), SessionCloseError)

    def test_stream_without_callback_is_queued(self):
        self.m.establish_subscription(stream="NETCONF", filter=self.CONFIG_CHANGE)
        self._set_greeting("stream")
        n = self.m.take_notification(timeout=10)
        self.assertEqual(n.notification_ele[1].tag,
                         "{urn:ietf:params:xml:ns:yang:ietf-netconf-notifications}"
                         "netconf-config-change")

    def test_async_establish(self):
        self.m.async_mode = True
        op = self._subscribe(period=10)
        self.assertTrue(op.event.wait(10))
        self.m.async_mode = False
        self.assertEqual(self._update().subscription_id, op.reply.id)


@unittest.skipUnless(SERVER, "set NCCLIENT_NETOPEER2=host:port to run against netopeer2")
@unittest.skipUnless(importlib.util.find_spec("ssh"), "requires ssh-python")
class TestNetopeer2LibSSH(unittest.TestCase):

    def test_get_config_over_libssh(self):
        with connect(use_libssh=True) as m:
            reply = m.get_config(source="running")
            self.assertTrue(reply.ok)
