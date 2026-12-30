import socket
import sys
import threading
import unittest
try:
    from unittest.mock import patch, MagicMock  # Python 3.4 and later
except ImportError:
    from mock import patch, MagicMock
from ncclient.transport.session import *
from ncclient.transport.session import NetconfBase
from ncclient.transport.errors import SessionCloseError
from ncclient.devices.junos import JunosDeviceHandler
try:
    from Queue import Queue, Empty
except ImportError:
    from queue import Queue, Empty
import logging



rpc_reply = """<rpc-reply xmlns:junos="http://xml.juniper.net/junos/12.1X46/junos" attrib1 = "test">
    <software-information>
        <host-name>R1</host-name>
        <product-model>firefly-perimeter</product-model>
        <product-name>firefly-perimeter</product-name>
        <package-information>
            <name>junos</name>
            <comment>JUNOS Software Release [12.1X46-D10.2]</comment>
        </package-information>
    </software-information>
    <cli>
        <banner></banner>
    </cli>
</rpc-reply>
"""

hello_rpc_reply = """<hello>
<capabilities>
<capability>candidate</capability>
<capability>validate</capability>
</capabilities>
<session-id>s001</session-id>
</hello>
"""

notification="""
   <notification
      xmlns="urn:ietf:params:xml:ns:netconf:notification:1.0">
      <eventTime>2007-07-08T00:01:00Z</eventTime>
      <event xmlns="http://example.com/event/1.0">
         <eventClass>fault</eventClass>
         <reportingEntity>
             <card>Ethernet0</card>
         </reportingEntity>
         <severity>major</severity>
       </event>
   </notification>
"""

