
import sys
import unittest
from ncclient.devices.junos import JunosDeviceHandler

try:
    from unittest.mock import MagicMock, patch, call
except ImportError:
    from mock import MagicMock, patch, call

# only import on non-Windows platforms
if sys.platform != 'win32':
    from ncclient.transport.errors import UnixSocketError
    from ncclient.transport.unixSocket import UnixSocketSession

PATH = '/tmp/test_socket.sock'

class TestUnixSocket(unittest.TestCase):

    @unittest.skipIf(sys.platform.startswith('win'), "Skipping on Windows")
    def test_close_UnixSocket(self):
        # Mock this session's socket only (see test_tls.py's test_close_tls).
        session = UnixSocketSession(MagicMock())
        session._socket = mock_socket = MagicMock()
        session._connected = True
        session.close()
        mock_socket.close.assert_called_once_with()
        self.assertFalse(session.connected)

    @unittest.skipIf(sys.platform.startswith('win'), "Skipping on Windows")
    def test_close_never_connected(self):
        session = UnixSocketSession(MagicMock())
        # _socket is None before connect(); close() must not raise
        session.close()
        session.close()
        self.assertFalse(session.connected)

    @unittest.skipIf(sys.platform.startswith('win'), "Skipping on Windows")
    @patch('socket.socket')
    @patch('ncclient.transport.Session._post_connect')
    def test_connect_UnixSocket(self, mock_post_connect, mock_socket):
        session = UnixSocketSession(MagicMock())
        session.connect(path=PATH)
        self.assertTrue(session.connected)
