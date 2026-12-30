"""Messages that aren't UTF-8 or can't be parsed (#718): they fail the RPC they
answer, with the error, and the session carries on."""
import re
import socket
import sys
import threading
import time
import unittest
from unittest.mock import MagicMock

from lxml import etree

from ncclient.devices.default import DefaultDeviceHandler
from ncclient.manager import Manager, make_device_handler
from ncclient.operations import TimeoutExpiredError
from ncclient.operations.rpc import RPCReplyListener
from ncclient.transport import SessionListener
from ncclient.transport.parser import DefaultXMLParser
from ncclient.transport.session import NetconfBase, Session, _message_id

BASE = b'urn:ietf:params:netconf:base:'
REPLY = (b'<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="%s">'
         b'<data><d>%s</d></data></rpc-reply>')


class TestMessageId(unittest.TestCase):

    def test_message_id(self):
        for raw in ('<rpc-reply message-id="101"/>',
                    "<?xml version='1.0'?>\n<!-- c --><nc:rpc-reply xmlns:nc='x' message-id='101'>",
                    b'<rpc-reply a="1"\n  message-id = "101"><d>caf\xe9</d>',
                    b'\xef\xbb\xbf<?xml version="1.0"?><rpc-reply message-id="101">',
                    '\ufeff<rpc-reply message-id="101">'):
            with self.subTest(raw=raw):
                self.assertEqual(_message_id(raw), "101")

    def test_no_message_id(self):
        for raw in ('<notification><eventTime/></notification>',
                    '<rpc-reply><data message-id="101"/></rpc-reply>',  # not on the root
                    b'\xff\xfe', ''):
            with self.subTest(raw=raw):
                self.assertIsNone(_message_id(raw))


class TestDispatchMalformed(unittest.TestCase):

    def setUp(self):
        self.session = Session({})
        self.session._established = True
        self.listener = SessionListener()
        self.listener.callback, self.listener.errback, self.listener._fail = (
            MagicMock(), MagicMock(), MagicMock())
        self.session.add_listener(self.listener)
        self.err = ValueError("bad")

    def test_fails_the_rpc(self):
        self.listener._fail.return_value = True
        self.session._dispatch_malformed(b'<rpc-reply message-id="7">caf\xe9', self.err)
        self.listener._fail.assert_called_once_with("7", self.err)
        self.listener.errback.assert_not_called()

    def test_unknown_or_missing_id_is_logged(self):
        self.listener._fail.return_value = False
        for raw in ('<rpc-reply message-id="7"><', '<notification><'):
            with self.subTest(raw=raw):
                with self.assertLogs('ncclient.transport.session', 'WARNING'):
                    self.session._dispatch_malformed(raw, self.err)
        self.listener.errback.assert_not_called()

    def test_before_hello(self):
        self.session._established = False
        # Not UTF-8: ends the session, as it always has
        self.assertRaises(ValueError, self.session._dispatch_malformed, b'\xe9', self.err)
        # Can't be parsed: logged, as it always has been
        with self.assertLogs('ncclient.transport.session', 'ERROR'):
            self.session._dispatch_malformed('<', self.err)
        self.listener._fail.assert_not_called()


class TestReplyListenerFail(unittest.TestCase):

    def test_fail(self):
        listener = RPCReplyListener(Session({}), MagicMock())
        rpc, err = MagicMock(), ValueError("bad")
        listener.register("7", rpc)
        self.assertTrue(listener._fail("7", err))
        rpc.deliver_error.assert_called_once_with(err)
        self.assertFalse(listener._fail("7", err))  # gone


