# -*- coding: utf-8 -*-
import os
import subprocess
import sys
import threading
import unittest
from unittest.mock import MagicMock, patch, call

from ncclient.transport.ssh import SSHSession
from ncclient.transport import AuthenticationError, SessionCloseError, NetconfBase, SSHError
import paramiko
from ncclient.devices.junos import JunosDeviceHandler

try:
    import selectors
except ImportError:
    import selectors2 as selectors


SSH_KEYTYPE = 'ssh-ed25519'
SSH_PUBKEY = 'test/unit/transport/certs/id_ed25519_test.pub'
SSH_CERT = 'test/unit/transport/certs/id_ed25519_test-cert.pub'

reply_data = """<rpc-reply xmlns:junos="http://xml.juniper.net/junos/12.1X46/junos" attrib1 = "test">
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
</rpc-reply>"""

reply_ok = """<rpc-reply>
    <ok/>
<rpc-reply/>"""

# A buffer of data with two complete messages and an incomplete message
rpc_reply = reply_data + "\n]]>]]>\n" + reply_ok + "\n]]>]]>\n" + reply_ok

reply_ok_chunk = "\n#%d\n%s\n##\n" % (len(reply_ok), reply_ok)

# einarnn: this test message had to be reduced in size as the improved
# 1.1 parsing finds a whole fragment in it, so needed to have less
# data in it than the terminating '>'
reply_ok_partial_chunk = "\n#%d\n%s" % (len(reply_ok), reply_ok[:-1])

# A buffer of data with two complete messages and an incomplete message
rpc_reply11 = "\n#%d\n%s\n#%d\n%s\n##\n%s%s" % (
    30, reply_data[:30], len(reply_data[30:]), reply_data[30:],
    reply_ok_chunk, reply_ok_partial_chunk)


rpc_reply_part_1 = """<rpc-reply xmlns:junos="http://xml.juniper.net/junos/12.1X46/junos" attrib1 = "test">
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
]]>]]"""

rpc_reply_part_2 = """>
<rpc-reply>
    <ok/>
<rpc-reply/>"""