class TestSession(unittest.TestCase):

    @patch('ncclient.transport.session.HelloHandler.callback')
    def test_dispatch_message(self, mock_handler):
        cap = [':candidate']
        obj = Session(cap)
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj._device_handler = device_handler
        listener = HelloHandler(None, None)
        obj._listeners.add(listener)
        obj._dispatch_message(rpc_reply)
        mock_handler.assert_called_once_with(parse_root(rpc_reply), rpc_reply)

    @patch('ncclient.transport.session.parse_root')
    @patch('ncclient.logging_.SessionLoggerAdapter.error')
    def test_dispatch_message_error(self, mock_log, mock_parse_root):
        mock_parse_root.side_effect = Exception
        cap = [':candidate']
        obj = Session(cap)
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj._device_handler = device_handler
        listener = HelloHandler(None, None)
        obj._listeners.add(listener)
        obj._dispatch_message(rpc_reply)
        self.assertNotEqual(
            mock_log.call_args_list[0][0][0].find("error parsing dispatch message"), -1)

    @patch('ncclient.transport.session.parse_root')
    @patch('ncclient.devices.junos.JunosDeviceHandler.handle_raw_dispatch')
    @patch('ncclient.transport.session.HelloHandler.errback')
    @patch('ncclient.logging_.SessionLoggerAdapter.debug')
    def test_dispatch_message_error2(self, mock_log, mock_errback,
                                     mock_handle_raw_dispatch, mock_parse_root):
        mock_parse_root.side_effect = Exception
        mock_handle_raw_dispatch.return_value = Exception()
        mock_errback.side_effect = Exception
        cap = [':candidate']
        obj = Session(cap)
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj._device_handler = device_handler
        listener = HelloHandler(None, None)
        obj._listeners.add(listener)
        obj._dispatch_message(rpc_reply)
        mock_handle_raw_dispatch.assert_called_once_with(rpc_reply)
        self.assertEqual(
            mock_log.call_args_list[0][0][0].find("error dispatching to"), -1)

    @patch('ncclient.transport.session.HelloHandler.errback')
    def test_dispatch_error(self, mock_handler):
        cap = [':candidate']
        obj = Session(cap)
        listener = HelloHandler(None, None)
        obj._listeners.add(listener)
        obj._dispatch_error("Error")
        mock_handler.assert_called_once_with("Error")

    @patch('ncclient.logging_.SessionLoggerAdapter.info')
    @patch('ncclient.transport.session.Thread.start')
    @patch('ncclient.transport.session.Event')
    def test_post_connect(self, mock_lock, mock_handler, mock_log):
        cap = [':candidate']
        obj = Session(cap)
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj._device_handler = device_handler
        obj._connected = True
        obj._id = 100
        obj._server_capabilities = cap
        obj._post_connect()
        log_args = mock_log.call_args_list[0][0]
        self.assertNotEqual(log_args[0].find("initialized"), -1)
        self.assertNotEqual(log_args[0].find("session-id="), -1)
        self.assertEqual(log_args[1], 100)
        self.assertNotEqual(
            log_args[0].find("server_capabilities="), -1)
        self.assertEqual(log_args[2], [':candidate'])

    @patch('ncclient.transport.session.Thread.start')
    @patch('ncclient.transport.session.Event')
    def test_post_connect_hello_wait_is_bounded(self, mock_event, mock_start):
        # connect(timeout=None) is passed straight through; waiting for the
        # server's <hello> must still be bounded.
        for timeout, expected in ((None, 60), (5, 5)):
            with self.subTest(timeout=timeout):
                mock_event.reset_mock()
                mock_event.return_value.is_set.return_value = False
                obj = Session([':candidate'])
                obj._device_handler = JunosDeviceHandler({'name': 'junos'})
                with patch.object(obj, 'send'):
                    with self.assertRaises(SessionError):
                        obj._post_connect(timeout)
                mock_event.return_value.wait.assert_called_once_with(expected)

    @patch('ncclient.logging_.SessionLoggerAdapter.info')
    @patch('ncclient.transport.session.Thread.start')
    @patch('ncclient.transport.session.Event')
    def test_post_connect2(self, mock_lock, mock_handler, mock_log):
        cap = ['urn:ietf:params:netconf:base:1.1']
        obj = Session(cap)
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj._device_handler = device_handler
        obj._connected = True
        obj._id = 100
        obj._server_capabilities = cap
        obj._post_connect()
        log_args = mock_log.call_args_list[0][0]
        self.assertNotEqual(log_args[0].find("initialized"), -1)
        self.assertNotEqual(log_args[0].find("session-id="), -1)
        self.assertEqual(log_args[1], 100)
        self.assertNotEqual(
            log_args[0].find("server_capabilities="), -1)
        self.assertEqual(log_args[2], ['urn:ietf:params:netconf:base:1.1'])

    def test_add_listener(self):
        cap = [':candidate']
        obj = Session(cap)
        listener = HelloHandler(None, None)
        obj.add_listener(listener)
        self.assertTrue(listener in obj._listeners)

    def test_add_listener_exception(self):
        cap = [':candidate']
        obj = Session(cap)
        listener = Session(None)
        self.assertRaises(SessionError,
            obj.add_listener, listener)

    def test_remove_listener(self):
        cap = [':candidate']
        obj = Session(cap)
        listener = HelloHandler(None, None)
        obj._listeners.add(listener)
        obj.remove_listener(listener)
        self.assertEqual(len(obj._listeners), 0)

    def test_get_listener_instance(self):
        cap = [':candidate']
        obj = Session(cap)
        listener = HelloHandler(None, None)
        obj._listeners.add(listener)
        ret = obj.get_listener_instance(HelloHandler)
        self.assertEqual(ret, listener)

    def test_transport_read_ready_default(self):
        # Transports without their own buffering inherit this: wait on select().
        self.assertFalse(Session([':base:1.0'])._transport_read_ready())

    def test_send_connected(self):
        cap = [':candidate']
        obj = Session(cap)
        obj._connected = True
        obj.send("Hello World")
        self.assertEqual(("Hello World", NetconfBase.BASE_10), obj._q.get())

    def test_send_disconnected(self):
        cap = [':candidate']
        obj = Session(cap)
        obj._connected = False
        self.assertRaises(TransportError,
            obj.send, "Hello World")

    def test_connected(self):
        cap = [':candidate']
        obj = Session(cap)
        obj._connected = True
        self.assertTrue(obj.connected)

    def test_client_capability(self):
        cap = [':validate']
        obj = Session(cap)
        self.assertEqual(obj.client_capabilities, cap)

    def test_server_capability(self):
        cap = [':validate']
        obj = Session(cap)
        obj._server_capabilities = cap
        self.assertEqual(obj.server_capabilities, cap)

    def test_id(self):
        cap = [':validate']
        obj = Session(cap)
        obj._id = "1000"
        self.assertEqual(obj.id, "1000")

    def test_hello_handler_callback_ok(self):

        def ok_cb(id, capabilities):
            self._id = id
            self._server_capabilities = capabilities

        def err_cb(err):
            self.error = err

        listener = HelloHandler(ok_cb, err_cb)
        listener.callback(parse_root(hello_rpc_reply), hello_rpc_reply)
        caps = ["candidate", "validate"]
        self.assertEqual(self._id, "s001")
        self.assertEqual(
            self._server_capabilities._dict,
            Capabilities(caps)._dict)

    @patch('ncclient.transport.session.HelloHandler.parse')
    def test_hello_handler_callback_error(self, mock_parse):

        def ok_cb(id, capabilities):
            self._id = id
            self._server_capabilities = capabilities

        def err_cb(err):
            self.error = "Error"

        mock_parse.side_effect = Exception
        listener = HelloHandler(ok_cb, err_cb)
        listener.callback(parse_root(hello_rpc_reply), hello_rpc_reply)
        self.assertEqual(self.error, "Error")

    def test_hello_handler_build(self):
        cap = [':candidate', ':validate']
        listener = HelloHandler(None, None)
        result = listener.build(cap, None)
        node = new_ele("hello")
        caps = sub_ele(node, "capabilities")
        sub_ele(caps, "capability").text = ":candidate"
        sub_ele(caps, "capability").text = ":validate"
        node = to_xml(node)
        self.assertEqual(node, result)

    def test_hello_handler_parse(self):
        cap = [':candidate']
        obj = Session(cap)
        listener = HelloHandler(None, None)
        obj._listeners.add(listener)
        id, capabilities = listener.parse(hello_rpc_reply)
        self.assertEqual(id, "s001")
        caps = ["candidate", "validate"]
        self.assertEqual(capabilities._dict, Capabilities(caps)._dict)

    def test_hello_handler_parse_strips_whitespace(self):
        # #713: IOS XE wraps a capability in whitespace; empty ones are skipped.
        raw = ('<hello xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"><capabilities>'
               '<capability>urn:ietf:params:netconf:base:1.1</capability>'
               '<capability>\n        urn:ietf:params:netconf:capability:notification:1.1\n'
               '      </capability><capability> </capability><capability/>'
               '</capabilities><session-id>7</session-id></hello>')
        _, caps = HelloHandler.parse(raw)
        self.assertIn(':notification:1.1', caps)
        self.assertIn('urn:ietf:params:netconf:capability:notification:1.1', caps)
        self.assertEqual(list(caps), ['urn:ietf:params:netconf:base:1.1',
                                      'urn:ietf:params:netconf:capability:notification:1.1'])

    def test_notification_handler_valid_notification(self):
        q = Queue()
        listener = NotificationHandler(q)
        listener.callback(parse_root(notification), notification)
        notif = q.get_nowait()
        self.assertEqual(notif.notification_xml, notification)
        self.assertRaises(Empty, q.get_nowait)

    def test_notification_handler_non_notification(self):
        q = Queue()
        listener = NotificationHandler(q)
        # This handler should ignore things that aren't notifications
        listener.callback(parse_root(rpc_reply), rpc_reply)
        self.assertRaises(Empty, q.get_nowait)

    def test_take_notification(self):
        cap = [':candidate']
        obj = Session(cap)
        obj._notification_q.put('Test object')
        self.assertEqual(obj.take_notification(block=False, timeout=None),
                         'Test object')
        self.assertEqual(obj.take_notification(block=False, timeout=None),
                         None)


