"""R4 browser removal. Run only on an unprivileged x86_64 Linux development host.

All files are in private temporary directories. Both subprocess execution
and Pi-specific service helpers are intercepted. No live package operations.
"""
from contextlib import ExitStack
import hashlib, importlib.util, json, os, platform, sys, tempfile, unittest, zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

if os.geteuid()==0 or platform.system()!='Linux' or platform.machine()!='x86_64':
    raise SystemExit('Run unprivileged on development Linux x86_64')
ROOT=Path(__file__).resolve().parent
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
basepins=module('baseline',ROOT/'pack/baseline.py')
pins=module('pins',ROOT/'pack/pins.py')
with patch.dict(sys.modules,{'baseline':basepins,'pins':pins}):
    w=module('unweb',ROOT/'pack/unweb.py')
OLD=Path(os.environ.get('PI3_R3_ZIP',ROOT.parent/'r3/dist/PI3-09.1-R3.zip'))
digest=lambda b:hashlib.sha256(b).hexdigest()
assert digest(OLD.read_bytes())=='43a613c298c345ddaea0e52250aea3ab57df547c53cf96a788c6e479a05dc6b7'
NEW=(ROOT/'p91/connect/api.py').read_bytes()
assert digest(NEW)!=w.R3[w.API]
if pins.RELEASE=='09.1-R4':assert digest(NEW)==w.PINS[w.API]
VERSION='1:156.0.8078.114-1~deb13u1+rpt1'
OLD_RESULT={'release':'09.1-R3','result':'VERIFIED','job':'aea83dd1afbc7021',
            'ui_sha256':basepins.UI_PIN,'browser':'chromium-headless-shell',
            'browser_installed':True,'browser_version':VERSION}
PACKAGE='chromium-headless-shell'
DPKG='/usr/bin/dpkg'
QUERY='/usr/bin/dpkg-query'
PLAN=(DPKG,'--no-act','--purge',PACKAGE)
PURGE=(DPKG,'--purge',PACKAGE)