class TestSSH(unittest.TestCase):

    def _test_parsemethod(self, mock_dispatch, parsemethod, reply, ok_chunk,
                          expected_messages):
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._buffer.write(bytes(reply, "utf-8"))
        remainder = bytes(ok_chunk, "utf-8")
        parsemethod(obj)

        for i in range(0, len(expected_messages)):
            call = mock_dispatch.call_args_list[i][0][0]
            self.assertEqual(call, expected_messages[i])

        self.assertEqual(obj._buffer.getvalue(), remainder)

    @patch('ncclient.transport.ssh.Session._dispatch_message')
    def test_parse(self, mock_dispatch):
        self._test_parsemethod(mock_dispatch, SSHSession._parse, rpc_reply,
                               "\n" + reply_ok, [reply_data])

    @patch('ncclient.transport.ssh.Session._dispatch_message')
    def test_parse11(self, mock_dispatch):
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._buffer.write(bytes(rpc_reply11, "utf-8"))
        remainder = bytes(reply_ok_partial_chunk, "utf-8")
        obj.parser._parse11()

        expected_messages = [reply_data, reply_ok]
        for i in range(0, len(expected_messages)):
            call = mock_dispatch.call_args_list[i][0][0]
            self.assertEqual(call, expected_messages[i])

        self.assertEqual(obj._buffer.getvalue(), remainder)

    @patch('ncclient.transport.ssh.Session._dispatch_message')
    def test_parse_incomplete_delimiter(self, mock_dispatch):
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        b = bytes(rpc_reply_part_1, "utf-8")
        obj._buffer.write(b)
        obj._parse()
        self.assertFalse(mock_dispatch.called)
        b = bytes(rpc_reply_part_2, "utf-8")
        obj._buffer.write(b)
        obj._parse()
        self.assertTrue(mock_dispatch.called)

    @patch('paramiko.transport.Transport.auth_publickey')
    @patch('paramiko.agent.AgentSSH.get_keys')
    def test_auth_agent(self, mock_get_key, mock_auth_public_key):
        key = paramiko.PKey(msg="hello")
        mock_get_key.return_value = [key]
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._transport = paramiko.Transport(MagicMock())
        obj._auth('user', 'password', [], True, True, None)
        self.assertEqual(
            (mock_auth_public_key.call_args_list[0][0][1]).__repr__(),
            key.__repr__())

    @patch('paramiko.transport.Transport.auth_publickey')
    @patch('paramiko.agent.AgentSSH.get_keys')
    def test_auth_agent_with_key(self, mock_get_key, mock_auth_public_key):
        expected_blob = paramiko.PublicBlob.from_file(SSH_PUBKEY).key_blob
        expected = paramiko.PKey.from_type_string(SSH_KEYTYPE, expected_blob)
        expected.load_certificate(SSH_PUBKEY)

        agentkey_blob = paramiko.PublicBlob.from_file(SSH_PUBKEY).key_blob
        agentkey = paramiko.PKey.from_type_string(SSH_KEYTYPE, agentkey_blob)
        mock_get_key.return_value = [agentkey]

        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._transport = paramiko.Transport(MagicMock())
        obj._auth('user', 'password', [SSH_PUBKEY], True, True, None)
        self.assertEqual(
            (mock_auth_public_key.call_args_list[0][0][1]).__repr__(),
            expected.__repr__())
        self.assertEqual(
            (mock_auth_public_key.call_args_list[0][0][1]).public_blob,
            expected.public_blob)

    @patch('paramiko.transport.Transport.auth_publickey')
    @patch('paramiko.agent.AgentSSH.get_keys')
    def test_auth_agent_with_cert(self, mock_get_key, mock_auth_public_key):
        expected_blob = paramiko.PublicBlob.from_file(SSH_PUBKEY).key_blob
        expected = paramiko.PKey.from_type_string(SSH_KEYTYPE, expected_blob)
        expected.load_certificate(SSH_CERT)

        agentkey_blob = paramiko.PublicBlob.from_file(SSH_PUBKEY).key_blob
        agentkey = paramiko.PKey.from_type_string(SSH_KEYTYPE, agentkey_blob)
        mock_get_key.return_value = [agentkey]

        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._transport = paramiko.Transport(MagicMock())
        obj._auth('user', 'password', [SSH_CERT], True, True, None)
        self.assertEqual(
            (mock_auth_public_key.call_args_list[0][0][1]).__repr__(),
            expected.__repr__())
        self.assertEqual(
            (mock_auth_public_key.call_args_list[0][0][1]).public_blob,
            expected.public_blob)

    @patch('paramiko.transport.Transport.auth_publickey')
    @patch('paramiko.agent.AgentSSH.get_keys')
    def test_auth_agent_exception(self, mock_get_key, mock_auth_public_key):
        key = paramiko.PKey()
        mock_get_key.return_value = [key]
        mock_auth_public_key.side_effect = paramiko.ssh_exception.AuthenticationException
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._transport = paramiko.Transport(MagicMock())
        self.assertRaises(AuthenticationError,
            obj._auth,'user', None, [], True, False, None)

    @patch('paramiko.transport.Transport.auth_publickey')
    @patch('paramiko.PKey.from_path')
    def test_auth_keyfiles(self, mock_get_key, mock_auth_public_key):
        key = paramiko.PKey()
        mock_get_key.return_value = key
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._transport = paramiko.Transport(MagicMock())
        obj._auth('user', 'password', ["key_file_name"], False, True, None)
        self.assertEqual(
            (mock_auth_public_key.call_args_list[0][0][1]).__repr__(),
            key.__repr__())

    @patch('paramiko.transport.Transport.auth_publickey')
    @patch('paramiko.PKey.from_path')
    def test_auth_keyfiles_exception(self, mock_get_key, mock_auth_public_key):
        key = paramiko.PKey()
        mock_get_key.side_effect = paramiko.ssh_exception.PasswordRequiredException
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._transport = paramiko.Transport(MagicMock())
        self.assertRaises(AuthenticationError,
            obj._auth,'user', None, ["key_file_name"], False, True, None)

    @patch('os.path.isfile')
    @patch('paramiko.transport.Transport.auth_publickey')
    @patch('paramiko.PKey.from_path')
    def test_auth_default_keyfiles(self, mock_get_key, mock_auth_public_key,
                                   mock_is_file):
        key = paramiko.PKey()
        mock_get_key.return_value = key
        mock_is_file.return_value = True
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._transport = paramiko.Transport(MagicMock())
        obj._auth('user', 'password', [], False, True, None)
        self.assertEqual(
            (mock_auth_public_key.call_args_list[0][0][1]).__repr__(),
            key.__repr__())

    @patch('os.path.isfile')
    @patch('paramiko.transport.Transport.auth_publickey')
    @patch('paramiko.PKey.from_path')
    def test_auth_default_keyfiles_exception(self, mock_get_key,
                                             mock_auth_public_key, mock_is_file):
        key = paramiko.PKey()
        mock_is_file.return_value = True
        mock_get_key.side_effect = paramiko.ssh_exception.PasswordRequiredException
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._transport = paramiko.Transport(MagicMock())
        self.assertRaises(AuthenticationError,
			              obj._auth,'user', None, [], False, True, None)

    @patch('paramiko.transport.Transport.auth_password')
    def test_auth_password(self, mock_auth_password):
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._transport = paramiko.Transport(MagicMock())
        obj._auth('user', 'password', [], False, True, None)
        self.assertEqual(
            mock_auth_password.call_args_list[0][0],
            ('user',
             'password'))

    @patch('paramiko.transport.Transport.auth_password')
    def test_auth_exception(self, mock_auth_password):
        mock_auth_password.side_effect = Exception
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._transport = paramiko.Transport(MagicMock())
        self.assertRaises(AuthenticationError,
            obj._auth, 'user', 'password', [], False, True, None)

    def test_auth_no_methods_exception(self):
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._transport = paramiko.Transport(MagicMock())
        self.assertRaises(AuthenticationError,
            obj._auth,'user', None, [], False, False, None)

    @patch('paramiko.transport.Transport.close')
    def test_close(self, mock_close):
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._transport = paramiko.Transport(MagicMock())
        obj._transport.active = True
        obj._connected = True
        obj.close()
        mock_close.assert_called_once_with()
        self.assertFalse(obj._connected)

    def test_close_join_is_bounded(self):
        # A session thread that never exits must not hang close() (#394).
        obj = SSHSession(JunosDeviceHandler({'name': 'junos'}))
        with patch.object(obj, 'is_alive', return_value=True), \
                patch.object(obj, 'join') as mock_join, \
                self.assertLogs('ncclient.transport.ssh', 'WARNING') as logs:
            obj.close()
        mock_join.assert_called_once_with(SSHSession._CLOSE_JOIN_TIMEOUT)
        self.assertIn('still running', logs.output[0])
        self.assertFalse(obj._connected)

    def test_close_never_connected(self):
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        # _transport is None before connect(); close() must not raise
        obj.close()
        obj.close()
        self.assertFalse(obj._connected)

    @patch('paramiko.transport.Transport.close')
    def test_close_is_idempotent(self, mock_close):
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._transport = paramiko.Transport(MagicMock())
        obj._transport.active = True
        obj._connected = True
        obj.close()
        # The mock does not deactivate the transport like the real
        # Transport.close() does, so reflect that change manually.
        obj._transport.active = False
        obj.close()
        mock_close.assert_called_once_with()
        self.assertFalse(obj._connected)

    @patch('paramiko.hostkeys.HostKeys.load')
    def test_load_host_key(self, mock_load):
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj.load_known_hosts("file_name")
        mock_load.assert_called_once_with("file_name")

    @patch('os.path.expanduser')
    @patch('paramiko.hostkeys.HostKeys.load')
    def test_load_host_key_2(self, mock_load, mock_os):
        mock_os.return_value = "file_name"
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj.load_known_hosts()
        mock_load.assert_called_once_with("file_name")

    @patch('os.path.expanduser')
    @patch('paramiko.hostkeys.HostKeys.load')
    def test_load_host_key_IOError(self, mock_load, mock_os):
        mock_os.return_value = "file_name"
        mock_load.side_effect = IOError
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj.load_known_hosts()
        mock_load.assert_called_with("file_name")

    @patch('ncclient.transport.ssh.hexlify')
    @patch('os.path.expanduser')
    @patch('paramiko.HostKeys')
    @patch('paramiko.Transport')
    @patch('ncclient.transport.ssh.SSHSession._post_connect')
    @patch('ncclient.transport.ssh.SSHSession._auth')
    def test_ssh_known_hosts(self, mock_auth, mock_pc,
                             mock_transport, mock_hk,
                             mock_os, mock_hex):
        mock_os.return_value = "file_name"
        hk_inst = MagicMock(check=MagicMock(return_value=True))
        mock_hk.return_value = hk_inst
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj.connect(host='h', sock=MagicMock())
        hk_inst.load.assert_called_once_with('file_name')
        mock_os.assert_called_once_with('~/.ssh/known_hosts')

    @patch('ncclient.transport.ssh.hexlify')
    @patch('ncclient.transport.ssh.open')
    @patch('os.path.expanduser')
    @patch('paramiko.HostKeys')
    @patch('paramiko.Transport')
    @patch('paramiko.SSHConfig')
    @patch('ncclient.transport.ssh.SSHSession._post_connect')
    @patch('ncclient.transport.ssh.SSHSession._auth')
    def test_ssh_known_hosts_2(self, mock_auth, mock_pc,
                               mock_sshc, mock_transport, mock_hk,
                               mock_os, mock_open, mock_hex):
        mock_os.return_value = "file_name"
        hk_inst = MagicMock(check=MagicMock(return_value=True))
        mock_hk.return_value = hk_inst
        config = {'userknownhostsfile': 'known_hosts_file'}
        mock_sshc.return_value = MagicMock(lookup=lambda _h: config)
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj.connect(host='h', sock=MagicMock(), ssh_config=True)
        hk_inst.load.assert_called_once_with('file_name')
        mock_os.mock_calls == [call('~/.ssh/config'), call('known_hosts_file')]

    @patch('paramiko.Transport')
    @patch('ncclient.transport.ssh.SSHSession._post_connect')
    @patch('ncclient.transport.ssh.SSHSession._auth')
    def test_connect_banner_and_auth_timeout(self, mock_auth, mock_pc,
                                             mock_transport):
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj.connect(host='h', sock=MagicMock(), hostkey_verify=False,
                    banner_timeout=42, auth_timeout=99)
        self.assertEqual(mock_transport.return_value.banner_timeout, 42)
        self.assertEqual(mock_transport.return_value.auth_timeout, 99)

    @patch('paramiko.Transport')
    @patch('ncclient.transport.ssh.SSHSession._post_connect')
    @patch('ncclient.transport.ssh.SSHSession._auth')
    def test_connect_timeouts_unset_leaves_paramiko_defaults(
            self, mock_auth, mock_pc, mock_transport):
        transport = MagicMock()
        transport.banner_timeout = 'sentinel-banner'
        transport.auth_timeout = 'sentinel-auth'
        mock_transport.return_value = transport
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj.connect(host='h', sock=MagicMock(), hostkey_verify=False)
        self.assertEqual(transport.banner_timeout, 'sentinel-banner')
        self.assertEqual(transport.auth_timeout, 'sentinel-auth')

    @patch('paramiko.Transport')
    @patch('ncclient.transport.ssh.SSHSession._post_connect')
    @patch('ncclient.transport.ssh.SSHSession._auth')
    def test_connect_disabled_algorithms(self, mock_auth, mock_pc,
                                         mock_transport):
        disabled = {'pubkeys': ['rsa-sha2-512', 'rsa-sha2-256'],
                    'keys': ['rsa-sha2-512', 'rsa-sha2-256']}
        sock = MagicMock()
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj.connect(host='h', sock=sock, hostkey_verify=False,
                    disabled_algorithms=disabled)
        mock_transport.assert_called_once_with(sock,
                                               disabled_algorithms=disabled)

    @patch('paramiko.Transport')
    @patch('ncclient.transport.ssh.SSHSession._post_connect')
    @patch('ncclient.transport.ssh.SSHSession._auth')
    def test_connect_disabled_algorithms_unset_leaves_paramiko_defaults(
            self, mock_auth, mock_pc, mock_transport):
        sock = MagicMock()
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj.connect(host='h', sock=sock, hostkey_verify=False)
        mock_transport.assert_called_once_with(sock)

    @staticmethod
    def _supplied_channel():
        channel = MagicMock(closed=False)
        channel.get_transport.return_value.is_active.return_value = True
        return channel

    @patch('paramiko.Transport')
    @patch('ncclient.transport.ssh.SSHSession._post_connect')
    @patch('ncclient.transport.ssh.SSHSession._auth')
    def test_connect_channel_skips_transport_setup(self, mock_auth, mock_pc,
                                                    mock_transport):
        channel = self._supplied_channel()
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj.connect(host='h', channel=channel, timeout=7)
        mock_transport.assert_not_called()
        mock_auth.assert_not_called()
        mock_pc.assert_called_once_with(7)
        channel.get_transport.return_value.open_session.assert_not_called()
        channel.invoke_subsystem.assert_not_called()
        self.assertIs(obj._channel, channel)
        self.assertIs(obj.transport, channel.get_transport.return_value)
        self.assertEqual(obj.host, 'h')
        self.assertTrue(obj.connected)

    @patch('ncclient.transport.ssh.SSHSession._post_connect')
    def test_connect_channel_closed_raises(self, mock_pc):
        channel = self._supplied_channel()
        channel.closed = True
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        self.assertRaises(SSHError, obj.connect, host='h', channel=channel)
        mock_pc.assert_not_called()
        self.assertIsNone(obj.transport)

    @patch('ncclient.transport.ssh.SSHSession._post_connect')
    def test_close_supplied_channel_keeps_transport(self, mock_pc):
        channel = self._supplied_channel()
        transport = channel.get_transport.return_value
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj.connect(host='h', channel=channel)
        obj.close()
        channel.close.assert_called_with()
        transport.close.assert_not_called()
        self.assertFalse(obj._connected)

    @patch('ncclient.transport.ssh.SSHSession._post_connect')
    def test_close_supplied_channel_after_peer_dropped_transport(self, mock_pc):
        channel = self._supplied_channel()
        # paramiko raises EOFError sending CHANNEL_CLOSE over a dead transport
        channel.close.side_effect = [EOFError, None]  # a second close is a no-op
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj.connect(host='h', channel=channel)
        obj.close()
        channel.get_transport.return_value.close.assert_not_called()
        self.assertFalse(obj._connected)

    def test_transport_read_ready_when_channel_closed(self):
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._channel = paramiko.Channel("c100")
        self.assertFalse(obj._transport_read_ready())
        obj._channel.closed = True
        self.assertTrue(obj._transport_read_ready())

    @patch('ncclient.transport.ssh.hexlify')
    @patch('os.path.expanduser')
    @patch('paramiko.HostKeys')
    @patch('paramiko.Transport')
    @patch('ncclient.transport.ssh.SSHSession._post_connect')
    @patch('ncclient.transport.ssh.SSHSession._auth')
    def test_ssh_known_hosts_preserves_rsa_sha2_algorithms(
            self, mock_auth, mock_pc, mock_transport, mock_hk, mock_os,
            mock_hex):
        mock_os.return_value = "file_name"
        hk_inst = MagicMock(check=MagicMock(return_value=True))
        hk_inst.lookup.side_effect = [
            {},
            {"ssh-rsa": MagicMock()},
        ]
        mock_hk.return_value = hk_inst
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj.connect(host='h', sock=MagicMock())
        self.assertEqual(
            mock_transport.return_value._preferred_keys,
            ["rsa-sha2-512", "rsa-sha2-256", "ssh-rsa"])

    @patch('ncclient.transport.ssh.hexlify')
    @patch('paramiko.RSAKey')
    @patch('paramiko.Transport')
    @patch('ncclient.transport.ssh.SSHSession._post_connect')
    @patch('ncclient.transport.ssh.SSHSession._auth')
    def test_ssh_hostkey_b64_preserves_rsa_sha2_algorithms(
            self, mock_auth, mock_pc, mock_transport, mock_rsa_key, mock_hex):
        mock_rsa_key.return_value.get_name.return_value = "ssh-rsa"
        mock_transport.return_value.get_remote_server_key.return_value = (
            mock_rsa_key.return_value
        )
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj.connect(host='h', sock=MagicMock(), hostkey_b64='AAAA')
        self.assertEqual(
            mock_transport.return_value._preferred_keys,
            ["rsa-sha2-512", "rsa-sha2-256", "ssh-rsa"])

    @patch('ncclient.transport.ssh.SSHSession.close')
    @patch('paramiko.channel.Channel.recv')
    @patch('selectors.DefaultSelector.select')
    @patch('ncclient.transport.ssh.Session._dispatch_error')
    def test_run_receive_py3(self, mock_error, mock_selector, mock_recv, mock_close):
        mock_selector.return_value = True
        mock_recv.return_value = 0
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._channel = paramiko.Channel("c100")
        obj.run()
        self.assertTrue(
            isinstance(
                mock_error.call_args_list[0][0][0],
                SessionCloseError))

    def test_run_send_py3_10(self):
        self._test_run_send_py3(NetconfBase.BASE_10,
                                lambda msg: msg.encode() + b"]]>]]>")

    def test_run_send_py3_11(self):
        def chunker(msg):
            encmsg = msg.encode()
            chunks = b"\n#%i\n%b\n##\n" % (len(encmsg), encmsg)
            return chunks
        self._test_run_send_py3(NetconfBase.BASE_11, chunker)

    @patch('ncclient.transport.ssh.SSHSession.close')
    @patch('paramiko.channel.Channel.send_ready')
    @patch('paramiko.channel.Channel.send')
    @patch('selectors.DefaultSelector.select')
    @patch('ncclient.transport.ssh.Session._dispatch_error')
    def _test_run_send_py3(self, base, chunker, mock_error, mock_selector,
                           mock_send, mock_ready, mock_close):
        mock_selector.return_value = False
        mock_ready.return_value = True
        mock_send.return_value = -1
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._channel = paramiko.Channel("c100")
        msg = "naïve garçon"
        obj._connected = True
        obj._base = base
        obj.send(msg)
        obj.run()
        self.assertEqual(mock_send.call_args_list[0][0][0], chunker(msg))
        self.assertTrue(
            isinstance(
                mock_error.call_args_list[0][0][0],
                SessionCloseError))

    @unittest.skip("test currently non-functional")
    @patch('ncclient.transport.ssh.SSHSession.close')
    @patch('paramiko.channel.Channel.send_ready')
    @patch('paramiko.channel.Channel.send')
    @patch('selectors2.DefaultSelector')
    @patch('ncclient.transport.ssh.Session._dispatch_error')
    def test_run_send_py2(self, mock_error, mock_selector, mock_send, mock_ready, mock_close):
        mock_selector.select.return_value = False
        mock_ready.return_value = True
        mock_send.return_value = -1
        device_handler = JunosDeviceHandler({'name': 'junos'})
        obj = SSHSession(device_handler)
        obj._channel = paramiko.Channel("c100")
        obj._q.put(("rpc", NetconfBase.BASE_10))
        obj.run()
        self.assertEqual(mock_send.call_args_list[0][0][0], "rpc]]>]]>")
        self.assertTrue(
            isinstance(
                mock_error.call_args_list[0][0][0],
                SessionCloseError))