class _FakeServer:
    """A real session and Manager over a socket pair, the peer playing server."""

    def connect(self, version=b'1.0', handler=None):
        from ncclient.transport.unixSocket import UnixSocketSession
        self.chunked = version == b'1.1'
        handler = handler or DefaultDeviceHandler({'name': 'default'})
        session = UnixSocketSession(handler)
        session._socket, self.peer = socket.socketpair()
        self.addCleanup(self.peer.close)
        session._connected = True
        self.peer.sendall(b'<hello xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"><capabilities>'
                          b'<capability>' + BASE + version + b'</capability></capabilities>'
                          b'<session-id>1</session-id></hello>]]>]]>')
        session._post_connect(timeout=5)
        self.assertEqual(session._base, NetconfBase.BASE_11 if self.chunked else NetconfBase.BASE_10)
        self.addCleanup(session.close)
        self.buf = self._read(b']]>]]>')  # the client's hello
        self.session = session
        return Manager(session, handler, timeout=5)

    def _read(self, until):
        self.peer.settimeout(5)
        data = b''
        while until not in data:
            data += self.peer.recv(65536)
        return data

    def _frame(self, message):
        if self.chunked:
            return b'\n#%d\n%s\n##\n' % (len(message), message)
        return message + b']]>]]>'

    def serve(self, *bodies):
        """Answer the next len(bodies) RPCs: each body is a function of the
        message-id, returning the reply's bytes."""
        def run():
            for body in bodies:
                rpc = self._read(b'\n##\n' if self.chunked else b']]>]]>')
                id = re.search(rb'message-id="([^"]+)"', rpc).group(1)
                self.peer.sendall(self._frame(body(id)))
        threading.Thread(target=run, daemon=True).start()

    def get(self, m):
        start = time.monotonic()
        try:
            return m.get(), time.monotonic() - start
        except Exception as e:
            return e, time.monotonic() - start


@unittest.skipIf(sys.platform == 'win32', "no Unix domain sockets")
class TestMalformedReplies(_FakeServer, unittest.TestCase):

    def check(self, version, bad, expected):
        m = self.connect(version)
        self.serve(bad, lambda id: REPLY % (id, b'ok'))
        result, elapsed = self.get(m)
        self.assertIsInstance(result, expected)
        self.assertLess(elapsed, 2)  # not a timeout
        self.assertTrue(m.connected)
        reply, _ = self.get(m)  # the session carries on
        self.assertEqual(reply.data_ele.findtext("{urn:ietf:params:xml:ns:netconf:base:1.0}d"), "ok")

    def test_not_utf8(self):
        for version in (b'1.0', b'1.1'):
            with self.subTest(version=version):
                self.check(version, lambda id: b'<?xml version="1.0" encoding="ISO-8859-1"?>'
                           + REPLY % (id, b'caf\xe9'), UnicodeDecodeError)

    def test_not_well_formed(self):
        for version in (b'1.0', b'1.1'):
            for body in (b'a\x02b', b'&nope;', b'<e>'):
                with self.subTest(version=version, body=body):
                    self.check(version, lambda id: REPLY % (id, body), etree.XMLSyntaxError)

    def test_malformed_notification_is_dropped(self):
        m = self.connect()
        self.serve(lambda id: b'<notification xmlns="urn:ietf:params:xml:ns:netconf:notification:1.0">'
                              b'caf\xe9</notification>]]>]]>' + REPLY % (id, b'ok'))
        with self.assertLogs('ncclient.transport', 'WARNING'):
            reply, _ = self.get(m)
        self.assertEqual(reply.data_ele.findtext("{urn:ietf:params:xml:ns:netconf:base:1.0}d"), "ok")
        self.assertIsNone(m.take_notification(block=False))


