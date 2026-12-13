"""Synthetic files, fake mounts, and an optional rclone LOCAL backend. No host connections."""
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import storage
from storage import Store, StoreError


class FileTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.pi, self.usb, self.remote = (self.base / p for p in ('pi', 'usb', 'nas'))
        for root in (self.pi, self.usb, self.remote):
            root.mkdir()
        self.s = Store()
        self.s.PI = str(self.pi)
        self.s.RESERVE = 0
        self.name = "Chuyến đi 01 - $(test).txt"
        self.data = b'pi test' * 33940
        (self.pi / self.name).write_bytes(self.data)

    def usb_mount(self):
        real = self.s._mount
        self.s._mount = lambda side: (str(self.usb), None) if side == 'USB' else real(side)

    def fake_remote(self):
        self.s.protocol = 'SMB'
        self.s._prefix = 'pistore:'
        self.s._env = {'RCLONE_CONFIG_PISTORE_TYPE': 'local'}

    def test_list_rename_move_and_delete(self):
        self.usb_mount()
        (self.pi / 'a').mkdir()
        self.assertEqual(self.s.root('Pi'), str(self.pi))
        self.assertEqual(self.s.listing('Pi'), [('a', True, 0), (self.name, False, len(self.data))])
        self.assertEqual(self.s.copy('Pi', (self.name,), 'USB', ()), len(self.data))
        self.assertEqual((self.usb / self.name).read_bytes(), self.data)
        self.s.rename('USB', (self.name,), '-batch')
        self.s.copy('USB', ('-batch',), 'Pi', ('a',), move=True)
        self.assertFalse((self.usb / '-batch').exists())
        self.assertEqual((self.pi / 'a' / '-batch').read_bytes(), self.data)
        self.s.delete('Pi', ('a', '-batch'))
        self.assertFalse(self.s.listing('Pi', ('a',)))

    def test_disallow_traversal_and_unsafe_names(self):
        for parts in ('a', ('..',), ('/etc',), ('a:b',), ('x\\y',), ('a\nb',), ('a ',),
                      ('.hidden',), ('a／b',), ('x' * 241,), ('a',) * 49, (b'bytes',)):
            with self.subTest(parts=parts), self.assertRaises(StoreError):
                self.s.listing('Pi', parts)
        for op, args in ((self.s.delete, ('Pi', ())), (self.s.copy, ('Pi', (), 'Pi', ())),
                         (self.s.rename, ('Pi', (self.name,), 'bad:target')),
                         (self.s.listing, ('unknown', ()))):
            with self.assertRaises(StoreError):
                op(*args)
        self.assertEqual((self.pi / self.name).read_bytes(), self.data)

    def test_no_links_special_files_or_recursive_changes(self):
        (self.pi / 'folder').mkdir()
        (self.pi / 'alias').symlink_to(self.pi / 'folder')
        (self.pi / 'link').symlink_to(self.pi / self.name)
        os.mkfifo(self.pi / 'pipe')
        os.link(self.pi / self.name, self.pi / 'hard')
        self.assertEqual(self.s.listing('Pi'), [('folder', True, 0)])
        with self.assertRaises(StoreError):
            self.s.listing('Pi', ('alias',))
        for item in ('folder', 'link', 'hard', 'pipe', 'alias'):
            with self.assertRaises(StoreError):
                self.s.delete('Pi', (item,))

    def test_collision_and_no_replace_even_after_preflight(self):
        self.usb_mount()
        other = self.usb / self.name
        other.write_bytes(b'old')
        with self.assertRaises(StoreError):
            self.s.copy('Pi', (self.name,), 'USB', (), move=True)
        with patch.object(self.s, '_unused', return_value=None), self.assertRaises(StoreError):
            self.s.copy('Pi', (self.name,), 'USB', (), move=True)
        self.assertEqual(other.read_bytes(), b'old')
        self.assertEqual((self.pi / self.name).read_bytes(), self.data)
        self.assertEqual(list(self.usb.iterdir()), [other])

    def test_replaced_since_last_selection(self):
        self.usb_mount()
        self.s.listing('Pi')
        other = self.pi / 'replacement'
        other.write_bytes(b'replacement')
        other.replace(self.pi / self.name)
        with self.assertRaises(StoreError):
            self.s.delete('Pi', (self.name,))
        with self.assertRaises(StoreError):
            self.s.rename('Pi', (self.name,), 'renamed')
        with self.assertRaises(StoreError):
            self.s.copy('Pi', (self.name,), 'USB', (), move=True)
        self.assertFalse(list(self.usb.iterdir()))
        self.assertEqual((self.pi / self.name).read_bytes(), b'replacement')

    def test_no_space_and_cancel_preserve_original_and_clean_temp(self):
        self.usb_mount()
        self.s.RESERVE = 2**60
        (self.pi / 'dest').mkdir()
        with self.assertRaises(StoreError):
            self.s.copy('Pi', (self.name,), 'Pi', ('dest',), move=True)
        write = os.write

        def stop(fd, data):
            self.s.cancel()
            return write(fd, data[:5])

        with patch.object(storage.os, 'write', side_effect=stop), self.assertRaises(StoreError):
            self.s.copy('Pi', (self.name,), 'USB', (), move=True)
        self.assertEqual((self.pi / self.name).read_bytes(), self.data)
        self.assertEqual(self.s.listing('USB'), [])
        self.assertEqual(list(self.usb.iterdir()), [])

    def test_readback_mismatch_and_source_change_prevent_delete(self):
        self.usb_mount()
        digest = self.s._digest
        for mode in ('corrupt', 'changed'):
            def interfere(side, *args):
                result = digest(side, *args)
                if side == 'USB':
                    if mode == 'corrupt':
                        return b'wrong'
                    (self.pi / self.name).write_bytes(b'new')
                return result
            with patch.object(self.s, '_digest', side_effect=interfere), self.assertRaises(StoreError):
                self.s.copy('Pi', (self.name,), 'USB', (), move=True)
            self.assertTrue((self.pi / self.name).exists())
            (self.usb / self.name).unlink()

    def test_usb_and_nfs_are_real_mounts_only(self):
        fake = [(1, '/media/a', 'ext4', '/dev/sda1', '/'),
                (2, '/mnt/b', 'vfat', '/dev/sdb1', '/'),
                (3, '/media/c', 'ext4', '/dev/mmcblk0p1', '/'),
                (4, '/media/d', 'ext4', '/dev/sdd1', '/bind'),
                (5, '/mediaevil', 'vfat', '/dev/sde1', '/'),
                (6, '/srv/pi3-nfs', 'ext4', '/dev/sde1', '/')]
        with patch.object(storage, '_st_mounts', return_value=fake), \
             patch.object(storage, '_st_usb', side_effect=lambda p: p.startswith('/dev/sd')), \
             patch.object(storage.os, 'access', return_value=True):
            self.assertEqual(self.s._mount('USB'), ('/media/a', 1))
            fake.pop(0)
            with self.assertRaises(StoreError):
                self.s._mount('USB')
            self.assertEqual(self.s._mount('USB'), ('/mnt/b', 2))
            self.s.protocol = 'NFS'
            with self.assertRaises(StoreError):
                self.s._mount('Net')
            fake.append((7, '/srv/pi3-nfs', 'nfs4', 'server:/', '/'))
            self.assertEqual(self.s._mount('Net'), ('/srv/pi3-nfs', 7))
        with patch.object(storage, '_st_mounts', return_value=[]):
            with self.assertRaises(StoreError):
                self.s.connect('NFS')
            self.assertFalse(self.s.protocol)

    def test_untrusted_host_credentials_and_protocol(self):
        with patch.object(self.s, '_run') as runner:
            for kwargs in (dict(host='x/y'), dict(host='--config'), dict(host='x:443'),
                           dict(host='*.test'), dict(host='224.0.0.1'),
                           dict(host='x', port='22 -v'), dict(host='x', port=70000),
                           dict(host='x', username='x\n'), dict(host='x', password='x\x00'),
                           dict(host='x', base='../x')):
                with self.assertRaises(StoreError):
                    self.s.connect('FTP', **kwargs)
            with self.assertRaises(StoreError):
                self.s.connect('shell', 'fake.test')
            runner.assert_not_called()

    def test_protocol_config_and_sftp_host_key(self):
        with patch.object(self.s, '_run', return_value=b'FIELD_TEST\n') as call:
            for proto in ('SMB', 'FTP', 'FTPS', 'WebDAV'):
                self.s.connect(proto, 'nas.test', 'u', 'dummy', base='hồ sơ')
                self.assertEqual(call.call_args.args, (['obscure', '-'],))
                self.assertEqual(call.call_args.kwargs['secret'], b'dummy\n')
                fields = self.s._env
                self.assertNotIn('dummy', str(fields))
                self.assertEqual(fields['RCLONE_CONFIG_PISTORE_PASS'], 'FIELD_TEST')
                if proto == 'WebDAV':
                    self.assertEqual(fields['RCLONE_CONFIG_PISTORE_URL'],
                                     'https://nas.test:443/h%E1%BB%93%20s%C6%A1/')
                elif proto in ('FTP', 'FTPS'):
                    self.assertEqual(fields['RCLONE_CONFIG_PISTORE_EXPLICIT_TLS'], str(proto == 'FTPS').lower())
                    self.assertEqual(fields['RCLONE_CONFIG_PISTORE_NO_CHECK_CERTIFICATE'], 'false')
            self.s.KNOWN_HOSTS = str(self.base / 'missing')
            with self.assertRaises(StoreError):
                self.s.connect('SFTP', 'server.test', 'u', 'dummy')
            info = types.SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_size=99, st_uid=0)
            with patch.object(storage.os, 'stat', return_value=info), patch.object(storage.os, 'access', return_value=True):
                self.s.connect('SFTP', 'server.test', 'u', 'dummy')
            self.assertEqual(self.s._env['RCLONE_CONFIG_PISTORE_SHELL_TYPE'], 'none')
            self.assertEqual(self.s._env['RCLONE_CONFIG_PISTORE_KNOWN_HOSTS_FILE'], self.s.KNOWN_HOSTS)
            self.s.disconnect()
            self.assertFalse(self.s._env)

    def test_smb_listing_and_malformed_reply(self):
        self.fake_remote()
        rows = [{'Name': 'share', 'Path': 'share', 'IsDir': True, 'Size': -1}]
        with patch.object(self.s, '_run', return_value=json.dumps(rows).encode()) as call:
            self.assertEqual(self.s.listing('Net'), [('share', True, 0)])
            self.assertEqual(call.call_args.args[0][-1], 'pistore:')
            with self.assertRaises(StoreError):
                self.s.copy('Pi', (self.name,), 'Net', ())
        for reply in (b'null', b'bad', b'[{}]', json.dumps(rows * 2).encode()):
            with patch.object(self.s, '_run', return_value=reply), self.assertRaises(StoreError):
                self.s.listing('Net')

    def test_abort_timeout_output_limit_and_error_redaction(self):
        tool = self.base / 'helper'
        self.s.RCLONE = str(tool)

        def body(code):
            tool.write_text('#!/usr/bin/python3\n' + code)
            tool.chmod(0o700)

        body("import sys\nprint('dummy secret',file=sys.stderr)\nsys.exit(1)")
        with self.assertRaises(StoreError) as err:
            self.s._run([])
        self.assertNotIn('dummy', str(err.exception))
        body("print('xxxx')")
        with self.assertRaises(StoreError):
            self.s._run([], limit=2)
        body("import time\ntime.sleep(4)")
        start = time.monotonic()
        with self.assertRaises(StoreError):
            self.s._run([], timeout=0.05)
        timer = threading.Timer(0.1, self.s.cancel)
        timer.start()
        with self.assertRaises(StoreError):
            self.s._run([])
        timer.join()
        self.assertLess(time.monotonic() - start, 2)

    # The optional installed-client integration is also run by the deployer after dependency verification.
    def test_local_rclone_integration_no_network(self):
        self.fake_remote()
        self.s._prefix = 'pistore:' + str(self.remote) + '/'
        self.assertEqual(self.s.copy('Pi', (self.name,), 'Net', ()), len(self.data))
        with self.assertRaises(StoreError):
            self.s.copy('Pi', (self.name,), 'Net', (), move=True)
        self.s.rename('Net', (self.name,), '--config')
        self.assertEqual(self.s.listing('Net'), [('--config', False, len(self.data))])
        self.s.copy('Net', ('--config',), 'Pi', (), move=True)
        self.assertFalse(list(self.remote.iterdir()))
        self.assertEqual((self.pi / '--config').read_bytes(), self.data)
        (self.remote / 'empty').touch()
        self.assertEqual(self.s.copy('Net', ('empty',), 'Pi', ()), 0)
        self.assertEqual((self.pi / 'empty').read_bytes(), b'')


if __name__ == '__main__':
    if not os.access(Store.RCLONE, os.X_OK):
        print("RCLONE_NOT_INSTALLED · Local backend integration awaits client provisioning.")
        delattr(FileTest, 'test_local_rclone_integration_no_network')
    unittest.main()
