"""Temporary sandbox and fake service state for the independent AI updater."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('context084', Path(__file__).with_name('add-084-context.py'))
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)
u, v, w = a.ui, a.v, a.w


def write(path, data, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(mode)


class Install(unittest.TestCase):
    def stub(self, module, name, value):
        p = patch.object(module, name, value)
        p.start()
        self.addCleanup(p.stop)

    def setUp(self):
        output = contextlib.redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = base = Path(temp.name).resolve()
        self.stub(v, 'OWNER', os.geteuid())
        self.stub(v, 'STAGE', base / 'stage')
        self.stub(v, 'APP', base / 'app/pi-ui')
        self.stub(v, 'SERVICE', base / 'etc/pi3media.service')
        self.stub(v, 'BACKUPS', base / 'backups')
        self.stub(u, 'AI_DIR', base / 'app/ai')
        self.stub(v, 'run', lambda *args, **kwargs: self.fail('Tried external command'))
        self.stub(a.time, 'sleep', lambda n: None)
        self.stub(u, 'running_ui', lambda: self.ui_id)
        self.stub(u, 'check_binary', lambda data, new: self.assertTrue(new and data == b'UI084'))
        self.ui_id = 'stable-ui'
        self.generation = 10
        self.active = True
        self.restarts = 0
        self.fault = None
        self.stub(w, 'definition', self.definition)
        self.stub(w, 'ctl', self.restart)
        self.stub(u, 'ai_snapshot', self.snapshot)
        self.core = u.AI_DIR / 'core.py'
        self.backup = v.BACKUPS / 'pi3ai-core-v083.py.bak'
        self.marker = v.BACKUPS / 'pi3ai-core-v084.pending'
        v.BACKUPS.mkdir(mode=0o700)
        write(v.APP, b'UI084', 0o755)
        self.old = b'# pristine 08.3\n'
        self.new = b'# context 08.4\n'
        self.stub(a, 'PREVIOUS', v.digest(self.old))
        self.stub(a, 'CURRENT', v.digest(self.new))
        self.stub(a, 'PENDING', b'pending\n')
        write(self.core, self.old)
        pins = {'core.py': a.PREVIOUS}
        for name in ('provider.py', 'service.py', 'skills.py', u.AI):
            data = name.encode()
            write((v.SERVICE.parent if name == u.AI else u.AI_DIR) / name, data)
            pins[name] = v.digest(data)
        self.stub(u, 'AI_PINS', pins)
        manifest = b''
        for key in ('tools/add-084-context.py', 'tools/update-pi08.py', 'tools/update-pi06.py',
                    'tools/update-pi04.py', 'ai/core.py'):
            data = self.new if key == 'ai/core.py' else key.encode()
            write(v.STAGE / key, data)
            manifest += (v.digest(data) + '  ' + key + '\n').encode()
        write(v.STAGE / 'SHA256SUMS', manifest)
        self.manifest = v.digest(manifest)
        self.pin = v.digest(b'UI084')

    def definition(self, unit):
        self.assertEqual(unit, 'pi3ai.service')
        return dict(InvocationID=f'{self.generation:032x}', UnitFileState='enabled',
                    MainPID=str(self.generation), ActiveState='active' if self.active else 'failed',
                    SubState='running' if self.active else 'failed')

    def snapshot(self):
        if not self.active:
            raise a.Refused('not active')
        st = self.definition(u.AI)
        return st['InvocationID'], st['MainPID'], '0'

    def restart(self, verb, unit):
        self.assertEqual((verb, unit), ('restart', 'pi3ai.service'))
        self.restarts += 1
        if self.fault == 'timeout' and self.restarts == 1:
            self.active = False
            return
        if self.fault == 'stale-id' and self.restarts == 1:
            return
        if self.fault == 'command' and self.restarts == 1:
            raise OSError
        if self.fault == 'tamper':
            write(self.core, b'other file')
            raise OSError
        self.generation += 1
        self.active = True

    def update(self, action='apply'):
        a.update(action, self.pin, self.manifest)

    def test_plan_apply_noop_restore(self):
        self.update('plan')
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.old, self.core.read_bytes())
        self.update()
        self.assertEqual(self.new, self.core.read_bytes())
        self.assertEqual(self.old, self.backup.read_bytes())
        self.assertEqual(self.backup.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.core.stat().st_mode & 0o777, 0o644)
        self.update()
        self.assertEqual(self.restarts, 1)
        self.update('rollback')
        self.update('rollback')
        self.assertEqual(self.old, self.core.read_bytes())
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.restarts, 2)

    def test_unknown_old_or_service_hash(self):
        write(self.core,b'# unverified')
        with self.assertRaises(a.Refused):
            self.update()
        write(self.core,self.old)
        write(u.AI_DIR/'provider.py',b'changed')
        with self.assertRaises(a.Refused):
            self.update()
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.restarts, 0)

    def test_pin_and_manifest(self):
        with self.assertRaises(a.Refused):
            a.update('apply', 'a'*64, self.manifest)
        with self.assertRaises(a.Refused):
            a.update('apply', self.pin, 'b'*64)
        write(v.STAGE / 'ai/core.py',b'changed')
        with self.assertRaises(a.Refused):
            self.update()
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.restarts, 0)

    def test_no_symlink_or_bad_backup(self):
        self.backup.symlink_to(self.core)
        with self.assertRaises(a.Refused):
            self.update()
        self.backup.unlink()
        write(self.backup,b'other',0o600)
        with self.assertRaises(a.Refused):
            self.update()
        self.assertEqual(self.core.read_bytes(),self.old)
        self.assertEqual(self.restarts, 0)

    def test_service_failure_restores_old(self):
        for fault in ('command', 'timeout', 'stale-id'):
            self.restarts, self.fault = 0, fault
            with self.assertRaisesRegex(a.Refused, 'Restored AI'):
                self.update()
            self.assertEqual(self.restarts,2)
            self.assertTrue(self.active)
            self.assertFalse(self.marker.exists())
            self.assertEqual(self.core.read_bytes(),self.old)

    def test_recovery_does_not_clobber_unknown_change(self):
        self.fault='tamper'
        with self.assertRaisesRegex(a.Refused, 'recovery needs verification'):
            self.update()
        self.assertEqual(self.core.read_bytes(),b'other file')
        self.assertTrue(self.marker.exists())
        self.assertEqual(self.backup.read_bytes(),self.old)

    def test_restart_after_interrupted_write(self):
        write(self.backup,self.old,0o600)
        write(self.core,self.new)
        write(self.marker,a.PENDING,0o600)
        self.update()
        self.assertEqual(self.restarts,1)
        self.assertFalse(self.marker.exists())

    def test_rollback_with_failed_service(self):
        self.update()
        self.active=False
        self.update('rollback')
        self.assertTrue(self.active)
        self.assertEqual(self.core.read_bytes(),self.old)
        self.assertEqual(self.restarts,2)


if __name__ == '__main__':
    unittest.main()
