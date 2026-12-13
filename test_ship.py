"""Host-only tests against the exact R3 UI. Services and the whole target tree are replaced by fakes."""
import sys,tempfile,os,shutil,unittest,platform,zipfile,hashlib
from pathlib import Path
from unittest.mock import patch,Mock
from contextlib import ExitStack
if platform.machine()!='x86_64' or platform.system()!='Linux':raise SystemExit('Development host only')
ROOT=Path(__file__).resolve().parent
Z=ROOT/'dist/PI3-09.1-R4.zip'
OLD=Path(os.environ.get('PI3_R3_ZIP',ROOT.parent/'r3/dist/PI3-09.1-R3.zip'))
assert hashlib.sha256(OLD.read_bytes()).hexdigest()=='43a613c298c345ddaea0e52250aea3ab57df547c53cf96a788c6e479a05dc6b7'
with zipfile.ZipFile(OLD) as z:
 ORIGINAL={k[5:]:z.read(k) for k in z.namelist() if k.startswith('data/')}
 PREVIOUS=ORIGINAL['pi3ui/bin/pi-ui-native']
sys.path.insert(0,str(Z if Z.exists() else ROOT/'pack'))
# Never import the real package manager, even before a test fixture is created.
with patch.dict(sys.modules,{'unweb':Mock()}):import ship as s
if not Z.exists():
 NATIVE=ROOT/'pi-ui-gnu'
 assert NATIVE.is_file() and hashlib.sha256(NATIVE.read_bytes()).hexdigest()!=s.PRIOR
 print('Testing host-built UI before packaging',hashlib.sha256(NATIVE.read_bytes()).hexdigest(),flush=True)
else:
 assert s.RELEASE=='09.1-R4' and set(s.PINS)=={'android-unsigned.apk','connect/api.py','install.py','verify_local.py','observe.py','pi3ui/bin/pi-ui-native'}
 print('Using R4 ZIP',hashlib.sha256(Z.read_bytes()).hexdigest(),flush=True)

