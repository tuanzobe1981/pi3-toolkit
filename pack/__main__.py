"""Executable zip, Python 3.9+ on Windows, system Python on the target."""
import hashlib, json, os, platform, signal, stat, struct, subprocess, sys, zipfile
from pathlib import Path
from pins import RELEASE, PINS, UI_PIN
ARCHIVE=Path(sys.argv[0]).resolve()

def fail(reason,code=2):
    print(json.dumps(dict(release=RELEASE,code=code,result='STOP' if code!=4 else 'RUNNING',reason=reason)))
    return code

def verify(z):
    expected={'data/'+name for name in PINS}
    names=[x.filename for x in z.infolist()]
    if len(set(names))!=len(names) or set(names)!=expected|{'__main__.py','pins.py','deliver.py','ship.py','baseline.py','signapk.py','unweb.py'}:
        raise ValueError('contents')
    for x in z.infolist():
        if not stat.S_ISREG(x.external_attr>>16) or x.file_size>32*1024**2 or x.flag_bits&1:
            raise ValueError('file type')
        if x.filename in expected:
            with z.open(x) as fp:
                d=hashlib.sha256()
                for b in iter(lambda:fp.read(128*1024),b''):d.update(b)
                if d.hexdigest()!=PINS[x.filename[5:]]:raise ValueError('hash')

def target():
    if sys.platform!='linux' or struct.calcsize('P')!=4 or sys.byteorder!='little':return False
    mid=Path('/etc/machine-id').read_text().strip().lower()
    return (hashlib.sha256(('pi3ui:'+mid).encode()).hexdigest()[:16]=='55f0c641ababe2b3'
        and Path('/proc/device-tree/model').read_text().rstrip('\0\n ')=='Raspberry Pi 3 Model B Plus Rev 1.3'
        and platform.freedesktop_os_release().get('VERSION_CODENAME')=='trixie'
        and subprocess.check_output(['/usr/bin/dpkg','--print-architecture']).strip()==b'armhf')

