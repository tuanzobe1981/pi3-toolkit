#!/usr/bin/env python3
"""UI-only transaction tests with temporary files, simulated sockets and systemd."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('pi07', Path(__file__).with_name('update-pi07.py'))
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)
v, w = u.v4, u.v6


def write(path, data, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(mode)


class Transaction(unittest.TestCase):
    def setUp(self):
        # Suppress simulated deployment messages in the real build transcript.
        captured = contextlib.redirect_stdout(io.StringIO())
        captured.__enter__()
        self.addCleanup(captured.__exit__, None, None, None)
        def stub(module, name, value):
            context = patch.object(module, name, value)
            context.start()
            self.addCleanup(context.stop)
        # The simulated service and consumer share their own clock. Disk
        # latency and fsync on real SD cards must not age a synthetic P4 row.
        # Do not patch the system clock, media_idle or any production limits.
        self.clock_ms = 64000
        stub(w, 'time', SimpleNamespace(monotonic=lambda: self.clock_ms / 1000,
             sleep=lambda seconds: self.advance(round(seconds * 1000), False)))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = self.root = Path(tmp.name).resolve()
        for module, name, rel in (
            (v, 'APP', 'app/pi-ui'), (v, 'STAGE', 'stage'), (v, 'STAGED', 'stage/bin/pi-ui-native'),
            (v, 'BACKUPS', 'backups'), (v, 'SERVICE', 'system/pi3media.service'),
            (v, 'MARKER', 'run/pi3ui-boot-ready'), (v, 'WIFI', 'run/pi3ui-wifi'),
            (v, 'RUNTIME', 'run/pi3media'), (v, 'SETTINGS', 'etc/default/pi3ui'),
            (w, 'PREFS', 'var/lib/pi3ui/preferences'), (v, 'DATA', 'var/lib/pi3media')):
            stub(module, name, root / rel)
        uid = os.geteuid()
        stub(v, 'OWNER', uid)
        stub(v, 'directory', lambda d: u.require(root in d.parents and d.is_dir() and d.resolve() == d,
                                               'Unsafe directory'))
        stub(v, 'run', lambda *a, **kw: self.fail('External command attempted'))
        stub(v, 'account', lambda: uid)
        stub(w.pwd, 'getpwnam', lambda who: SimpleNamespace(pw_uid=uid))
        v.BACKUPS.mkdir(mode=0o700)
        write(v.SETTINGS, b'calibrated')
        stub(v, 'CAL', v.digest(v.SETTINGS.read_bytes()))
        write(w.PREFS, b'preferences', 0o600)
        self.wall = v.DATA / 'wallpaper.rgb565'
        write(self.wall, b'custom wallpaper', 0o600)
        write(v.MARKER, b'1')
        self.dropin = v.SERVICE.parent / 'pi3ui.service.d' / '10-tft-backlight.conf'
        write(self.dropin, b'backlight binding')
        stub(w, 'LIGHT_DROPIN', v.digest(self.dropin.read_bytes()))
        hdr = bytearray(52)
        hdr[:7] = b'\x7fELF\x01\x01\x01'
        hdr[16:20] = b'\x03\x00\x28\x00'
        hdr[36:40] = b'\x00\x04\x00\x05'
        self.old = (bytes(hdr) + b'first home frame sent /run/pi3field/control.sock '
                    b'/run/pi3light/control.sock /var/lib/pi3media/wallpaper.rgb565')
        self.new = self.old + b' ' + u.TAG
        stub(u, 'V06', v.digest(self.old))
        write(v.APP, self.old, 0o755)
        write(v.STAGED, self.new, 0o755)
        manifest = ''
        for key in sorted(u.REQUIRED):
            data = ('mock file ' + key).encode()
            write(v.STAGE / key, data)
            if key in u.HELPERS:
                write(w.path(key), data)
            manifest += v.digest(data) + '  ' + key + '\n'
        write(v.STAGE / 'SHA256SUMS', manifest.encode())
        self.pins = (v.digest(self.new), v.digest(manifest.encode()))
        sockets = set()
        for name in ('pi3media', 'pi3field', 'pi3light'):
            folder = root / 'run' / name
            folder.mkdir(mode=0o700)
            sockets.add(folder / 'control.sock')
        lstat = Path.lstat
        def simulated_stat(path):
            if path in sockets:
                return SimpleNamespace(st_mode=stat.S_IFSOCK | 0o600, st_uid=uid)
            return lstat(path)
        stub(Path, 'lstat', simulated_stat)
        write(v.RUNTIME / 'files', b'FM1 0 0 0 0 0\n', 0o600)
        write(v.RUNTIME / 'state', f'P4 {self.clock_ms} 0 0 0 0 0 0 0 0 50 0 0\n'.encode(), 0o600)
        write(w.runtime(w.FIELD) / 'state', b'F6 0 idle idle 0\n', 0o600)
        self.ui = self.old
        self.restarts = []
        self.fail_ui = False
        self.fail_light = False
        self.failed = False
        self.reset = []
        self.after = None

        def state(name):
            self.assertNotEqual(name, 'pi3ui-weather.timer')
            coupled = name in (v.LIGHT, v.UNIT)
            active = not (coupled and self.failed)
            identity = len(self.restarts) + 1 if coupled else 1
            if name == v.LIGHT and self.fail_light and identity == 2:
                identity = 1
            return dict(LoadState='loaded', FragmentPath=str(v.SERVICE.parent / name),
                        NeedDaemonReload='no', DropInPaths=str(self.dropin) if name == v.UNIT else '',
                        UnitFileState='enabled', NRestarts='0', InvocationID=f'{identity:032x}',
                        ActiveState='active' if active else 'failed', SubState='running', MainPID='99')

        def restart(previous):
            self.ui = v.APP.read_bytes()
            self.restarts.append(self.ui)
            if self.ui == self.new and self.fail_ui:
                self.failed = True
                raise u.Refused('TFT frame timeout')
            self.failed = False
            if self.after is not None and self.ui == self.new:
                self.after()
            return state(v.UNIT)['InvocationID']

        def ctl(action, unit):
            self.assertEqual(action, 'reset-failed')
            self.assertIn(unit, (v.LIGHT, v.UNIT))
            self.reset.append(unit)

        stub(v, 'state', state)
        stub(v, 'executable', lambda _: self.ui == v.APP.read_bytes())
        stub(v, 'restart_ui', restart)
        stub(w, 'ctl', ctl)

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
                    w.media_idle(os.geteuid())
                else:
                    with self.assertRaisesRegex(u.Refused, 'stale state'):
                        w.media_idle(os.geteuid())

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
                w.media_idle(os.geteuid())

    def tearDown(self):
        self.assertEqual(self.wall.read_bytes(), b'custom wallpaper')
        self.assertEqual(w.PREFS.read_bytes(), b'preferences')

    def apply(self):
        u.update('apply', *self.pins)
        folder, = v.BACKUPS.iterdir()
        return folder

    def untouched(self):
        self.assertFalse(self.restarts)
        self.assertFalse(list(v.BACKUPS.iterdir()))
        self.assertEqual(v.APP.read_bytes(), self.old)

    def test_plan_apply_idempotence_restore(self):
        u.update('plan', *self.pins)
        self.untouched()
        folder = self.apply()
        self.assertEqual((folder / 'pi-ui').read_bytes(), self.old)
        self.assertEqual((folder / 'pi-ui').stat().st_mode & 0o777, 0o600)
        self.assertEqual(v.APP.stat().st_mode & 0o777, 0o755)
        self.assertEqual(self.apply(), folder)
        self.assertEqual(self.restarts, [self.new])
        u.update('rollback', folder=folder)
        u.update('rollback', folder=folder)
        self.assertEqual(self.restarts, [self.new, self.old])
        self.assertEqual(v.APP.read_bytes(), self.old)
        self.assertFalse(self.reset)

    def test_pin_checks(self):
        for a, b in (('0'*64, self.pins[1]), (self.pins[0], '0'*64)):
            with self.assertRaises(u.Refused):
                u.update('apply', a, b)
        with patch.object(u, 'V06', '0'*64), self.assertRaises(u.Refused):
            self.apply()
        self.untouched()

    def test_wrong_target_release_or_abi(self):
        for binary in (self.old, b'\x00' + self.new[1:]):
            write(v.STAGED, binary, 0o755)
            with self.assertRaises(u.Refused):
                u.update('apply', v.digest(binary), self.pins[1])
        self.untouched()

    def test_source_changed_after_extraction(self):
        write(v.STAGE / 'home.h', b'changed')
        with self.assertRaisesRegex(u.Refused, 'Package mismatch'):
            self.apply()
        self.untouched()

    def test_manifest_traversal_or_duplicate(self):
        manifest = v.STAGE / 'SHA256SUMS'
        data = manifest.read_bytes()
        for key in ['../etc/default/pi3ui', '/etc/default/pi3ui', 'main.cpp']:
            candidate = data + (v.CAL + '  ' + key + '\n').encode()
            write(manifest, candidate)
            with self.assertRaisesRegex(u.Refused, 'manifest path'):
                u.update('apply', self.pins[0], v.digest(candidate))
        self.untouched()

    def test_helper_drift(self):
        write(w.path(w.ALBUM), b'other deployment')
        with self.assertRaisesRegex(u.Refused, 'V06 component'):
            self.apply()
        self.untouched()

    def test_busy_sessions(self):
        for path, data in ((w.runtime(w.FIELD) / 'state', b'F6 22 camera busy 1\n'),
                           (v.RUNTIME / 'files', b'FM1 0 0 0 1 10\n'),
                           (v.RUNTIME / 'state', b'P4 0 0 0 0 0 0 0 0 0 50 60 0\n')):
            old = path.read_bytes()
            write(path, data, 0o600)
            with self.assertRaises(u.Refused):
                self.apply()
            write(path, old, 0o600)
        for path in (v.RUNTIME / 'photo', v.RUNTIME / 'pc', v.RUNTIME / 'receive.pbm'):
            write(path, b'active', 0o600)
            with self.assertRaises(u.Refused):
                self.apply()
            path.unlink()
        self.untouched()

    def test_calibration_or_dependency_change(self):
        write(v.SETTINGS, b'new calibration')
        with self.assertRaises(u.Refused):
            self.apply()
        write(v.SETTINGS, b'calibrated')
        write(self.dropin, b'changed')
        with self.assertRaises(u.Refused):
            self.apply()
        self.untouched()

    def test_lost_backlight(self):
        self.fail_light = True
        with self.assertRaisesRegex(u.Refused, 'V06 restored'):
            self.apply()
        self.assertEqual(self.restarts, [self.new, self.old])
        self.assertEqual(v.APP.read_bytes(), self.old)

    def test_failed_display(self):
        self.fail_ui = True
        with self.assertRaisesRegex(u.Refused, 'V06 restored'):
            self.apply()
        self.assertEqual(self.reset, [v.LIGHT, v.UNIT])
        self.assertEqual(self.restarts, [self.new, self.old])
        self.assertEqual(v.APP.read_bytes(), self.old)

    def test_automatic_rollback_after_failed_postcheck(self):
        self.after = lambda: write(v.RUNTIME / 'photo', b'busy', 0o600)
        with self.assertRaisesRegex(u.Refused, 'V06 restored'):
            self.apply()
        self.assertEqual(self.ui, self.old)
        self.assertEqual(v.APP.read_bytes(), self.old)

    def test_rollback_rejects_modified_target(self):
        folder = self.apply()
        write(v.APP, b'outside change', 0o755)
        with self.assertRaisesRegex(u.Refused, 'UI changed'):
            u.restore(folder)
        self.assertEqual(v.APP.read_bytes(), b'outside change')
        self.assertEqual(self.restarts, [self.new])

    def test_rollback_rejects_corrupt_or_unsafe_backup(self):
        folder = self.apply()
        folder.chmod(0o755)
        with self.assertRaises(u.Refused):
            u.restore(folder)
        folder.chmod(0o700)
        write(folder / 'pi-ui', self.old + b'corrupt', 0o600)
        with self.assertRaises(u.Refused):
            u.restore(folder)
        self.assertEqual(v.APP.read_bytes(), self.new)
        self.assertEqual(self.restarts, [self.new])


if __name__ == '__main__':
    unittest.main()