class Removal(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        root=self.root=Path(self.stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        def change(name,value):self.stack.enter_context(patch.object(w,name,value))
        self.stack.enter_context(patch('subprocess.Popen',side_effect=AssertionError('external command')))
        self.stack.enter_context(patch('subprocess.run',side_effect=self.command))
        i=self.i=module('offlineinstall',ROOT/'p91/install.py')
        i.ROOT=os.geteuid()
        self.assertEqual(str(i.PROGRAM),'/opt/pi-connect/current')
        self.assertEqual(str(i.UNIT_FILE.parent),'/etc/systemd/system')
        self.assertEqual(str(w.WEB),'/opt/pi3browse')
        self.assertEqual(str(w.SOCK),'/run/pi3browse.sock')
        self.assertEqual(str(w.BIN),'/usr/lib/chromium')
        self.assertEqual(w.PKG,PACKAGE)
        for k in ('PROGRAM','UNIT_FILE','BACKUPS'):setattr(i,k,root/getattr(i,k).relative_to('/'))
        i.SOURCE=root/'stage'
        for k in ('WEB','SOCK','BIN'):change(k,root/getattr(w,k).relative_to('/'))
        change('BINS',tuple(root/p.relative_to('/') for p in w.BINS))
        self.proc=root/'proc';self.proc.mkdir()
        change('Path',lambda p:self.proc if str(p)=='/proc' else Path(p))
        change('PINS',{**w.PINS,w.API:digest(NEW)})
        self.base=i.BACKUPS/'pc91r4';self.base.mkdir(parents=True)
        self.old=i.BACKUPS/'pc91r3'/'result.json';self.write(self.old,json.dumps(OLD_RESULT).encode(),0o600)
        self.files=w.paths(i)
        self.assertEqual({str(p.relative_to(root)) for p in self.files.values()},
           {'opt/pi-connect/current/connect/api.py','opt/pi-connect/current/connect/mobile.py',
            'opt/pi3browse/route.py','opt/pi3browse/engine.py','etc/systemd/system/pi3browse.socket',
            'etc/systemd/system/pi3browse@.service'})
        with zipfile.ZipFile(OLD) as z:
            for key,p in self.files.items():
                b=z.read('data/'+key);self.assertEqual(digest(b),w.R3[key])
                self.write(p,b)
        self.write(i.SOURCE/w.API,NEW,0o600)
        self.link=i.UNIT_FILE.parent/'sockets.target.wants'/w.SOCKET
        self.link.parent.mkdir();self.enable()
        self.keep=[i.PROGRAM/'connect/state.py',i.PROGRAM/'server.py',root/'var/lib/pi-connect/events.db',
                   root/'usr/lib/chromium/chromium',i.UNIT_FILE,i.UNIT_FILE.parent/'unrelated.socket']
        for p in self.keep:self.write(p,b'keep')
        self.write(w.BINS[0],b'headless',0o755)
        self.audit=self.running=self.override=self.unit_left=''
        self.version=VERSION;self.status='installed';self.want='install'
        self.owner=PACKAGE;self.arch='armhf';self.deny_plan=self.fail_purge=self.linger=False
        self.calls=[];self.ops=[]
        i.directory=lambda p:self.assertTrue(p.is_dir() and p.resolve()==p and p.is_relative_to(root))
        i.run=self.run_unit
        i.operation=self.service
        i.state=lambda unit:dict(FragmentPath=str(i.UNIT_FILE.parent/(w.SOCKET if unit==w.SOCKET else w.TEMPLATE)),DropInPaths=self.override)
        i.connect_ready=Mock(return_value='ready')
    def tearDown(self):
        for p in self.keep:self.assertEqual(p.read_bytes(),b'keep')
        for c in self.calls:
            self.assertNotIn('autoremove',' '.join(c))
            self.assertIn(c[0],(DPKG,QUERY))
            if '--purge' in c:self.assertIn(c,(PURGE,PLAN))
    def write(self,p,data,mode=0o644):
        self.assertTrue(p.is_relative_to(self.root))
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data);p.chmod(mode)
    def enable(self):
        if not self.link.is_symlink():self.link.symlink_to(self.i.UNIT_FILE.parent/w.SOCKET)
        self.write(w.SOCK,b'socket')
    def run_unit(self,bin,cmd,*args):
        self.assertEqual(bin,'/usr/bin/systemctl')
        if cmd=='list-units':
            self.assertIn('--type=service',args)
            return 'unrelated.service loaded active running Other\n'+self.running
        if cmd=='list-unit-files':
            self.assertNotIn(w.SOCKET,args)
            return 'unrelated.socket enabled enabled\n\n'+self.unit_left
        self.fail(cmd)
    def service(self,*args):
        self.ops.append(args)
        if args==('disable','--now',w.SOCKET):
            self.link.unlink(missing_ok=True);w.SOCK.unlink(missing_ok=True)
        elif args==('enable','--now',w.SOCKET):self.enable()
        else:self.assertIn(args,[('restart',self.i.SERVICE),('daemon-reload',)])
    def command(self,args,**kw):
        self.calls.append(args)
        def out(raw='',code=0):return SimpleNamespace(stdout=raw.encode(),returncode=code)
        if args==(DPKG,'--audit'):return out(self.audit)
        if args[:2]==(QUERY,'-W'):
            self.assertEqual(args[-1],PACKAGE)
            if self.status=='absent':return out('',1)
            return out(' '.join((self.status,self.arch,self.version,self.want)))
        if args==(QUERY,'-S',str(w.BIN/w.PKG)):return out(self.owner+': '+args[2])
        if args==PLAN:return out('',int(self.deny_plan))
        if args==PURGE:
            self.assertIsNone(kw['timeout'])
            if self.fail_purge:return out('',2)
            self.status='absent'
            if not self.linger:w.BINS[0].unlink(missing_ok=True)
            return out()
        self.fail(str(args))
    def check_original(self):
        for key,p in self.files.items():self.assertEqual(self.i.digest(self.i.read(p,0o644)),w.R3[key])
        self.assertTrue(self.link.exists() and w.SOCK.exists())
    def ready(self):
        w.backup(self.i,self.base)
        for key,p in w.copies(self.i,self.base).items():self.assertEqual(digest(self.i.read(p,0o600)),w.R3[key])
        self.assertNotIn(PURGE,self.calls)
        w.remove(self.i,self.base)
        self.assertEqual((self.i.PROGRAM/w.API).read_bytes(),NEW)
        self.assertTrue(all(not x for x in w.verify(self.i,self.base).values()))
    def test_01_exact_r3_remove_purge_repeat_no_collateral(self):
        self.owner=PACKAGE+':armhf'
        self.ready()
        self.assertEqual(self.ops,[('disable','--now',w.SOCKET),('restart',self.i.SERVICE),('daemon-reload',)])
        data=w.purge(self.i,self.base)
        self.assertEqual(data['browser_result'],'PURGED')
        self.assertFalse(data['autoremove'])
        self.assertEqual(self.calls.count(PLAN),2)
        self.assertEqual(w.purge(self.i,self.base)['browser_result'],'ALREADY_ABSENT')
        self.assertEqual(self.calls.count(PURGE),1)
    def test_rollback_and_repeat(self):
        self.ready()
        for _ in range(2):
            w.restore(self.i,self.base);self.check_original()
        self.assertTrue(w.BINS[0].is_file())
        self.assertNotIn(PURGE,self.calls)
    def test_rollback_after_interrupted_restart(self):
        w.backup(self.i,self.base)
        self.i.connect_ready.side_effect=[RuntimeError(),True]
        with self.assertRaises(RuntimeError):w.remove(self.i,self.base)
        w.restore(self.i,self.base);self.check_original()
    def test_rollback_keeps_foreign_change(self):
        self.ready()
        self.write(self.files[w.API],b'other')
        with self.assertRaisesRegex(ValueError,'restore_conflict'):w.restore(self.i,self.base)
        self.assertEqual(self.files[w.API].read_bytes(),b'other')
    def test_package_absent(self):
        self.status='absent';w.BINS[0].unlink()
        self.ready();self.assertEqual(w.purge(self.i,self.base)['browser_result'],'ALREADY_ABSENT')
        self.assertNotIn(PLAN,self.calls);self.assertNotIn(PURGE,self.calls)
    def test_package_config_files(self):
        self.status='config-files';self.want='deinstall';w.BINS[0].unlink()
        self.ready();self.assertEqual(w.purge(self.i,self.base)['browser_result'],'PURGED')
    def test_deny_unknown_report(self):
        for update in ({'result':'RUNNING'},{'release':'other'},{'ui_sha256':'bad'},{'browser_installed':False},{'browser':'chromium'}):
            self.write(self.old,json.dumps({**OLD_RESULT,**update}).encode(),0o600)
            with self.assertRaisesRegex(ValueError,'unknown_install_source'):w.backup(self.i,self.base)
        self.assertFalse(self.calls or self.ops)
    def test_block_unsafe_preflight(self):
        for key,value,reason in (
          ('version','updated','package_version_changed'),('audit','not clean','dpkg_audit'),
          ('status','absent','unmanaged_chromium_binary'),('arch','x86_64','unexpected_package_state'),
          ('status','half-installed','unexpected_package_state'),('want','hold','unexpected_package_state'),
          ('owner','other','unexpected_binary_owner'),('deny_plan',True,'failed_dpkg'),
          ('running','  pi3browse@0-local.service loaded active running Browser','browser_busy'),('override','extra','unit_override')):
            with self.subTest(key=key),patch.object(self,key,value),self.assertRaisesRegex(ValueError,reason):
                w.backup(self.i,self.base)
        self.assertNotIn(PURGE,self.calls);self.assertFalse(self.ops);self.check_original()
    def test_version_changed_after_commit(self):
        self.ready();self.version='new'
        with self.assertRaisesRegex(ValueError,'package_version_changed'):w.purge(self.i,self.base)
        self.assertNotIn(PURGE,self.calls)
    def test_live_browser_or_unmanaged_file(self):
        f=self.proc/'1'/'exe';f.parent.mkdir();f.symlink_to(str(w.BINS[0])+' (deleted)')
        with self.assertRaisesRegex(ValueError,'browser_running'):w.backup(self.i,self.base)
        f.unlink();self.write(w.WEB/'extra',b'keep')
        with self.assertRaisesRegex(ValueError,'extra_files'):w.backup(self.i,self.base)
        self.assertFalse(self.ops)
    def test_modified_after_backup(self):
        w.backup(self.i,self.base)
        self.write(w.WEB/'engine.py',b'changed')
        with self.assertRaisesRegex(ValueError,'changed_engine'):w.remove(self.i,self.base)
        self.assertFalse(self.ops)
    def test_leftovers_forbid_purge(self):
        self.ready()
        for p in (self.link,w.SOCK,self.files['connect/mobile.py']):
            self.write(p,b'keep')
            with self.assertRaisesRegex(ValueError,'leftover'):w.purge(self.i,self.base)
            p.unlink()
        self.unit_left='pi3browse@.service static -'
        with self.assertRaisesRegex(ValueError,'unit_still_installed'):w.purge(self.i,self.base)
        self.assertNotIn(PURGE,self.calls)
    def test_dpkg_failure_and_retry(self):
        self.ready();self.fail_purge=True
        with self.assertRaisesRegex(ValueError,'failed_dpkg'):w.purge(self.i,self.base)
        self.assertTrue(w.BINS[0].is_file());self.fail_purge=False
        self.assertEqual(w.purge(self.i,self.base)['browser_result'],'PURGED')
    def test_lingering_executable(self):
        self.ready();self.linger=True
        with self.assertRaisesRegex(ValueError,'unmanaged_chromium_binary|purge_incomplete'):w.purge(self.i,self.base)
if __name__=='__main__':
    print('Host simulation only. Unprivileged temporary target. No systemd or package commands executed.',flush=True)
    print('R3 installation ZIP verified. API payload SHA256',digest(NEW),flush=True)
    unittest.main(verbosity=2)
