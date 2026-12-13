"""Fake target + mocked service manager. No privileged writes or live services."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('install90',Path(__file__).resolve().parents[1]/'install.py')
i = importlib.util.module_from_spec(spec)
spec.loader.exec_module(i)
identity = i.identity


def put(path,data,mode=0o644):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(data)
    path.chmod(mode)


def arm():
    raw = bytearray(52)
    raw[:7]=b'\x7fELF\x01\x01\x01'
    raw[16:20]=b'\x03\x00\x28\x00'
    raw[36:40]=b'\x00\x04\x00\x05'
    return bytes(raw)+b'\0PI3UI-V091-CONNECT\0first home frame sent'


class Upgrade(unittest.TestCase):
    def mock(self,key,*args,**kwargs):
        return self.enterContext(patch.object(i,key,*args,**kwargs))

    def setUp(self):
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        self.home = Path(tempdir.name).resolve()
        self.log = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        for key,sub in dict(SOURCE='source', APP='ui/pi-ui', CORE='ai/core.py',
                            PROGRAM='opt/pi-connect/current', ETC='etc/pi-connect',
                            NET='lib/pi-connect-net', DATA='lib/pi-connect', BACKUPS='backups',
                            UNIT_FILE='system/pi-connect.service').items():
            path = self.home/sub
            path.parent.mkdir(exist_ok=True,parents=True)
            self.mock(key,path)
        i.BACKUPS.mkdir()
        i.SOURCE.mkdir()
        self.mock('ROOT',os.geteuid())
        self.mock('directory', side_effect=lambda p:i.require(
            p.resolve(strict=True)==p and p.is_relative_to(self.home) and p.is_dir(),'Bad path'))
        self.enterContext(patch.object(i.pwd,'getpwnam',return_value=SimpleNamespace(
            pw_uid=os.geteuid(),pw_gid=os.getegid())))
        self.old = (b'old-ui',b'old-ai')
        put(i.APP,self.old[0],0o755)
        put(i.CORE,self.old[1])
        self.mock('V083',i.digest(self.old[0]))
        self.mock('OLD_CORE',i.digest(self.old[1]))
        self.mock('NEW_CORE',i.digest(b'# new-ai'))
        self.release={key:b'# '+key.encode() for key in
                      i.FILES|{'install.py','pi3ui/SHA256SUMS',i.SERVICE}}
        self.release[i.CONTEXT]=b'# new-ai'
        for key,raw in self.release.items():
            put(i.SOURCE/key,raw)
        self.manifest = ''.join(i.digest(raw)+'  '+key+'\n' for key,raw in self.release.items()).encode()
        put(i.SOURCE/'SHA256SUMS',self.manifest)
        put(i.SOURCE/i.NATIVE,arm(),0o755)
        self.args=(i.digest(self.manifest),i.digest(arm()))
        self.preflight = self.mock('preflight',return_value={'config':1})
        self.mock('protected',return_value={'config':1})
        self.mock('ready',side_effect=lambda svc:svc)
        self.mock('state',return_value=dict(LoadState='loaded',FragmentPath=str(i.UNIT_FILE)))
        self.op = self.mock('operation')
        self.run = self.mock('run',return_value='not-found')
        self.mock('connect_ready',return_value=i.SERVICE)
        self.ai = self.mock('restart_ai',return_value=i.AI)
        self.ui = self.mock('restart_ui',return_value=i.UI)
        self.tls = self.mock('identity')

    def apply(self):
        i.upgrade('apply',*self.args)
        return next(i.BACKUPS.iterdir())

    def test_plan_performs_no_writes(self):
        i.upgrade('plan',*self.args)
        self.assertIn('PLAN 09.1',self.log.getvalue())
        self.assertEqual(i.main_files(),self.old)
        self.assertFalse(any(i.BACKUPS.iterdir()))
        self.assertFalse(i.ETC.exists())
        self.op.assert_not_called()
        self.tls.assert_called_once_with()

    def test_application_and_repeatable_rollback(self):
        folder=self.apply()
        self.assertIn('VERIFIED 09.1',self.log.getvalue())
        self.assertIn('BACKUP='+str(folder),self.log.getvalue())
        self.assertEqual(i.main_files(),(arm(),b'# new-ai'))
        self.assertEqual(i.recover(folder)[:2],self.old)
        for name in i.FILES:
            self.assertEqual(i.read(i.PROGRAM/name,0o644),self.release[name])
        self.op.assert_any_call('enable','--now',i.SERVICE)
        for path,mode in ((i.ETC,0o755),(i.PROGRAM,0o755),(i.NET,0o700),(i.DATA,0o700)):
            self.assertEqual(path.stat().st_mode & 0o777,mode)
        put(i.DATA/'db',b'keep')
        put(i.ETC/'server.crt',b'keep')
        i.rollback(folder)
        i.rollback(folder)
        self.assertEqual(i.main_files(),self.old)
        self.assertFalse(i.PROGRAM.exists())
        self.assertFalse(i.UNIT_FILE.exists())
        self.assertTrue((i.DATA/'db').exists())
        self.assertTrue((i.ETC/'server.crt').exists())
        for call in self.op.call_args_list:
            self.assertFalse(set(call.args).intersection(i.GUARDED))

    def test_ui_failure_automatically_restores(self):
        self.ui.side_effect=[i.Refused('test failure'),i.UI]
        with self.assertRaisesRegex(i.Refused,'08.3 restored'):
            self.apply()
        self.assertEqual(i.main_files(),self.old)
        self.assertFalse(i.UNIT_FILE.exists())
        self.assertFalse(i.PROGRAM.exists())
        self.assertEqual(self.ai.call_count,2)
        self.assertEqual(self.ui.call_count,2)

    def test_failure_before_ui(self):
        self.ai.side_effect=[i.Refused('test failure'),i.AI]
        with self.assertRaisesRegex(i.Refused,'08.3 restored'):
            self.apply()
        self.assertEqual(i.main_files(),self.old)
        self.ui.assert_not_called()

    def test_postcondition_restores(self):
        with patch.object(i,'protected',return_value={'config':2}):
            self.assertRaisesRegex(i.Refused,'08.3 restored',self.apply)
        self.assertEqual(i.main_files(),self.old)

    def test_backup_change_refused(self):
        folder = self.apply()
        put(folder/'pi-ui',b'changed',0o600)
        self.assertRaises(i.Refused,i.rollback,folder)
        self.assertEqual(i.APP.read_bytes(),arm())

    def test_foreign_install_refused(self):
        i.PROGRAM.mkdir(parents=True)
        self.assertRaises(i.Refused,self.apply)
        i.PROGRAM.rmdir()
        put(i.APP,b'other',0o755)
        self.assertRaises(i.Refused,self.apply)
        self.assertFalse(any(i.BACKUPS.iterdir()))

    def test_changed_target_after_install_refused(self):
        folder = self.apply()
        put(i.PROGRAM/'server.py',b'changed')
        self.assertRaises(i.Refused,i.rollback,folder)
        self.assertEqual(i.APP.read_bytes(),arm())

    def test_bad_pins_elf_and_changes(self):
        self.assertRaises(i.Refused,i.stage,'0'*64,self.args[1])
        self.assertRaises(i.Refused,i.stage,self.args[0],'0'*64)
        for data in (arm()[3:],arm().replace(b'091',b'084'),arm().replace(b'091',b'090'),
                     arm()+b'PI3UI-V090-CONNECT\0',arm().replace(b'PI3UI',b'OLD-PI3UI'),arm()+b'PI3UI-V083-AI\0'):
            put(i.SOURCE/i.NATIVE,data,0o755)
            self.assertRaises(i.Refused,i.stage,self.args[0],i.digest(data))
        put(i.SOURCE/i.NATIVE,arm(),0o755)
        put(i.SOURCE/'observe.py',b'changed')
        self.assertRaises(i.Refused,i.stage,*self.args)

    def test_manifest_path_guard(self):
        for extra in (b'../server.py',b'/file',b'install.py',b'server.py',b'pi3ui/bin/pi-ui-native'):
            altered = self.manifest + b'0'*64 + b'  '+extra+b'\n'
            put(i.SOURCE/'SHA256SUMS',altered)
            self.assertRaises(i.Refused,i.stage,i.digest(altered),self.args[1])

    def test_symlink_and_permissions(self):
        path = i.SOURCE/'observe.py'
        path.chmod(0o666)
        self.assertRaises(i.Refused,i.stage,*self.args)
        path.rename(self.home/'other')
        path.symlink_to(self.home/'other')
        self.assertRaises(i.Refused,i.stage,*self.args)

    def test_baseline_changes_after_backup(self):
        self.preflight.side_effect=[{'config':1},{'config':2}]
        self.assertRaises(i.Refused,self.apply)
        self.assertTrue(any(i.BACKUPS.iterdir()))
        self.assertEqual(i.main_files(),self.old)
        self.op.assert_not_called()

    def test_identity_created_only_once(self):
        i.ETC.mkdir(mode=0o755)
        def fake_openssl(_cmd, op, *args, **kw):
            if op == 'req':
                self.assertTrue(any(x.startswith('subjectAltName=DNS:') for x in args))
                put(Path(args[args.index('-out')+1]), b'certificate')
                put(Path(args[args.index('-keyout')+1]), b'fixture', 0o600)
        self.run.side_effect = fake_openssl
        with patch.object(i.ssl,'SSLContext') as ctx:
            identity(False)
            self.run.assert_not_called()
            identity(True)
            identity(True)
            generated = [x for x in self.run.call_args_list if x.args[1]=='req']
            self.assertEqual(len(generated),1)
            self.assertEqual(ctx.return_value.load_cert_chain.call_count,2)
            self.assertEqual(i.read(i.ETC/'server.crt',0o644),b'certificate')
            self.assertEqual(i.read(i.ETC/'server.key',0o600),b'fixture')
            (i.ETC/'server.key').chmod(0o644)
            self.assertRaises(i.Refused,identity,True)

    def test_missing_half_of_identity_never_rotates(self):
        put(i.ETC/'server.key',b'fixture',0o600)
        self.assertRaises(FileNotFoundError,identity,True)
        self.run.assert_not_called()
        self.assertEqual(i.read(i.ETC/'server.key',0o600),b'fixture')


if __name__ == '__main__':
    unittest.main()