@unittest.skipIf(sys.platform == 'win32', "no Unix domain sockets")
class TestUnattributableReplies(_FakeServer, unittest.TestCase):
    """A reply no pending RPC is waiting for is logged and dropped, and the
    session carries on (#708, #726)."""

    def junos_sax(self):
        handler = make_device_handler({'name': 'junos', 'use_filter': True})
        m = self.connect(handler=handler)
        self.session.parser = handler.get_xml_parser(self.session)  # as connect() does
        return m

    def time_out_then_reply(self, m, reply):
        """Send an RPC that times out, then *reply* (a function of its message-id)."""
        timed_out = threading.Event()

        def run():
            rpc = self._read(b']]>]]>')
            id = re.search(rb'message-id="([^"]+)"', rpc).group(1)
            timed_out.wait(5)
            self.peer.sendall(self._frame(reply(id)))
        threading.Thread(target=run, daemon=True).start()
        m.timeout = 0.2
        with self.assertRaises(TimeoutExpiredError):
            m.get()
        timed_out.set()
        m.timeout = 5

    def assert_carries_on(self, m):
        self.serve(lambda id: REPLY % (id, b'ok'))
        reply, _ = self.get(m)
        self.assertTrue(m.connected)
        self.assertIn('>ok</', str(reply))  # an RPCReply, or the NCElement Junos transforms it into

    def test_junos_sax_late_reply(self):
        m = self.junos_sax()
        with self.assertLogs('ncclient.operations.rpc', 'WARNING') as logs:
            self.time_out_then_reply(m, lambda id: REPLY % (id, b'late'))
            self.assert_carries_on(m)
        self.assertIn("unknown 'message-id'", '\n'.join(logs.output))

    def test_reply_without_message_id(self):
        # E.g. a server's malformed-message error for an <rpc> it couldn't parse.
        no_id = (b'<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"><rpc-error>'
                 b'<error-type>rpc</error-type><error-tag>malformed-message</error-tag>'
                 b'<error-severity>error</error-severity></rpc-error></rpc-reply>')
        for name, connect in (('default', self.connect), ('junos SAX', self.junos_sax)):
            with self.subTest(handler=name):
                m = connect()
                with self.assertLogs('ncclient.operations.rpc', 'WARNING') as logs:
                    self.time_out_then_reply(m, lambda id: no_id)
                    self.assert_carries_on(m)
                self.assertIn("without a 'message-id'", '\n'.join(logs.output))


class Latin1DeviceHandler(DefaultDeviceHandler):
    """An on-demand handler that accepts ISO-8859-1, as in examples/base/nc14.py."""

    def decode_message(self, data):
        if b'encoding="ISO-8859-1"' in data[:60]:
            return data.decode('iso8859-1')
        return super().decode_message(data)


class RejectingDeviceHandler(DefaultDeviceHandler):

    def decode_message(self, data):
        if b'reject' in data:
            raise ValueError("rejected")
        return super().decode_message(data)


class TestDecodeMessage(unittest.TestCase):

    def test_default_is_strict_utf8(self):
        handler = DefaultDeviceHandler({})
        self.assertEqual(handler.decode_message('café'.encode()), 'café')
        self.assertRaises(UnicodeDecodeError, handler.decode_message, b'caf\xe9')

    def test_session_without_handler(self):
        # A custom Session subclass may not set a device handler: strict UTF-8
        session = MagicMock(_device_handler=None)
        parser = DefaultXMLParser(session)
        parser._dispatch('café'.encode())
        session._dispatch_message.assert_called_once_with('café')
        parser._dispatch(b'caf\xe9')
        (data, err), _ = session._dispatch_malformed.call_args
        self.assertEqual(data, b'caf\xe9')
        self.assertIsInstance(err, UnicodeDecodeError)


@unittest.skipIf(sys.platform == 'win32', "no Unix domain sockets")
class TestDecodeMessageHook(_FakeServer, unittest.TestCase):
    """decode_message() on a handler passed as device_params={'handler': ...}."""

    def test_accepts_another_encoding(self):
        handler = make_device_handler({'handler': Latin1DeviceHandler})
        for version in (b'1.0', b'1.1'):
            with self.subTest(version=version):
                m = self.connect(version, handler)
                self.serve(lambda id: b'<?xml version="1.0" encoding="ISO-8859-1"?>'
                           + REPLY % (id, b'caf\xe9'))
                reply, _ = self.get(m)
                self.assertEqual(reply.data_ele.findtext(
                    "{urn:ietf:params:xml:ns:netconf:base:1.0}d"), "café")

    def test_rejected_message_fails_its_rpc(self):
        m = self.connect(handler=make_device_handler({'handler': RejectingDeviceHandler}))
        self.serve(lambda id: REPLY % (id, b'reject'), lambda id: REPLY % (id, b'ok'))
        result, elapsed = self.get(m)
        self.assertIsInstance(result, ValueError)
        self.assertLess(elapsed, 2)
        reply, _ = self.get(m)
        self.assertEqual(reply.data_ele.findtext("{urn:ietf:params:xml:ns:netconf:base:1.0}d"), "ok")