class Deploy(unittest.TestCase):
 def setUp(self):
    self.stack=ExitStack();self.addCleanup(self.stack.close)
    root=Path(self.stack.enter_context(tempfile.TemporaryDirectory())).resolve()
    def change(name,val):self.stack.enter_context(patch.object(s,name,val))
    for name,rel in [('BASE','pc91r4'),('TX','pc91r4/transaction.json'),('OUT','pc91r4/result.json'),
                     ('WEB','opt/pi3browse'),('SOCK','run/pi3browse.sock')]:change(name,root/rel)
    s.BASE.mkdir()
    self.oldtx=root/'pc91r3/transaction.json'
    self.oldtx.parent.mkdir()
    s.save(self.oldtx,dict(state='VERIFIED',pin=s.PRIOR,api=s.R3[s.API]))
    stage=root/'stage'
    if Z.exists():s.extract(Z,stage)
    else:
        stage.mkdir()
        shutil.copyfile(ROOT/'p91/install.py',stage/'install.py')
        dest=stage/'pi3ui/bin/pi-ui-native'
        dest.parent.mkdir(parents=True)
        shutil.copyfile(NATIVE,dest)
        change('UI_PIN',hashlib.sha256(dest.read_bytes()).hexdigest())
        api=stage/s.API
        api.parent.mkdir()
        payload=(ROOT/'p91'/s.API).read_bytes()
        if payload==ORIGINAL[s.API]:payload=b'# Host simulation of R4 API\n'
        api.write_bytes(payload);api.chmod(0o600)
        change('PINS',{s.API:hashlib.sha256(api.read_bytes()).hexdigest(),'pi3ui/bin/pi-ui-native':s.UI_PIN})
    self.i=i=s.mod('isolated',stage/'install.py')
    i.ROOT=os.geteuid()
    for k in ('APP','PROGRAM','CORE','UNIT_FILE'):
        setattr(i,k,root/str(getattr(i,k)).lstrip('/'))
    for name,p in (*s.targets(i).items(),(i.SERVICE,i.UNIT_FILE),(i.CONTEXT,i.CORE),
                   *((k,i.PROGRAM/k) for k in ('connect/state.py','connect/tft.py','server.py'))):
        p.parent.mkdir(parents=True,exist_ok=True)
        if name in ORIGINAL:p.write_bytes(ORIGINAL[name])
        else:shutil.copyfile(ROOT/'p91'/name,p)
        p.chmod(0o755 if p==i.APP else 0o644)
    change('space',Mock(return_value=512));change('supply',Mock(return_value='ok'));change('idle',Mock())
    change('dependency_check',Mock())
    change('counters',Mock(side_effect=lambda i:dict(saved=1,view_only_saved=1,temporary=1,unfinished_jobs=0)))
    change('stable',Mock(return_value=401));change('web_ready',Mock())
    i.run=Mock(return_value='not-found')
    for k in ('layout','identity','directory','operation','connect_ready','restart_ui'):setattr(i,k,Mock())
    i.protected=Mock(return_value={'tunnel':'same'})
    self.api_id='r3'
    i.ready=lambda k:self.api_id if k==i.SERVICE else 'stable'
    change('unweb',Mock())
    self.web=s.unweb
    def backup(i,base):
        self.assertFalse(s.TX.exists())
        for name,path in s.targets(i).items():
            if name==i.NATIVE:continue
            (base/path.name).write_bytes(path.read_bytes())
    def remove(i,base):
        self.assertEqual(s.load(s.TX)['state'],'PENDING')
        for name,path in s.targets(i).items():
            if name==i.NATIVE:continue
            if name==s.API:i.atomic(path,i.read(i.SOURCE/s.API),0o644)
            else:path.unlink()
        self.api_id='r4'
    def restore(i,base):
        for name,path in s.targets(i).items():
            if name!=i.NATIVE:i.atomic(path,(base/path.name).read_bytes(),0o644)
        self.api_id='r3'
    def purge(i,base):
        self.assertEqual(s.load(s.TX)['state'],'VERIFIED')
        s.snapshot(i,True)
        self.assertTrue(i.restart_ui.called)
        return {'browser_result':'PURGED'}
    self.web.backup.side_effect=backup
    self.web.remove.side_effect=remove
    self.web.restore.side_effect=restore
    self.web.purge.side_effect=purge
    i.preflight=lambda:{'tunnel':'same',i.UI:'old',i.AI:'stable',i.LIGHT:'stable'}
    i.state=lambda u:dict(ActiveState='active',UnitFileState='enabled',InvocationID='id')
    self.log=[]
 def capture(self,code,result,**d):
    self.log.append(dict(code=code,result=result,**d));return code
 def deploy(self,mode='install'):return s.transaction(self.i,None,mode,self.capture)
 def unchanged(self):
    self.assertFalse(s.TX.exists());self.i.operation.assert_not_called()
    self.i.restart_ui.assert_not_called();self.assertEqual(self.i.APP.read_bytes(),PREVIOUS)
 def test_install_repeat_rollback(self):
    snap={p:p.stat().st_ino for p in (self.i.PROGRAM/'connect/state.py',self.i.CORE,self.i.UNIT_FILE)}
    self.assertEqual(self.deploy(),0);self.assertEqual(self.log[-1]['result'],'VERIFIED')
    self.assertEqual(self.log[-1]['devices'],self.log[-1]['devices_before'])
    self.assertTrue(self.log[-1]['connect_restarted']);self.assertEqual(s.backup(self.i),PREVIOUS)
    s.snapshot(self.i,True);self.assertFalse(self.log[-1]['browser_socket'])
    self.assertEqual(self.log[-1]['browser_result'],'PURGED')
    self.web.purge.assert_called_once()
    self.assertEqual(self.deploy(),0);self.assertEqual(self.log[-1]['result'],'ALREADY_VERIFIED')
    self.i.restart_ui.assert_called_once();self.i.operation.assert_not_called()
    self.assertEqual(self.deploy('rollback'),3);s.snapshot(self.i,False)
    self.assertEqual(self.deploy(),3);self.assertEqual(self.log[-1]['result'],'RESTORED_R3')
    self.assertTrue(all(p.stat().st_ino==ino for p,ino in snap.items()))
    self.assertFalse(self.log[-1]['os_packages_restored'])
    self.web.backup.assert_called_once();self.web.remove.assert_called_once()
    self.web.restore.assert_called_once();self.assertEqual(self.web.purge.call_count,2)
 def test_tft_unstable_recovery(self):
    self.i.restart_ui.side_effect=[RuntimeError(),None]
    self.assertEqual(self.deploy(),3);s.snapshot(self.i,False)
 def test_tls_fails_recovery(self):
    s.stable.side_effect=[401,ValueError(),401]
    self.assertEqual(self.deploy(),3);s.snapshot(self.i,False)
 def test_preexisting_https_failure(self):
    s.stable.side_effect=ValueError()
    with self.assertRaises(ValueError):self.deploy()
    self.unchanged()
 def test_pending_only_explicit_recovery(self):
    self.deploy();tx=s.load(s.TX);tx['state']='PENDING';s.save(s.TX,tx)
    self.assertEqual(self.deploy(),2);self.assertEqual(self.log[-1]['result'],'RECOVERY_REQUIRED')
    self.i.restart_ui.assert_called_once()
    self.assertEqual(self.deploy('rollback'),3);s.snapshot(self.i,False)
 def test_unknown_local_edit_untouched(self):
    def error(old):
        self.i.APP.write_bytes(b'local')
        raise RuntimeError()
    self.i.restart_ui.side_effect=error
    self.assertEqual(self.deploy(),2);self.assertEqual(self.log[-1]['result'],'RECOVERY_REQUIRED')
    self.assertEqual(self.i.APP.read_bytes(),b'local')
 def test_reject_missing_r3_evidence(self):
    self.oldtx.unlink()
    with self.assertRaises(s.Stop):self.deploy()
    self.unchanged()
 def test_unexpected_api(self):
    (self.i.PROGRAM/s.API).write_bytes(b'drift')
    with self.assertRaises(s.Stop):self.deploy()
    self.unchanged()
 def test_changed_tft(self):
    self.i.APP.write_bytes(b'drift')
    with self.assertRaises(s.Stop):self.deploy()
    self.assertEqual(self.i.APP.read_bytes(),b'drift');self.assertFalse(s.TX.exists())
 def test_active_jobs(self):
    s.counters.side_effect=None;s.counters.return_value={'unfinished_jobs':1}
    with self.assertRaises(s.Stop):self.deploy()
    self.unchanged()
 def test_changed_backup(self):
    self.deploy();(s.BASE/'r3-ui').write_bytes(b'damaged')
    with self.assertRaises(s.Stop):self.deploy('rollback')
    s.snapshot(self.i,True);self.assertEqual(s.load(s.TX)['state'],'VERIFIED')
 def test_browser_socket_failure(self):
    s.web_ready.side_effect=OSError('no socket')
    with self.assertRaises(OSError):self.deploy()
    self.unchanged()
 def test_changed_browser(self):
    (s.WEB/'route.py').write_bytes(b'local')
    with self.assertRaises(s.Stop):self.deploy()
    self.unchanged()
 def test_preflight_low_supply_or_disk(self):
    for fn in (s.space,s.supply):
        fn.side_effect=s.Stop('resources')
        with self.assertRaises(s.Stop):self.deploy()
        self.unchanged();fn.side_effect=None
 def test_unpaired_no_bypass(self):
    with patch.object(s,'stable',self.original):
        with self.assertRaises(s.Stop):s.stable(self.i,lambda:{'unpaired_http':200})
 def test_connect_service_not_restarted(self):
    self.i.ready=Mock(return_value='stable')
    self.assertEqual(self.deploy(),3);s.snapshot(self.i,False)
 def test_corrupt_surviving_backup_not_replaced(self):
    backup=s.BASE/'r3-ui';backup.write_bytes(b'modified');backup.chmod(0o600)
    with self.assertRaises(s.Stop):self.deploy()
    self.assertEqual(backup.read_bytes(),b'modified');self.unchanged()
 def test_preflight_web_backup_fails(self):
    self.web.backup.side_effect=ValueError('web_precheck')
    with self.assertRaises(ValueError):self.deploy()
    self.unchanged();self.web.purge.assert_not_called();self.web.remove.assert_not_called()
 def test_application_failure_before_package_purge(self):
    self.web.verify.side_effect=ValueError('web_files_changed')
    self.assertEqual(self.deploy(),3)
    self.assertEqual(self.log[-1]['reason'],'web_files_changed')
    self.web.purge.assert_not_called()
    s.snapshot(self.i,False)
 def test_purge_failure_then_retry_preserves_install(self):
    fn=self.web.purge.side_effect
    self.web.purge.side_effect=ValueError('apt_busy')
    self.assertEqual(self.deploy(),2)
    self.assertEqual(self.log[-1]['stage'],'WEB_PURGE')
    self.assertEqual(self.log[-1]['reason'],'apt_busy')
    self.assertEqual(self.log[-1]['result'],'REVIEW')
    self.assertEqual(s.load(s.TX)['state'],'VERIFIED')
    s.snapshot(self.i,True)
    self.web.purge.side_effect=fn
    self.assertEqual(self.deploy(),0)
    self.assertEqual(self.log[-1]['result'],'ALREADY_VERIFIED')
    self.i.restart_ui.assert_called_once()
    self.web.remove.assert_called_once();self.web.restore.assert_not_called()
 def test_modified_r4_api_before_retry(self):
    self.assertEqual(self.deploy(),0)
    (self.i.PROGRAM/s.API).write_bytes(b'drift')
    with self.assertRaises(s.Stop):self.deploy()
    self.assertEqual((self.i.PROGRAM/s.API).read_bytes(),b'drift')
    self.web.purge.assert_called_once()
 def test_api_drift_before_commit(self):
    original=self.web.remove.side_effect
    def drift(i,b):
        original(i,b)
        (i.PROGRAM/s.API).write_bytes(b'wrong-payload')
    self.web.remove.side_effect=drift
    self.assertEqual(self.deploy(),3)
    self.web.purge.assert_not_called()
    s.snapshot(self.i,False)
 def test_drop_temporary_keep_saved(self):
    def count(i):
        return dict(saved=1,view_only_saved=1,temporary=int(self.api_id=='r3'),unfinished_jobs=0)
    s.counters.side_effect=count
    self.assertEqual(self.deploy(),0)
    self.assertEqual(self.log[-1]['devices_before']['temporary'],1)
    self.assertEqual(self.log[-1]['devices']['temporary'],0)
 def test_saved_pairing_count_change(self):
    def count(i):
        return dict(saved=int(self.api_id=='r3'),view_only_saved=0,temporary=0,unfinished_jobs=0)
    s.counters.side_effect=count
    self.assertEqual(self.deploy(),3);self.web.purge.assert_not_called()
 def test_unweb_file_operations_integration(self):
    # Real isolated browser file transaction. Service, package and process calls are fakes.
    import importlib
    spec=importlib.util.find_spec('unweb')
    ui=importlib.util.module_from_spec(spec);spec.loader.exec_module(ui)
    i=self.i
    ui.WEB=s.WEB;ui.SOCK=s.SOCK;ui.PINS=s.PINS
    ui.cmd=Mock(side_effect=AssertionError('No external commands in host test'))
    ui.package_plan=Mock(return_value=('installed','fixture'))
    ui.no_process=Mock();ui.purge=self.web.purge
    s.unweb=ui
    def call(*args):
        if args==('restart',i.SERVICE):self.api_id='restart-'+str(i.operation.call_count)
    i.operation.side_effect=call
    i.run.return_value=''
    i.state=lambda u:dict(ActiveState='active',UnitFileState='enabled',InvocationID='id',
                          FragmentPath=str(i.UNIT_FILE.parent/(s.TEMPLATE if '@' in u else u)))
    self.assertEqual(self.deploy(),0,self.log)
    self.assertFalse(s.WEB.exists());self.assertFalse((i.PROGRAM/s.MOBILE).exists())
    self.assertEqual(self.log[-1]['browser_result'],'PURGED')
    ui.purge.assert_called_once();s.snapshot(i,True)
    self.assertEqual(self.deploy('rollback'),3,self.log)
    self.assertTrue(s.WEB.is_dir());s.snapshot(i,False)
    self.assertEqual((i.PROGRAM/s.API).read_bytes(),ORIGINAL[s.API])
    self.assertEqual((i.PROGRAM/s.MOBILE).read_bytes(),ORIGINAL[s.MOBILE])
    ui.purge.assert_called_once()
 original=staticmethod(s.stable)

if __name__=='__main__':unittest.main(verbosity=2)