# Root accepts only verified bytes via stdin. No user-owned directory is used as root staging.
BOOT=r'''
import os,sys,hashlib,stat,tempfile,json,subprocess,fcntl,shutil,secrets
from pathlib import Path
os.umask(0o077)
root=Path('/var/backups/pi3ui/pc91r4')
def check(ok,msg):
    if not ok:raise ValueError(msg)
def report(code,result,reason):
    print(json.dumps(dict(release='09.1-R4',result=result,code=code,reason=reason)))
    sys.exit(code)
def execute():
    mode,pin=sys.argv[1:]
    for p in reversed([root,*root.parents]):
        if p==root and not p.exists():
            if mode=='status':report(2,'NOT_STARTED','no_record')
            p.mkdir(mode=0o700)
        s=p.lstat()
        check(stat.S_ISDIR(s.st_mode) and s.st_uid==0 and not s.st_mode&0o022,'unsafe_base')
    check(stat.S_IMODE(root.stat().st_mode)==0o700,'unsafe_base_mode')
    def running(unit):
        s=subprocess.run(['/usr/bin/systemctl','is-active',unit+'.service'],capture_output=True,timeout=8)
        return s.stdout.strip() in (b'active',b'activating',b'deactivating',b'reloading')
    tx=root/'transaction.json'
    if mode=='status':
        if running('pc91r4-deploy'):report(4,'RUNNING','systemd_in_progress')
        pending=tx.exists() and json.loads(tx.read_text()).get('state')=='PENDING'
        journal=root/'result.json'
        if not journal.exists():
            if pending:report(2,'RECOVERY_REQUIRED','pending_transaction')
            report(2,'NOT_STARTED','no_record')
        row=json.loads(journal.read_text())
        if pending and row.get('result')!='RECOVERY_REQUIRED':report(2,'RECOVERY_REQUIRED','pending_transaction')
        if row.get('code')==4:
            row.update(code=2,result='INTERRUPTED',reason='read_transaction')
        print(json.dumps(row));sys.exit(row['code'])
    check(mode in ('install','rollback'),'unknown_mode')
    global lock
    lock=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:report(4,'RUNNING','already_in_progress')
    if running('pc91r4-deploy'):report(4,'RUNNING','systemd_in_progress')
    if running('pc91r3-deploy'):report(2,'STOP','r3_busy')
    if mode=='install' and not tx.exists():
        check(shutil.disk_usage(root).free>256*1024**2,'low_disk_var')
    payload=root/('app-'+pin+'.zip')
    d=hashlib.sha256()
    if not payload.exists():
        fd,name=tempfile.mkstemp(dir=root)
        try:
            with os.fdopen(fd,'wb') as f:
                for block in iter(lambda:sys.stdin.buffer.read(131072),b''):
                    d.update(block);f.write(block)
                    check(f.tell()<=32*1024**2,'size')
                check(d.hexdigest()==pin,'copy_mismatch')
                f.flush();os.fsync(f.fileno())
            os.replace(name,payload);os.fsync(lock)
        finally:Path(name).unlink(missing_ok=True)
    else:
        s=payload.lstat()
        check(stat.S_ISREG(s.st_mode) and s.st_uid==0 and s.st_nlink==1 and stat.S_IMODE(s.st_mode)==0o600,'bad_archive')
        with payload.open('rb') as f:
            check(hashlib.file_digest(f,'sha256').hexdigest()==pin,'cached_copy_changed')
    job=secrets.token_hex(8)
    cmd=['/usr/bin/systemd-run','--quiet','--collect','--wait','--service-type=exec',
         '--unit=pc91r4-deploy.service','--property=UMask=0077','--property=LimitCORE=0',
         '/usr/bin/python3','-I','-B',str(payload),'_worker',mode,job]
    rc=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode
    out=root/'result.json'
    if out.is_file():
        row=json.loads(out.read_text())
        if row.get('job')==job and row.get('code')==rc and rc in (0,2,3,4):
            print(json.dumps(row));sys.exit(rc)
    if subprocess.run(['/usr/bin/systemctl','is-active','--quiet','pc91r4-deploy.service']).returncode==0:
        report(4,'RUNNING','systemd_in_progress')
    report(2,'STOP','check_pc91r4_deploy_journal')
lock=None
try:execute()
except ValueError as e:report(2,'STOP',str(e)[:120])
except Exception as e:report(2,'STOP',type(e).__name__)
finally:
    if lock is not None:os.close(lock)
'''

def entry():
    args=sys.argv[1:]
    if len(args)==3 and args[0]=='_worker' and args[1] in ('install','rollback'):
        if not target() or os.geteuid()!=0 or ARCHIVE.parent!=Path('/var/backups/pi3ui/pc91r4'):return 2
        with zipfile.ZipFile(ARCHIVE) as z:verify(z)
        import ship
        return ship.worker(ARCHIVE,args[1],args[2])
    if len(args)!=1 or args[0] not in ('install','status','check','rollback','apk'):return fail('unknown_mode')
    mode=args[0]
    if mode=='check':
        with zipfile.ZipFile(ARCHIVE) as z:verify(z)
        print(json.dumps(dict(release=RELEASE,code=0,result='ARCHIVE_OK',files=len(PINS),ui_sha256=UI_PIN)))
        return 0
    if os.name=='nt':
        with zipfile.ZipFile(ARCHIVE) as z:verify(z)
        import deliver
        return deliver.main(ARCHIVE,mode)
    if mode=='apk':return fail('windows_signer_required')
    if not target():return fail('wrong_pi_or_abi')
    if os.geteuid()==0:return fail('start_as_regular_user')
    signal.signal(signal.SIGHUP,signal.SIG_IGN)
    with ARCHIVE.open('rb') as f:
        pin=hashlib.file_digest(f,'sha256').hexdigest()
        f.seek(0)
        p=subprocess.run(['/usr/bin/sudo','-n','--','/usr/bin/python3','-I','-B','-c',BOOT,mode,pin],
                         stdin=f,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    if p.returncode not in (0,2,3,4) or not p.stdout.strip():return fail('sudo_or_systemd_unavailable')
    row=json.loads(p.stdout)
    if row['code']!=p.returncode:return fail('result_mismatch')
    print(json.dumps(row))
    return p.returncode
try:sys.exit(entry())
except (Exception,KeyboardInterrupt) as err:sys.exit(fail(type(err).__name__))