class TestSSHSuppliedChannel(unittest.TestCase):
    """#665: NETCONF over a channel the caller already opened on its own transport."""

    DEADLINE = 60

    def test_netconf_over_supplied_channel(self):
        from ncclient import manager

        server_script = os.path.join(os.path.dirname(__file__), "libssh_netconf_server.py")
        server = subprocess.Popen([sys.executable, server_script], stdout=subprocess.PIPE)
        self.addCleanup(server.wait, 10)
        self.addCleanup(server.kill)
        port = int(server.stdout.readline())

        result = {}

        def client():
            transport = paramiko.Transport(("127.0.0.1", port))
            try:
                transport.start_client(timeout=30)
                transport.auth_password("user", "password")
                channel = transport.open_session()
                channel.invoke_subsystem("netconf")
                with patch.object(transport, "close", wraps=transport.close) as spy:
                    m = manager.connect(host="127.0.0.1", channel=channel, timeout=30)
                    result["ok"] = m.discard_changes().ok
                    m.close_session()
                    result["transport_closed_by_ncclient"] = spy.called
                result["channel_closed"] = channel.closed
                m._session.join(10)
                result["thread_alive"] = m._session.is_alive()
            except Exception as e:  # reported below
                result["error"] = e
            finally:
                transport.close()

        worker = threading.Thread(target=client, daemon=True)
        worker.start()
        worker.join(self.DEADLINE)
        self.assertFalse(worker.is_alive(), "client hung on a supplied channel")
        self.assertNotIn("error", result, result.get("error"))
        self.assertTrue(result["ok"])
        self.assertFalse(result["transport_closed_by_ncclient"])
        self.assertTrue(result["channel_closed"])
        self.assertFalse(result["thread_alive"])
