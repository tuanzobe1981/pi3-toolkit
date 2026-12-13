#!/usr/bin/env python3
"""Deployment tests. No real Pi, system units, transfer, device or network access."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('pi06', Path(__file__).with_name('update-pi06.py'))
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)
v = u.v4


class Transaction(unittest.TestCase):
    def setUp(self):
        def stub(module, key, value):
            context = patch.object(module, key, value)
            context.start()
            self.addCleanup(context.stop)
        # The simulated service and consumer share their own clock. Disk
        # latency and fsync on real SD cards must not age a synthetic P4 row.
        # Do not patch the system clock, media_idle or any production limits.
        self.clock_ms = 64000
        stub(u, 'time', SimpleNamespace(monotonic=lambda: self.clock_ms / 1000,
             sleep=lambda seconds: self.advance(round(seconds * 1000), False)))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = self.root = Path(tmp.name).resolve()
        for rel in ('app/media', 'app/voice', 'system/wants', 'settings', 'backups',
                    'stage/bin', 'stage/media', 'stage/field', 'run/pi3media', 'run/pi3voice',
                    'asound/card3/pcm0p'):
            (root / rel).mkdir(mode=0o700, parents=True)
        for obj, name, rel in ((v, 'APP', 'app/pi-ui'), (v, 'SETTINGS', 'settings/pi3ui'),
                               (v, 'STAGE', 'stage'), (v, 'STAGED', 'stage/bin/pi-ui-native'),
                               (v, 'BACKUPS', 'backups'), (v, 'MEDIA_DIR', 'app/media'),
                               (v, 'SERVICE', 'system/pi3media.service'),
                               (v, 'WANTED', 'system/wants/pi3media.service'),
                               (v, 'RUNTIME', 'run/pi3media'), (u, 'ALSA', 'asound')):
            stub(obj, name, root / rel)
        uid = os.geteuid()
        stub(v, 'OWNER', uid)
        stub(v, 'directory', lambda p: u.require(p.is_dir() and p.resolve() == p and
                                                root in p.parents, 'Unsafe directory'))
        stub(v, 'check_cal', lambda: None)
        stub(u, 'guard', lambda: 'WiFi + SSH + display')
        stub(v, 'account', lambda: uid)
        stub(u.pwd, 'getpwnam', lambda who: SimpleNamespace(pw_uid=701 if who == 'pi3field' else uid,pw_gid=701,pw_name='pi3field',
                                                          pw_shell='/usr/sbin/nologin'))
        stub(u.grp, 'getgrnam', lambda _: SimpleNamespace(gr_gid=701))
        stub(os, 'getgrouplist', lambda *_: [701])
        self.config = b'# no other edits\nPI3MEDIA_ALSA=hw:CARD=MAX98357A,DEV=0\nUNRELATED=ok\n'
        self.back = {k:('old '+k).encode() for k in u.V05_KEYS}
        self.back[u.CFG] = self.config
        for key, value in self.back.items():
            dest = u.path(key)
            dest.write_bytes(value)
            dest.chmod(0o755 if key == u.PI else 0o644)
        stub(u, 'OLD', {k:v.digest(self.back[k]) for k in u.OLD})
        stub(u, 'V05', v.digest(self.back[u.PI]))
        u.link(u.VOICE).symlink_to(u.path('voice/'+u.VOICE))
        (u.ALSA/'card3/id').write_text('Headphones\n')
        (u.ALSA/'card3/pcm0p/info').write_text('device: 0\nstream: PLAYBACK\nid: bcm2835 Headphones\n')
        self.new = bytearray(72)
        self.new[:7] = b'\x7fELF\x01\x01\x01'
        self.new[16:20] = b'\x03\x00\x28\x00'
        self.new[36:40] = b'\x00\x04\x00\x05'
        v.STAGED.write_bytes(self.new)
        v.STAGED.chmod(0o755)
        source = Path(__file__).resolve().parents[1]
        manifest = ''
        for rel in (u.LIGHT, u.ALBUM, *u.FIELD_FILES, *u.MEDIA_FILES):
            data = (source / rel).read_bytes()
            (v.STAGE / rel).write_bytes(data)
            (v.STAGE / rel).chmod(0o644)
            manifest += v.digest(data)+'  '+rel+'\n'
        (v.STAGE / 'SHA256SUMS').write_bytes(manifest.encode())
        (v.STAGE / 'SHA256SUMS').chmod(0o644)
        self.pins = (v.digest(self.new), v.digest(manifest.encode()))
        self.commands = []
        self.active = {u.VOICE,v.MEDIA,v.UNIT,v.LIGHT}
        self.ui = bytes(self.back[u.PI])
        self.secret = root/'settings/never-print-or-change'
        self.secret.write_bytes(b'mock credential')
        self.state('state', f'P4 {self.clock_ms} 0 0 0 0 0 0 0 0 300 0 1\n')
        self.state('files', 'FM1 0 0 0 0 0\n')
        self.state('state', 'A5 0 idle 0\n', u.VOICE)

        def ctl(op, name=None):
            self.commands.append((op, name))
            self.assertIn(name, (None, u.FIELD, v.MEDIA, u.VOICE))
            if op == 'stop':
                self.active.discard(name)
            elif op == 'start':
                self.assertNotEqual(name, u.VOICE)
                self.active.add(name)
            else:
                self.assertEqual((op, name), ('daemon-reload',None))

        def status(name):
            active = name in self.active
            return dict(ActiveState='active' if active else 'inactive',
                        SubState='running' if active else 'dead', InvocationID='a'*32, MainPID='124',
                        FragmentPath=str(v.SERVICE.parent/name),
                        UnitFileState='enabled' if u.link(name).is_symlink() else 'disabled',
                        LoadState='loaded', NRestarts='0', NeedDaemonReload='no')

        self.restarts = []
        def restart(_):
            self.restarts.append((self.commands[-1], u.path(u.LIGHT).read_bytes(), v.APP.read_bytes()))
            self.ui = v.APP.read_bytes()
            self.active.add(v.LIGHT)
            return 'b'*32

        def media(*_):
            self.assertIn(v.MEDIA, self.active)
            return 'c'*32

        stub(v, 'wait_media', media)
        stub(v, 'state', status)
        stub(v, 'executable', lambda *_: self.ui == v.APP.read_bytes())
        stub(v, 'restart_ui', restart)
        stub(u, 'loaded', lambda name:'loaded' if (v.SERVICE.parent/name).exists() else 'not-found')
        stub(u, 'ctl', ctl)
        stub(u, 'field_ready', lambda *_:'d'*32)
        self.light_precheck = u.light_baseline
        self.light_check = u.light_ready
        stub(u, 'light_baseline', lambda:'a'*32)
        stub(u, 'light_ready', lambda *_: None)

    def state(self, name, value, unit='pi3media.service'):
        p = u.runtime(unit)/name
        p.write_text(value)
        p.chmod(0o600)

    def advance(self, ms, live):
        # An active mock emits one heartbeat per simulated second. Only
        # change the timestamp, keeping every busy or upload flag intact.
        self.assertGreaterEqual(ms, 0)
        old = self.clock_ms
        self.clock_ms += ms
        if live and old // 1000 != self.clock_ms // 1000:
            p = v.RUNTIME / 'state'
            fields = p.read_bytes().split()
            self.assertEqual(fields[0], b'P4')
            fields[1] = str(self.clock_ms // 1000 * 1000).encode()
            p.write_bytes(b' '.join(fields) + b'\n')

    def test_p4_age_boundary(self):
        for age in (2999, 3000, 3001, -2999, -3000, -3001):
            with self.subTest(age=age):
                self.clock_ms = 64000 + age
                if abs(age) < 3000:
                    u.media_idle(os.geteuid())
                else:
                    with self.assertRaisesRegex(u.Refused, 'stale state'):
                        u.media_idle(os.geteuid())

    def test_slow_backup_live_heartbeat(self):
        backup = u.backup
        def slow(*args, **kwargs):
            result = backup(*args, **kwargs)
            self.advance(7345, True)
            self.assertEqual(self.clock_ms - int((v.RUNTIME / 'state').read_bytes().split()[1]), 345)
            return result
        with patch.object(u, 'backup', slow):
            u.update('plan', *self.pins)
            folder = self.apply()
        self.assertTrue(folder.is_dir())
        self.assertEqual(self.ui, self.new)

    def test_slow_backup_stopped_heartbeat(self):
        backup = u.backup
        before = v.APP.read_bytes()
        def slow(*args, **kwargs):
            result = backup(*args, **kwargs)
            self.advance(7345, False)
            return result
        with patch.object(u, 'backup', slow), self.assertRaisesRegex(u.Refused, 'stale state'):
            self.apply()
        self.assertEqual(v.APP.read_bytes(), before)
        self.assertFalse(self.restarts)

    def test_p4_busy_while_publishing(self):
        p = v.RUNTIME / 'state'
        for field in (6, 11):
            parts = p.read_bytes().split()
            parts[6] = parts[11] = b'0'
            parts[field] = b'1'
            p.write_bytes(b' '.join(parts) + b'\n')
            self.advance(4000, True)
            with self.assertRaisesRegex(u.Refused, 'Media, upload'):
                u.media_idle(os.geteuid())

    def tearDown(self):
        self.assertEqual(self.secret.read_bytes(), b'mock credential')
        self.assertNotIn(('start', u.VOICE), self.commands)

    def apply(self):
        u.update('apply', *self.pins)
        folder, = v.BACKUPS.iterdir()
        return folder

    def restored(self):
        self.assertEqual(u.initial(), self.back)
        self.assertFalse(u.path(u.ALBUM).exists())
        self.assertEqual(self.ui, self.back[u.PI])
        self.assertNotIn(u.VOICE, self.active)
        self.assertNotIn(u.FIELD, self.active)
        self.assertIn(v.MEDIA, self.active)
        self.assertFalse(u.link(u.VOICE).is_symlink() or u.link(u.FIELD).is_symlink())
        self.assertFalse(u.path('field').exists() or u.path('field/'+u.FIELD).exists())

    def test_plan_and_apply(self):
        u.update('plan', *self.pins)
        self.assertFalse(self.commands)
        folder = self.apply()
        self.assertEqual(u.read_backup(folder)[0], self.back)
        self.assertFalse(u.path('voice').exists() or u.link(u.VOICE).is_symlink())
        self.assertFalse(u.path('voice/'+u.VOICE).exists())
        self.assertTrue(u.link(u.FIELD).samefile(u.path('field/'+u.FIELD)))
        for key in u.RETIRED:
            self.assertFalse(u.path(key).exists())
        for key in (u.LIGHT, u.ALBUM, *u.FIELD_FILES, *u.MEDIA_FILES):
            self.assertEqual(u.path(key).read_bytes(), (v.STAGE/key).read_bytes())
        self.assertEqual(u.path('field').stat().st_mode & 0o777, 0o755)
        self.assertEqual(u.path('field/computer.py').stat().st_mode & 0o777, 0o644)
        self.assertEqual(self.ui, self.new)
        self.assertEqual(u.path(u.CFG).read_bytes(),self.config.replace(u.OLD_OUTPUT, u.NEW_OUTPUT))
        self.assertEqual(self.active, {v.UNIT, v.MEDIA, u.FIELD, v.LIGHT})
        u.update('rollback', folder=folder)
        self.restored()

    def test_plan_again_after_rollback(self):
        folder = self.apply()
        u.restore(folder)
        self.restored()
        u.update('plan', *self.pins)
        self.assertNotIn(u.VOICE, self.active)

    def test_album_already_present(self):
        u.path(u.ALBUM).write_bytes(b'outside change')
        with self.assertRaises(u.Refused):
            self.apply()
        self.assertFalse(self.commands)
        self.assertEqual(u.path(u.ALBUM).read_bytes(), b'outside change')

    def test_album_post_change(self):
        folder = self.apply()
        self.assertEqual(u.path(u.ALBUM).stat().st_mode & 0o777, 0o644)
        u.path(u.ALBUM).write_bytes(b'edited')
        mark = len(self.commands)
        with self.assertRaises(u.Refused):
            u.restore(folder)
        self.assertEqual(len(self.commands),mark)

    def test_field_helper_pin_and_mode(self):
        helper = v.STAGE / 'field' / 'cable.py'
        payload = helper.read_bytes()
        helper.write_bytes(b'# unauthorized edit')
        with self.assertRaises(u.Refused):
            self.apply()
        self.assertFalse(self.commands)
        helper.write_bytes(payload)
        folder = self.apply()
        self.assertEqual(u.path('field/cable.py').stat().st_mode & 0o777, 0o644)
        self.assertEqual(u.path('field/cable.py').read_bytes(), payload)
        u.restore(folder)
        self.restored()

    def test_pins(self):
        for a,b in (('e'*64,self.pins[1]), (self.pins[0], 'c'*64)):
            with self.assertRaises(u.Refused):
                u.update('apply',a,b)
        (v.STAGE/'field/service.py').write_bytes(b'unknown')
        with self.assertRaises(u.Refused):
            self.apply()
        self.assertFalse(self.commands)

    def test_field_idle_state(self):
        folder = u.runtime(u.FIELD)
        folder.mkdir(mode=0o700)
        self.state('state','F6 9080 idle idle 0\n',u.FIELD)
        u.service_idle(u.FIELD, os.geteuid())
        self.state('state','F6 9081 camera busy 0\n',u.FIELD)
        with self.assertRaises(u.Refused):
            u.service_idle(u.FIELD, os.geteuid())

    def test_modified_retired_app(self):
        u.path('media/catalog.py').write_bytes(b'local change')
        with self.assertRaises(u.Refused):
            self.apply()
        self.assertFalse(self.commands)

    def test_no_headphones(self):
        (u.ALSA/'card3/id').write_text('HDMI')
        with self.assertRaises(u.Refused):
            self.apply()
        self.assertFalse(self.commands)

    def test_fail_safe_busy(self):
        self.state('state',f'P4 {self.clock_ms} 0 0 0 0 0 0 0 0 0 60 0\n')
        with self.assertRaises(u.Refused):
            self.apply()
        self.state('state',f'P4 {self.clock_ms} 0 0 0 0 0 0 0 0 0 0 0\n')
        self.state('files', 'FM1 0 0 0 1 66\n')
        with self.assertRaises(u.Refused):
            self.apply()
        self.state('files', 'FM1 0 0 0 0 0\n')
        self.state('state', 'A5 100 recording 65\n', u.VOICE)
        with self.assertRaises(u.Refused):
            self.apply()
        self.assertFalse(self.commands)

    def test_bad_prior_files(self):
        u.path('voice/dsp.py').write_bytes(b'modified')
        with self.assertRaises(u.Refused):
            self.apply()
        self.assertFalse(self.commands)

    def test_bad_config(self):
        for raw in (b'PI3MEDIA_ALSA=default', self.config+self.config, b'OTHER=1'):
            with self.assertRaises(u.Refused):
                u.change_route(raw)

    def test_ipc_failure(self):
        with patch.object(u, 'field_ready', side_effect=u.Refused('field not ready')):
            with self.assertRaisesRegex(u.Refused,'V05 restored'):
                self.apply()
        self.restored()

    def test_partial_install_failure(self):
        original = v.atomic

        def install(dest, value, mode):
            if dest == u.path('field/service.py'):
                raise OSError('interrupted')
            original(dest, value, mode)
        with patch.object(v, 'atomic', side_effect=install):
            with self.assertRaisesRegex(u.Refused, 'V05 restored'):
                self.apply()
        self.assertNotIn(('stop', v.MEDIA), self.commands)
        self.restored()

    def test_media_failure(self):
        original = v.atomic

        def install(dest, value, mode):
            if dest == u.path('media/daemon.py') and value != self.back['media/daemon.py']:
                raise OSError('interrupted')
            original(dest, value, mode)
        with patch.object(v, 'atomic', side_effect=install):
            with self.assertRaisesRegex(u.Refused, 'V05 restored'):
                self.apply()
        self.restored()

    def test_light_dependency_gate(self):
        d = v.SERVICE.parent / 'pi3ui.service.d'
        d.mkdir()
        dropin = d / '10-tft-backlight.conf'
        dropin.write_bytes(b'BindsTo fixture')
        dropin.chmod(0o644)
        old = v.state
        previous = old(v.LIGHT)['InvocationID']
        def states(name):
            status = old(name)
            if name == v.UNIT:
                status['DropInPaths'] = str(dropin)
            return status
        with patch.object(v, 'state', side_effect=states), patch.object(u, 'LIGHT_DROPIN', v.digest(dropin.read_bytes())):
            with patch.object(v, 'run', return_value=''):
                self.assertEqual(self.light_precheck(),previous)
            with patch.object(v, 'run', side_effect=u.subprocess.CalledProcessError(1,'gpiod')):
                with self.assertRaisesRegex(u.Refused, 'gpiod'):
                    self.light_precheck()
        with self.assertRaisesRegex(u.Refused, 'not stable'):
            self.light_check(previous)
        self.assertFalse(self.commands)

    def test_light_unit_tampered(self):
        u.path(u.LIGHT).write_bytes(b'not the original backlight')
        with self.assertRaises(u.Refused):
            self.apply()
        self.assertFalse(self.commands)

    def test_backlight_ipc_failure(self):
        with patch.object(u, 'light_ready', side_effect=u.Refused('no backlight control')):
            with self.assertRaisesRegex(u.Refused, 'V05 restored'):
                self.apply()
        self.restored()
        self.assertEqual(self.restarts, [
            (('daemon-reload',None), (v.STAGE/u.LIGHT).read_bytes(), self.new),
            (('daemon-reload',None), self.back[u.LIGHT], self.back[u.PI])])
        self.assertNotIn(('restart',v.LIGHT), self.commands)

    def test_backlight_boot_failure(self):
        restart = v.restart_ui
        def fail_once(previous):
            if u.path(u.LIGHT).read_bytes() != self.back[u.LIGHT]:
                self.active.discard(v.LIGHT)
                raise u.Refused('dependency failed during restart')
            return restart(previous)
        with patch.object(v, 'restart_ui', side_effect=fail_once):
            with self.assertRaisesRegex(u.Refused, 'V05 restored'):
                self.apply()
        self.restored()
        self.assertIn(v.LIGHT,self.active)

    def test_ui_failure(self):
        with patch.object(v, 'restart_ui', side_effect=[u.Refused('display failed'), 'f'*32]):
            with self.assertRaisesRegex(u.Refused,'V05 restored'):
                self.apply()
        self.restored()

    def test_restore_rejects_conflicts(self):
        folder = self.apply()
        mark = len(self.commands)
        file = u.path('field/jack.py')
        file.write_bytes(b'edited separately')
        with self.assertRaises(u.Refused):
            u.restore(folder)
        self.assertEqual(file.read_bytes(),b'edited separately')
        self.assertEqual(len(self.commands),mark)

    def test_restore_corrupt_backup(self):
        folder = self.apply()
        self.assertEqual(u.read_backup(folder)[0], self.back)
        (folder/u.PI).write_bytes(b'corrupt')
        self.assertEqual((folder/u.PI).read_bytes(), b'corrupt')
        with self.assertRaisesRegex(u.Refused, 'Backup does not match V05'):
            u.restore(folder)
        self.assertEqual(self.ui, self.new)


if __name__ == '__main__':
    unittest.main()