SERVER_HELLO_10 = (
    b'<?xml version="1.0" encoding="UTF-8"?>'
    b'<hello xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"><capabilities>'
    b'<capability>urn:ietf:params:netconf:base:1.0</capability>'
    b'</capabilities><session-id>4</session-id></hello>]]>]]>')


class RecordingDisconnectListener(SessionDisconnectListener):

    def __init__(self, session=None):
        self.session = session
        self.calls = []  # (exception, session.connected at callback time)
        self.called = threading.Event()

    def callback(self, ex):
        self.calls.append((ex, self.session.connected if self.session else None))
        self.called.set()


@unittest.skipIf(sys.platform == 'win32', "no Unix domain sockets")
class TestSessionDisconnectListener(unittest.TestCase):
    """The disconnect listener (#612), driven by a real session loop over a
    socket pair."""

    def _session(self, hello=True):
        from ncclient.transport.unixSocket import UnixSocketSession
        session = UnixSocketSession(JunosDeviceHandler({'name': 'junos'}))
        session._socket, self.peer = socket.socketpair()
        self.addCleanup(self.peer.close)
        session._connected = True
        self.listener = RecordingDisconnectListener(session)
        session._disconnect_listener = self.listener
        if hello:
            self.peer.sendall(SERVER_HELLO_10)
            session._post_connect(timeout=5)
            self._read_client_hello()
        self.addCleanup(session.close)
        return session

    def _read_client_hello(self):
        # Read what the client sent, as a server would: on Linux, closing a
        # socket with unread data sends a RST, which the client sees as
        # ConnectionResetError instead of EOF.
        self.peer.settimeout(5)
        data = b''
        while not data.endswith(b']]>]]>'):
            data += self.peer.recv(4096)

    def _wait_for_exit(self, session):
        session.join(5)
        self.assertFalse(session.is_alive())

    def test_server_close_notifies_listener(self):
        session = self._session()
        errors = []
        session.add_listener(type('L', (SessionListener,), {
            'callback': lambda self, root, raw: None,
            'errback': lambda self, ex: errors.append(ex)})())
        self.peer.close()
        self._wait_for_exit(session)
        self.assertEqual(len(self.listener.calls), 1)
        ex, connected = self.listener.calls[0]
        self.assertIsInstance(ex, SessionCloseError)
        self.assertFalse(connected)  # closed before the callback
        self.assertEqual(errors, [ex])  # pending RPCs failed first

    def test_client_close_does_not_notify(self):
        session = self._session()
        session.close()
        self._wait_for_exit(session)
        self.assertEqual(self.listener.calls, [])

    def test_close_stops_session_thread(self):
        # #707: the thread used to stay in select() on the closed socket.
        session = self._session()
        session.close()
        session.join(2)
        self.assertFalse(session.is_alive())
        self.assertFalse(session.connected)

    def test_close_session_race_does_not_notify(self):
        # The server closes right after its <close-session> reply, before
        # CloseSession.request() calls close().
        session = self._session()
        session._close_requested = True
        self.peer.close()
        self._wait_for_exit(session)
        self.assertEqual(self.listener.calls, [])

    def test_error_after_close_requested_does_not_notify(self):
        # A read error, rather than EOF, after <close-session> was sent.
        session = self._session()
        session._close_requested = True
        with patch.object(session, '_transport_read', side_effect=ConnectionResetError):
            self.peer.sendall(b'x')  # wake the loop
            self._wait_for_exit(session)
        self.assertEqual(self.listener.calls, [])

    def test_failure_before_hello_does_not_notify(self):
        session = self._session(hello=False)
        self.peer.close()
        self.assertRaises(Exception, session._post_connect, timeout=5)
        self._wait_for_exit(session)
        self.assertEqual(self.listener.calls, [])

    def test_new_session_resets_close_requested(self):
        session = self._session(hello=False)
        session._close_requested = True
        self.peer.sendall(SERVER_HELLO_10)
        session._post_connect(timeout=5)
        self.assertFalse(session._close_requested)
        self.assertTrue(session._established)

    def test_listener_exception_is_logged(self):
        session = self._session()
        self.listener.callback = lambda ex: 1 / 0
        with self.assertLogs('ncclient.transport.unix', 'WARNING') as logs:
            self.peer.close()
            self._wait_for_exit(session)
        self.assertIn('error dispatching disconnect', logs.output[0])

    def test_no_listener(self):
        session = self._session()
        session._disconnect_listener = None
        self.peer.close()
        self._wait_for_exit(session)
        self.assertFalse(session.connected)

    def test_base_callback_not_implemented(self):
        self.assertRaises(NotImplementedError, SessionDisconnectListener().callback, None)

    def test_subscription_callbacks(self):
        # #711: a subscription's notifications reach its callback; when the
        # server closes, its errback is told before the disconnect listener.
        session = self._session()
        updates, order = [], []
        session._subscriptions.add(
            7, lambda n: updates.append(n),
            lambda ex: order.append(('errback', ex, self.listener.calls[:])))
        self.peer.sendall(
            b'<notification xmlns="urn:ietf:params:xml:ns:netconf:notification:1.0">'
            b'<eventTime>2026-12-30T15:14:53Z</eventTime>'
            b'<push-update xmlns="urn:ietf:params:xml:ns:yang:ietf-yang-push"><id>7</id>'
            b'</push-update></notification>]]>]]>')
        self.peer.close()
        self._wait_for_exit(session)
        self.assertEqual([n.subscription_id for n in updates], [7])
        self.assertTrue(session._notification_q.empty())
        (_, ex, listener_calls), = order
        self.assertIsInstance(ex, SessionCloseError)
        self.assertEqual(listener_calls, [])
        self.assertEqual(len(self.listener.calls), 1)

    def test_client_close_does_not_fail_subscriptions(self):
        session = self._session()
        errback = MagicMock()
        session._subscriptions.add(7, None, errback)
        session.close()
        self._wait_for_exit(session)
        errback.assert_not_called()
