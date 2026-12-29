"""Integration tests against a real NETCONF server: netopeer2/sysrepo.

They only run when NCCLIENT_NETOPEER2 is set to the server's host:port; see
the Dockerfile in this directory for how to start one:

    docker build -t ncclient-netopeer2 test/integration/netopeer2
    docker run -d --name ncclient-netopeer2 -p 127.0.0.1:8830:830 ncclient-netopeer2
    NCCLIENT_NETOPEER2=127.0.0.1:8830 pytest test/integration
"""
import importlib.util
import os
import unittest

from lxml import etree

from ncclient import manager
from ncclient.operations import RPCError

SERVER = os.environ.get("NCCLIENT_NETOPEER2")
TEST_NS = "urn:ncclient:test"
BASE_NS = "urn:ietf:params:xml:ns:netconf:base:1.0"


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
@unittest.skipUnless(importlib.util.find_spec("ssh"), "requires ssh-python")
class TestNetopeer2LibSSH(unittest.TestCase):

    def test_get_config_over_libssh(self):
        with connect(use_libssh=True) as m:
            reply = m.get_config(source="running")
            self.assertTrue(reply.ok)
