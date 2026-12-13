"""Local handoff checks. No contact with SSH, Pi, systemd or real managed directories."""
import ast,sys,hashlib,subprocess,io,contextlib,os,shlex,tempfile,json,zipfile,unittest,fcntl
from types import SimpleNamespace as NS
from unittest.mock import patch
import platform
if platform.machine()!="x86_64" or platform.system()!="Linux":raise SystemExit("Development host only")
from pathlib import Path
HERE=Path(__file__).resolve().parent
Z=HERE/'dist/PI3-09.1-R4.zip'
sys.path.insert(0,str(Z))
import deliver
DATA=Z.read_bytes()
PIN=hashlib.sha256(DATA).hexdigest()
with zipfile.ZipFile(Z) as z:
    BOOT=next(x.value.value for x in ast.parse(z.read('__main__.py')).body if isinstance(x,ast.Assign) and x.targets[0].id=='BOOT')
class Link(unittest.TestCase):
    def set_capture(self):
        # Synthetic JSON (including mock successes) must stay out of the handoff logs.
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
    def setUp(self):
        self.set_capture()
        self.base=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root=self.base/'state'
        self.root.mkdir(mode=0o700)
        self.obs=self.root/'observe';self.obs.mkdir()
        self.j=self.root/'result.json'
        self.tx=self.root/'transaction.json'
        self.installing=False;self.measuring=False;self.stale=False;self.rc=0;self.work=0
        self.payload=self.root/('app-'+PIN+'.zip')
        self.boot=BOOT.replace("Path('/var/backups/pi3ui/pc91r4')",reprfix(self.root)).replace(
            '[root,*root.parents]','[root]').replace('s.st_uid==0','s.st_uid==os.geteuid()')
        self.addCleanup(os.umask,os.umask(0o077))
    def fake(self,a,**kw):
        if a[0]=='/usr/bin/systemctl':
            self.assertIn(a[-1],['pc91r4-deploy.service','pc91r3-deploy.service'])
            live=self.installing if a[-1]=='pc91r4-deploy.service' else self.measuring
            return NS(returncode=0 if live else 3,stdout=b'active' if live else b'inactive')
        self.assertEqual(a[0],'/usr/bin/systemd-run')
        for k in ['--wait','--collect','--service-type=exec','--unit=pc91r4-deploy.service']:self.assertIn(k,a)
        self.assertEqual(a[-6:-2],['-I','-B',str(self.payload),'_worker'])
        self.assertEqual(self.payload.read_bytes(),DATA);self.work+=1
        if not self.stale:self.j.write_text(json.dumps(dict(job=a[-1],code=self.rc,release='09.1-R4',result='VERIFIED' if self.rc==0 else 'STOP')))
        return NS(returncode=self.rc)
    def ctl(self,mode='install',data=DATA):
        out=io.StringIO()
        with patch.object(sys,'stdin',NS(buffer=io.BytesIO(data))),patch.object(sys,'argv',['-c',mode,PIN]),patch.object(subprocess,'run',side_effect=self.fake),contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as e:exec(compile(self.boot,'handoff','exec'),{})
        r=json.loads(out.getvalue());self.assertEqual(r['code'],e.exception.code)
        self.assertNotIn('AssertionError',r.get('reason',''))
        return r
    def test_complete_and_cached_delivery(self):
        self.assertEqual(self.ctl()['result'],'VERIFIED')
        self.assertEqual(self.ctl()['code'],0)
        self.assertEqual(self.payload.stat().st_mode&0o777,0o600)
    def test_incomplete(self):
        self.assertEqual(self.ctl(data=DATA[:-50])['reason'],'copy_mismatch')
        self.assertFalse(self.payload.exists());self.assertEqual(self.work,0)
    def test_interrupted_no_new_deploy(self):
        self.assertEqual(self.ctl()['result'],'VERIFIED')
        self.tx.write_text('{"state":"PENDING"}')
        self.assertEqual(self.ctl('status')['result'],'RECOVERY_REQUIRED');self.assertEqual(self.work,1)
    def test_in_use(self):
        self.installing=True
        self.assertEqual(self.ctl('status')['code'],4)
    def test_existing_deploy_defers_work(self):
        self.installing=True;self.assertEqual(self.ctl()['code'],4)
        self.installing=False;self.measuring=True;self.assertEqual(self.ctl()['reason'],'r3_busy')
        self.assertEqual(self.work,0)
    def test_verified_win_install_signs_once_and_preserves_both_results(self):
        from pins import UI_PIN,PINS
        p=NS(returncode=0,stderr=b'',stdout=json.dumps(dict(code=0,result='VERIFIED',release='09.1-R4',
            job='mock',ui_sha256=UI_PIN,api_sha256=PINS['connect/api.py'],browser_socket=False,https=401,services='VERIFIED',
            browser_result='PURGED',browser_packages=dict(package='chromium-headless-shell',dpkg_status='absent',
                browser_result='PURGED',browser_service=False,browser_socket=False,binary_present=False,web_api=False,web_files=False))).encode())
        with patch.object(deliver,'_command',return_value=['x']),patch.object(Path,'is_file',return_value=True),patch.object(deliver,'os',NS(name='nt')),patch.object(subprocess,'run',return_value=p) as ssh,patch.object(deliver,'_note'),patch.object(deliver,'_android',return_value={'apk_result':'VERIFIED','apk_sha256':'fixture'}) as sign,patch.object(deliver,'_save') as save:
            self.assertEqual(deliver.main(Z,'install'),0)
            sign.assert_called_once();ssh.assert_called_once()
            report=json.loads(save.call_args.args[1])
            self.assertEqual(report['ui_sha256'],UI_PIN)
            self.assertEqual(report['apk_sha256'],'fixture')
            self.assertEqual(report['actual_android'],'NOT_TESTED')
            self.assertEqual(deliver.main(Z,'status'),0)
            sign.assert_called_once()
            partial=json.loads(p.stdout)
            partial['browser_packages']['binary_present']=True
            p.stdout=json.dumps(partial).encode()
            self.assertEqual(deliver.main(Z,'status'),2)
            self.assertEqual(json.loads(save.call_args.args[1])['reason'],'browser_removal_not_verified')
    def test_no_missing_evidence_success(self):
        p=NS(returncode=0,stderr=b'',stdout=b'{"code":0,"result":"VERIFIED","release":"09.1-R4"}')
        with patch.object(deliver,'_command',return_value=['x']),patch.object(Path,'is_file',return_value=True),patch.object(deliver,'os',NS(name='nt')),patch.object(subprocess,'run',return_value=p),patch.object(deliver,'_note'),patch.object(deliver,'_android',return_value={}),patch.object(deliver,'_save'):
            self.assertEqual(deliver.main(Z,'install'),2)
    def test_start_holds_exclusive_lock(self):
        fd=os.open(self.root,os.O_DIRECTORY|os.O_RDONLY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.assertEqual(self.ctl()['code'],4)
            self.assertEqual(self.work,0)
        finally:os.close(fd)
    def test_old_log_not_accepted(self):
        self.stale=True
        self.j.write_text('{"job":"old","code":0,"result":"VERIFIED"}')
        self.assertEqual(self.ctl()['code'],2)
    def test_error_code(self):
        for code in (2,3,4):
            self.rc=code;self.assertEqual(self.ctl()['code'],code)
    def test_windows_receiver_checksum_and_cleanup(self):
        # Use the exact parser/quoting and receiver with only hardware identity and staging path substituted.
        with patch.object(deliver,'_ssh',return_value='ssh.exe'):
            command=deliver._command('install',PIN,len(DATA))
        self.assertIn('StrictHostKeyChecking=yes',command)
        self.assertIn('BatchMode=yes',command)
        args=shlex.split(command[-1]);self.assertEqual(args[4],deliver._RECEIVE)
        code=args[4].replace("Path('/var/tmp')",reprfix(self.base))
        a=code.index("mid = Path(");b=code.index("check(mode in",a);code=code[:a]+code[b:]
        args[4]=code
        for data,token in [(DATA,b'wrong_pi_or_abi'),(DATA[:-1],b'PI3_R4_TRANSFER'),(DATA[:-1]+bytes([DATA[-1]^1]),b'PI3_R4_SHA256')]:
            r=subprocess.run(args,input=data,capture_output=True,timeout=30)
            self.assertIn(token,r.stderr+r.stdout)
            self.assertFalse(list(self.base.glob('pi3-r4-*')))
    def test_lost_reply_does_not_start_a_second_ssh(self):
        with patch.object(deliver,'_command',return_value=['x']),patch.object(Path,'is_file',return_value=True),patch.object(deliver,'os',NS(name='nt')),patch.object(subprocess,'run',return_value=NS(returncode=255)) as m,patch.object(deliver,'_note'),patch.object(deliver,'_android',return_value={}),patch.object(deliver,'_save'):
            self.assertEqual(deliver.main(Z,'install'),2)
            self.assertEqual(m.call_count,1)
    def test_apk_retry_is_windows_only_no_ssh(self):
        for ok in (True,False):
            response={'apk_result':'VERIFIED' if ok else 'SKIPPED'}
            with patch.object(deliver,'_command') as command,patch.object(deliver,'os',NS(name='nt')),patch.object(deliver,'_android',return_value=response),patch.object(deliver,'_save'):
                self.assertEqual(deliver.main(Z,'apk'),0 if ok else 2)
                command.assert_not_called()
    def test_apk_layout_and_pins(self):
        import signapk
        with zipfile.ZipFile(Z) as z:firmware=z.read('data/android-unsigned.apk')
        self.assertEqual(len(signapk._payload(firmware,True)),32)
        self.assertEqual(signapk.OUTPUT,'PiConnect-09.1-R4.apk')
        with patch.object(signapk,'_FIXED','0'*64),self.assertRaises(signapk._Skip):signapk._payload(firmware,True)
    def test_duplicate_result_is_not_overwritten(self):
        dst=self.base/'zip'
        with patch.object(deliver,'_note'):
            n=deliver._save(dst,b'one');n2=deliver._save(dst,b'two')
            self.assertEqual((self.base/n2).read_bytes(),b'two')
            self.assertEqual((self.base/n).read_bytes(),b'one')
    def test_cached_digest_tamper(self):
        self.assertEqual(self.ctl()['code'],0);self.payload.write_bytes(b'x')
        self.assertEqual(self.ctl()['reason'],'cached_copy_changed')
def reprfix(p):return 'Path('+repr(str(p))+')'
if __name__=='__main__':unittest.main(verbosity=2)
