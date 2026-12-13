"""Offline only. No real sockets, mounts, users, processes or Samba."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import stat
import tempfile
import types
import unittest
from unittest.mock import MagicMock, Mock, patch
spec = importlib.util.spec_from_file_location('publish', Path(__file__).with_name('publish.py'))
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)

ROUTE = ('eth0', '192.168.30.5', '255.255.255.0')
UP = {'051EA8C0:01BD'}
PW = 'TEMPORARY_TEST_KEY'
ROOT = '/run/pi3-pub-synthetic'


class Publish(unittest.TestCase):
    def setUp(self):
        self.addCleanup(p.ENV.pop, 'LD_LIBRARY_PATH', None)
        p.stopping = False
        self.addCleanup(setattr, p, 'stopping', False)
        self.addCleanup(setattr, p, 'BIN', p.SYSTEM)
        for attr in ('socket.socket', 'subprocess.run', 'subprocess.Popen', 'os.killpg', 'ctypes.CDLL'):
            self.mock(getattr(p, attr.split('.')[0]), attr.split('.')[1], side_effect=AssertionError(attr))
        self.mock(p.os, 'unshare', create=True, side_effect=AssertionError('mount namespace'))

    def mock(self, module, key, **options):
        cm = patch.object(module, key, **options)
        self.addCleanup(cm.stop)
        return cm.start()

    def test_cli_only(self):
        self.mock(p.resource, 'setrlimit')
        self.mock(p.os, 'umask')
        self.mock(p.signal, 'signal')
        self.mock(p, 'closed', side_effect=[False, True] * 4)
        self.mock(p, 'publish')
        sock = self.mock(p.socket, 'socket').return_value.__enter__.return_value
        sock.family, sock.type = p.socket.AF_UNIX, p.socket.SOCK_SEQPACKET
        for argv in ([], ['x'], ['pi', 'usb'], ['usb\n[evil]']):
            p.main(argv)
        p.publish.assert_not_called()
        self.assertEqual(4, sock.send.call_count)
        for call in sock.send.call_args_list:
            packet = call.args[0].decode()
            self.assertTrue(packet.startswith('H 0 -1 0 0 1\n'))
            self.assertTrue(packet.endswith('button\tstopshare\tDừng chia sẻ'))
        sock.recv.assert_not_called()

    def test_interfaces(self):
        self.assertTrue(p.allowed(*ROUTE[1:]))
        for ip, mask in (('127.0.0.1', '24'), ('100.64.0.1', '24'), ('8.8.8.8', '24'),
                         ('10.0.0.0', '24'), ('10.0.1.255', '24'), ('172.16.0.1', '8')):
            self.assertFalse(p.allowed(ip, mask))
        self.mock(p.socket, 'socket')
        self.mock(p.socket, 'if_nameindex', return_value=[(1, 'lo'), (2, 'wlan0'), (3, 'eth0')])
        self.mock(p.os.path, 'exists', return_value=True)
        def ioctl(fd, code, request):
            self.assertTrue(request.startswith(b'eth0\0'))
            if code == 0x8913:
                return bytes(16) + p.struct.pack('H', 0x43)
            return bytes(20) + p.socket.inet_aton(ROUTE[1 if code == 0x8915 else 2])
        self.mock(p.fcntl, 'ioctl', side_effect=ioctl)
        self.assertEqual(ROUTE, p.interface())

    def test_mount_policy(self):
        self.mock(p, 'usb', side_effect=lambda source: source == '/dev/sda1')
        good = (3, '/media/drive X', '/', 'exfat', '/dev/sda1')
        self.assertEqual(p.choose('pi', ()), (p.COMMON, None))
        self.assertEqual(p.choose('usb', [good]), (good[1], 3))
        for rows in ([], [good, good], [(1, '/tmp/x', '/', 'ext4', '/dev/sda1')],
                     [(3, '/mnt/x', '/', 'nfs', '/dev/sda1')],
                     [(3, '/mnt/x', '/secret', 'ext4', '/dev/sda1')],
                     [(3, '/mnt/x', '/', 'ext4', '/dev/mmcblk0')]):
            with self.assertRaises(p.Refuse):
                p.choose('usb', rows)
        with tempfile.TemporaryDirectory() as tmp:
            os.symlink(tmp, tmp + '/fake')
            user = types.SimpleNamespace(pw_uid=os.getuid(), pw_gid=os.getgid())
            self.mock(p, 'mount_id', return_value=6)
            with self.assertRaises(OSError), p.opened(tmp + '/fake', 6, user):
                self.fail()
            with self.assertRaises(p.Refuse), p.opened(tmp, 9, user):
                self.fail()
            with p.opened(tmp, 6, user) as fd:
                self.assertTrue(stat.S_ISDIR(os.fstat(fd).st_mode))

    def test_private_mount(self):
        self.mock(p.os, 'unshare', create=True)
        self.mock(p.os, 'CLONE_NEWNS', create=True)
        self.mock(p.os, 'stat', side_effect=[Mock(st_ino=4), Mock(st_ino=5)])
        self.mock(p.os, 'statvfs', return_value=Mock(f_flag=p.os.ST_RDONLY))
        libc = self.mock(p.ctypes, 'CDLL').return_value
        libc.mount.return_value = libc.umount2.return_value = 0
        with p.pinned(72, '/fake'):
            pass
        operations = libc.mount.call_args_list
        self.assertEqual([op.args[3].value for op in operations], [0x44000, 4096, 4096 | 32 | 15])
        self.assertEqual(operations[1].args[0], b'/proc/self/fd/72')
        libc.umount2.assert_called_once_with(b'/fake', 2)

    def test_configuration(self):
        conf = p.configuration(ROOT, *ROUTE[1:])
        for item in ('interfaces = 192.168.30.5', 'hosts allow = 192.168.30.0/255.255.255.0',
                     'bind interfaces only = yes', 'hosts deny = ALL', 'smb ports = 445',
                     'map to guest = Never', 'read only = yes', 'guest ok = no',
                     'server min protocol = SMB2_02', 'server signing = mandatory',
                     'follow symlinks = no', 'wide links = no', 'valid users = pi3media',
                     'path = ' + ROOT + '/files', 'passdb backend = tdbsam:' + ROOT + '/private/passdb.tdb'):
            self.assertIn(item, conf.splitlines())
        self.assertNotIn('/etc/', conf)
        with self.assertRaises(p.Refuse):
            p.configuration(ROOT + '\nread only = no', *ROUTE[1:])

    def test_only_pipe_password_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = tmp + '/session'
            self.mock(p.tempfile, 'mkdtemp', side_effect=lambda **kw: (os.mkdir(path), path)[1])
            self.mock(p, 'configuration', return_value='[global]\n')
            def run(cmd, **opts):
                self.assertNotIn(PW, str(cmd) + str(opts['env']))
                if cmd[0] == p.BIN[1]:
                    self.assertIn('-c', cmd)
                    self.assertEqual(opts['input'], (PW + '\n').encode() * 2)
                    Path(path + '/private/passdb.tdb').touch()
                return Mock(returncode=0, stderr=b'')
            self.mock(p.subprocess, 'run', side_effect=run)
            with p.workspace() as work:
                p.setup(work, *ROUTE[1:], PW)
            self.assertFalse(os.path.exists(path))

    def test_bound_listener(self):
        self.mock(p.os, 'listdir', return_value=['5'])
        self.mock(p.os, 'readlink', return_value='socket:[310]')
        self.mock(p.os.path, 'exists', return_value=False)
        with patch('builtins.open', return_value=io.StringIO(
                'head\n 0: 051EA8C0:01BD a 0A a a a a a 310\n 1: 00000000:01BD a 0A a a a a a 311\n')):
            self.assertEqual(p.listeners(123), UP)

    def test_expiry_and_packet(self):
        sock = Mock()
        self.mock(p, 'server', return_value=contextlib.nullcontext(Mock(pid=123, poll=lambda: None)))
        self.mock(p, 'closed', return_value=False)
        self.mock(p, 'interface', return_value=ROUTE)
        self.mock(p, 'listeners', return_value=UP)
        self.mock(p.time, 'monotonic', side_effect=[0, .2, 1, 598.6])
        p.serve(sock, 'pi', 'unused', ROUTE, PW)
        sock.send.assert_called_once()
        packet = sock.send.call_args.args[0].decode()
        self.assertIn(r'\\192.168.30.5\Pi', packet)
        self.assertIn('H 0 -1 0 0 0\n', packet)
        self.assertIn(PW, packet)
        self.assertEqual(len(packet.splitlines()), 7)
        self.assertTrue(packet.endswith('button\tstopshare\tDừng chia sẻ'))

    def test_disconnect_and_wildcard(self):
        sock = Mock()
        self.mock(p, 'server', side_effect=lambda _: contextlib.nullcontext(Mock(pid=1, poll=lambda: None)))
        self.mock(p, 'closed', side_effect=[True, False, False])
        self.mock(p, 'interface', side_effect=[ROUTE, ('wlan0', *ROUTE[1:])])
        self.mock(p, 'listeners', return_value=UP | {'00000000:01BD'})
        p.serve(sock, 'usb', 'unused', ROUTE, PW)
        for _ in range(2):
            with self.assertRaises(p.Refuse):
                p.serve(sock, 'usb', 'unused', ROUTE, PW)
        sock.send.assert_not_called()

    def test_busy_port(self):
        self.mock(p, 'require_tools')
        self.mock(p, 'interface', return_value=ROUTE)
        self.mock(p, 'closed', return_value=False)
        sock = self.mock(p.socket, 'socket').return_value.__enter__.return_value
        sock.bind.side_effect = OSError()
        with self.assertRaises(p.Refuse):
            p.publish(Mock(), 'pi')
        sock.listen.assert_not_called()

    def test_worker_cleanup(self):
        process = Mock(pid=42)
        self.mock(p.subprocess, 'Popen', return_value=process)
        signaler = self.mock(p.os, 'killpg')
        with p.server('fake'):
            p.stop()
            self.assertTrue(p.closed(Mock()))
        self.assertEqual(signaler.call_args_list[0].args, (42, p.signal.SIGTERM))
        self.assertTrue(process.wait.called)


if __name__ == '__main__':
    unittest.main()
