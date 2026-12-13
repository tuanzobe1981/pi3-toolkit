"""Pi Connect R4. Replace the R3 TFT and API, withdraw the Pi browser and preserve saved pairings."""
import fcntl, hashlib, importlib.util, json, os, pwd, platform, shutil, signal, socket, stat, subprocess, sys, tempfile, time, zipfile
from pathlib import Path
from pins import RELEASE, PINS, UI_PIN
import re, unweb
BASE=Path('/var/backups/pi3ui/pc91r4')
TX=BASE/'transaction.json'
OUT=BASE/'result.json'
MIB=1024**2
class Stop(Exception):pass
def need(cond,tag):
    if not cond:raise Stop(tag)
def save(path,row):
    temp=path.with_suffix('.new')
    with temp.open('wb') as f:
        os.fchmod(f.fileno(),0o600)
        f.write((json.dumps(row,sort_keys=True)+'\n').encode())
        f.flush();os.fsync(f.fileno())
    os.replace(temp,path)
    fd=os.open(path.parent,os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)

def load(path):
    if not os.path.lexists(path):return None
    st=path.lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1
         and not st.st_mode&0o077 and st.st_size<=4096,'journal_permissions')
    return json.loads(path.read_text())

def reason(e,i=None):
    if isinstance(e,ValueError) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{1,95}',str(e)):
        return str(e)
    if isinstance(e,Stop) or (i and isinstance(e,i.Refused)):return str(e)[:190]
    if isinstance(e,OSError):return type(e).__name__+'_'+str(e.errno)+'_'+Path(str(e.filename or '')).name[:46]
    if isinstance(e,(subprocess.CalledProcessError,subprocess.TimeoutExpired)):
        return type(e).__name__+'_'+Path(e.cmd[0]).name
    return type(e).__name__

def private_head(user,name,retries=2):
    uid=pwd.getpwnam(user).pw_uid
    p=Path('/run')/user
    st=p.lstat()
    need(uid>0 and stat.S_ISDIR(st.st_mode) and st.st_uid==uid and stat.S_IMODE(st.st_mode)==0o700,'unsafe_runtime')
    with os.fdopen(os.open(p/name,os.O_NONBLOCK|os.O_NOFOLLOW|os.O_RDONLY),'rb',buffering=0) as f:
        st=os.fstat(f.fileno())
        if st.st_nlink==0 and retries:return private_head(user,name,retries-1)
        need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==uid and
             stat.S_IMODE(st.st_mode)==0o600 and 0<st.st_size<16384,'bad_status_file')
        header=f.readline(180)
    need(header.endswith(b'\n'),'bad_runtime_header')
    return header.split()

def idle():
    media=private_head('pi3media','state')
    files=private_head('pi3media','files')
    field=private_head('pi3field','state')
    need(len(media)==13 and media[0]==b'P4' and media[1].isdigit() and
         abs(int(media[1])-time.monotonic()*1000)<4000 and media[6]==media[11]==b'0'
         and len(files)==6 and files[0]==b'FM1' and files[4]==b'0'
         and not any(os.path.lexists('/run/pi3media/'+n) for n in ('video','receive.pbm','pc','photo')),
         'files_or_media_busy')
    need(len(field)==5 and field[0]==b'F6' and field[1].isdigit() and field[2:]==[b'idle',b'idle',b'0'],
         'field_session_busy')

def space():
    for p in ('/var','/opt','/etc',str(BASE)):
        v=os.statvfs(p)
        need(not v.f_flag & os.ST_RDONLY,'readonly_filesystem')
        need(v.f_bavail*v.f_frsize >= (256 if p!='/etc' else 16)*MIB,'low_disk_'+Path(p).name)
    m=next((int(x.split()[1]) for x in Path('/proc/meminfo').read_text().splitlines()
            if x.startswith('MemAvailable:')),0)
    need(m>=256*1024,'ram_below_256_MiB')
    return m//1024

def stable(i,verify):
    # The local service must present its actual certificate and deny unpaired reads.
    ids={k:i.ready(k) for k in (i.SERVICE,i.AI,i.LIGHT,i.UI)}
    for n in range(2):
        if n:time.sleep(3)
        r=verify()
        need(r.get('unpaired_http')==401 and r.get('certificate_match') is True
             and r.get('status')=='PASS','https_unpaired_policy')
        for k,v in ids.items():need(i.ready(k)==v,'unstable_'+k)
    need(i.status_socket(Path('/run/pi-connect/tft.sock'),0),'tft_socket')
    need(i.status_socket(Path('/run/pi3ai/control.sock'),pwd.getpwnam('pi3ai').pw_uid),'ai_socket')
    need(i.status_socket(Path('/run/pi3light/control.sock'),pwd.getpwnam('admin').pw_uid),'light_socket')
    need(i.state('pi3ui-ready.service').get('ActiveState')=='active','boot_marker')
    return r['unpaired_http']

def dependency_check(i):
    for p in ('/usr/bin/openssl','/usr/bin/systemctl','/usr/bin/journalctl','/lib/ld-linux-armhf.so.3'):
        need(os.access(p,os.X_OK),'missing_'+Path(p).name)
    for mod in ('PIL.Image','cryptography.hazmat.primitives.ciphers.aead'):
        need(importlib.util.find_spec(mod) is not None,'missing_'+mod)
    # Check shared libraries of the pinned ELF. Its main function is not executed.
    elf=i.SOURCE/i.NATIVE
    text=i.run('/lib/ld-linux-armhf.so.3','--list',str(elf))
    need('not found' not in text and 'libc.so.6' in text,'armhf_libraries')

def supply(i):
    power=mod('pi_observe',i.SOURCE/'observe.py')._supply()
    need(power[0]!=1,'supply_undervoltage_now')
    return 'unknown' if power[0] is None else 'ok'

from baseline import PINS as R3, UI_PIN as PRIOR
WEB=Path('/opt/pi3browse')
SOCK=Path('/run/pi3browse.sock')
SOCKET='pi3browse.socket'
TEMPLATE='pi3browse@.service'
API='connect/api.py'
MOBILE='connect/mobile.py'

def counters(i):
    # Do not expose device identifiers or tokens. Open the registry only after dropping privileges.
    u=pwd.getpwnam('pi3media')
    p=subprocess.run(['/usr/bin/python3','-I','-B','-S','-c',"""
import sqlite3
db=sqlite3.connect('file:/var/lib/pi-connect/events.db?mode=ro',uri=True,timeout=2)
db.execute('PRAGMA trusted_schema=OFF')
print(*[db.execute('select count(*) from devices where '+k).fetchone()[0] for k in
    ('saved=1','saved=1 and control=0','saved=0')],db.execute("select count(*) from jobs where state in ('running','queued','paused')").fetchone()[0])
"""],user=u.pw_uid,group=u.pw_gid,extra_groups=[],timeout=6,capture_output=True,cwd='/',check=True)
    saved,view,tmp,jobs=map(int,p.stdout.split())
    return dict(saved=saved,view_only_saved=view,temporary=tmp,unfinished_jobs=jobs)

def targets(i):
    return {i.NATIVE:i.APP,API:i.PROGRAM/API,MOBILE:i.PROGRAM/MOBILE,
            'browser/engine.py':WEB/'engine.py','browser/route.py':WEB/'route.py',
            'browser/'+SOCKET:i.UNIT_FILE.parent/SOCKET,'browser/'+TEMPLATE:i.UNIT_FILE.parent/TEMPLATE}

def previous(i):
    folder=BASE.parent/'pc91r3'
    i.directory(folder)
    tx=load(folder/'transaction.json')
    need(tx and tx.get('state')=='VERIFIED' and tx.get('pin')==PRIOR
         and tx.get('api')==R3[API],'unverified_r3_baseline')

def snapshot(i,installed):
    for k,p in targets(i).items():
        if installed and k not in (i.NATIVE,API):
            need(not os.path.lexists(p),'remaining_'+p.name)
            continue
        expected=PINS[k] if installed else R3[k]
        need(i.digest(i.read(p,0o755 if k==i.NATIVE else 0o644))==expected,'changed_'+p.name)
    for k in ('connect/state.py','connect/tft.py','server.py',i.SERVICE):
        need(i.digest(i.read(i.target(k),0o644))==R3[k],'unexpected_'+k)
    need(i.digest(i.read(i.CORE,0o644))==i.NEW_CORE,'unexpected_ai')

def session(i):
    i.layout();i.identity()
    i.directory(i.PROGRAM/'connect')
    connect=i.ready(i.SERVICE)
    need(connect,'connect_not_running')
    idle()
    counts=counters(i)
    need(not counts['unfinished_jobs'],'transfer_or_job_active')
    before=i.preflight()
    before[i.SERVICE]=connect
    return before,counts

def web_ready(i):
    s=SOCK.lstat()
    need(stat.S_ISSOCK(s.st_mode) and s.st_uid==0 and stat.S_IMODE(s.st_mode)==0o660 and
         s.st_gid==pwd.getpwnam('pi3media').pw_gid,'invalid_browser_socket')
    v=i.state(SOCKET)
    need(v.get('ActiveState')=='active' and v.get('SubState')=='listening' and
         v.get('UnitFileState')=='enabled','web_not_listening')

def backup(i):
    data=i.read(BASE/'r3-ui',0o600)
    need(i.digest(data)==PRIOR,'backup_changed')
    return data

def browser_package(i):
    try:
        state=i.run('/usr/bin/dpkg-query','-W','-f=${db:Status-Status}','chromium-headless-shell')
        return state if state in ('installed','not-installed','config-files') else 'unknown'
    except subprocess.CalledProcessError as exc:
        return 'not-installed' if exc.returncode==1 else 'unknown'
    except Exception:return 'unknown'

def restore(i,tx,verify,why,record):
    try:
        original=backup(i)
        current=i.digest(i.read(i.APP,0o755))
        need(current in (PRIOR,UI_PIN),'refuse_changed_ui')
        old_id=i.state(i.UI).get('InvocationID')
        unweb.restore(i,BASE)
        if current!=PRIOR:i.atomic(i.APP,original,0o755)
        i.restart_ui(old_id)
        snapshot(i,False)
        web_ready(i)
        https=stable(i,verify)
        save(TX,dict(tx,state='RESTORED'))
        return record(3,'RESTORED_R3',backup=str(BASE),reason=why,ui_sha256=PRIOR,
                      running_release='09.1-R3',https=https,services='VERIFIED',tft='STABLE_HOME',
                      chromium_headless_shell=browser_package(i),os_packages_restored=False)
    except (Exception,KeyboardInterrupt) as e:
        return record(2,'RECOVERY_REQUIRED',backup=str(BASE),reason=reason(e,i),original=why)

def purge_after_commit(i,verify,record,result,**core):
    # The R4 release has already committed. An OS package failure must never
    # roll it back or silently trigger package installation. Retry is idempotent.
    record(4,'RUNNING',stage='WEB_PURGE',**core)
    try:
        packages=unweb.purge(i,BASE)
        need(isinstance(packages,dict) and len(json.dumps(packages))<=1400
             and isinstance(packages.get('browser_result'),str),'invalid_package_report')
        snapshot(i,True)
        unweb.verify(i,BASE)
        core['https']=stable(i,verify)
    except (Exception,KeyboardInterrupt) as e:
        return record(2,'REVIEW',stage='WEB_PURGE',reason=reason(e,i),
                      chromium_headless_shell=browser_package(i),**core)
    return record(0,result,browser_result=packages['browser_result'],
                  browser_packages=packages,**core)

def transaction(i,verify,mode,record):
    need(mode in ('install','rollback'),'unknown_mode')
    tx=load(TX)
    if tx is not None:
        need(tx.get('pin')==UI_PIN and tx.get('previous')==PRIOR and tx.get('api')==PINS[API] and
             tx.get('state') in ('VERIFIED','PENDING','RESTORED'),'journal_mismatch')
        if tx['state']=='RESTORED':
            snapshot(i,False);web_ready(i)
            return record(3,'RESTORED_R3',backup=str(BASE),reason='no_automatic_reinstall',
                          running_release='09.1-R3',ui_sha256=PRIOR,https=stable(i,verify),
                          chromium_headless_shell=browser_package(i),os_packages_restored=False)
        if tx['state']=='PENDING':
            if mode!='rollback':
                return record(2,'RECOVERY_REQUIRED',backup=str(BASE),reason='pending_transaction')
            return restore(i,tx,verify,'interrupted',record)
        snapshot(i,True)
        if mode=='rollback':
            session(i)
            supply(i)
            backup(i)
            tx.update(state='PENDING');save(TX,tx)
            return restore(i,tx,verify,'requested',record)
        unweb.verify(i,BASE)
        backup(i)
        return purge_after_commit(i,verify,record,'ALREADY_VERIFIED',backup=str(BASE),https=stable(i,verify),
                      running_release=RELEASE,services='VERIFIED',tft='ACTIVE',reinstalled=False,
                      devices=counters(i),ui_sha256=UI_PIN,api_sha256=PINS[API],browser_socket=False)
    need(mode=='install','no_recovery_record')
    mem=space();voltage=supply(i)
    previous(i);snapshot(i,False)
    web_ready(i)
    before,counts=session(i)
    dependency_check(i)
    new=i.read(i.SOURCE/i.NATIVE)
    i.armhf(new)
    need(i.digest(new)==UI_PIN and UI_PIN!=PRIOR,'bad_ui_payload')
    api=i.read(i.SOURCE/API)
    need(i.digest(api)==PINS[API] and PINS[API]!=R3[API],'bad_api_payload')
    compile(api,API,'exec')
    del api
    need(i.state('pi3ui-ready.service').get('ActiveState')=='active','boot_not_ready')
    stable(i,verify)
    old=i.read(i.APP,0o755)
    need(i.digest(old)==PRIOR,'wrong_r3_backup')
    # A power cut after backing up must never clobber a surviving backup.
    if not os.path.lexists(BASE/'r3-ui'):i.atomic(BASE/'r3-ui',old,0o600)
    backup(i)
    del old
    unweb.backup(i,BASE)
    snapshot(i,False)
    need(session(i)==(before,counts),'baseline_changed')
    supply(i)
    tx=dict(state='PENDING',pin=UI_PIN,previous=PRIOR,api=PINS[API])
    save(TX,tx)
    try:
        need(i.digest(i.read(i.APP,0o755))==PRIOR,'baseline_changed')
        unweb.remove(i,BASE)
        unweb.verify(i,BASE)
        need(i.ready(i.SERVICE)!=before[i.SERVICE],'connect_not_restarted')
        need(i.digest(i.read(i.APP,0o755))==PRIOR,'baseline_changed')
        i.atomic(i.APP,new,0o755)
        del new
        i.restart_ui(before[i.UI])
        snapshot(i,True)
        https=stable(i,verify)
        need(i.protected()=={k:v for k,v in before.items() if k not in (i.UI,i.AI,i.LIGHT,i.SERVICE)} and
             i.ready(i.AI)==before[i.AI] and i.ready(i.SERVICE)!=before[i.SERVICE],'guard_changed')
        unweb.verify(i,BASE)
        after=counters(i)
        need(all(counts[k]==after[k] for k in ('saved','view_only_saved')),'pairing_count')
        tx.update(state='VERIFIED');save(TX,tx)
    except (Exception,KeyboardInterrupt) as e:
        return restore(i,tx,verify,reason(e,i),record)
    return purge_after_commit(i,verify,record,'VERIFIED',backup=str(BASE),https=https,reinstalled=False,
                  ram_before_mib=mem,supply=voltage,devices_before=counts,devices=after,
                  ui_sha256=UI_PIN,api_sha256=PINS[API],tft='STABLE_HOME',services='VERIFIED',
                  browser_socket=False,running_release=RELEASE,connect_restarted=True)

def mod(name,file):
    s=importlib.util.spec_from_file_location(name,file)
    m=importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m
def extract(archive,dst):
    with zipfile.ZipFile(archive) as z:
        for rel,pin in PINS.items():
            if rel=='android-unsigned.apk':continue  # signed only on Windows
            need(all(s not in ('','.','..') for s in rel.split('/')) and '\\' not in rel,'invalid_path')
            p=dst/rel;p.parent.mkdir(parents=True,exist_ok=True)
            with z.open('data/'+rel) as src,p.open('xb') as out:
                shutil.copyfileobj(src,out,131072)
            p.chmod(0o700 if rel=='pi3ui/bin/pi-ui-native' else 0o600)
            with p.open('rb') as r:need(hashlib.file_digest(r,'sha256').hexdigest()==pin,'bad_payload')
def worker(archive,mode,job):
    os.umask(0o077)
    def record(code,result,**extra):
        row=dict(release=RELEASE,job=job,code=code,result=result,
                 previous_release='09.1-R3',previous_ui_sha256=PRIOR,mode_executed=mode,
                 actual_android='NOT_TESTED',dual_display='NOT_TESTED',browser_runtime='NOT_OPENED',
                 utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),**extra)
        save(OUT,row);return code
    i=None
    try:
        signal.signal(signal.SIGHUP,signal.SIG_IGN)
        def term(*_):
            signal.signal(signal.SIGTERM,signal.SIG_IGN)
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM,term)
        record(4,'RUNNING')
        with tempfile.TemporaryDirectory(prefix='stage-',dir=BASE,ignore_cleanup_errors=True) as tmp:
            dst=Path(tmp)
            extract(archive,dst)
            i=mod('pi_installer',dst/'install.py')
            verify=mod('probe',dst/'verify_local.py').verify
            i.check_pi()
            need(platform.freedesktop_os_release().get('VERSION_CODENAME')=='trixie','wrong_release')
            for d in (i.APP.parent,i.CORE.parent,i.BACKUPS,i.PROGRAM.parent.parent,
                      i.UNIT_FILE.parent,i.ETC.parent,i.DATA.parent,i.NET.parent,BASE):
                i.directory(d)
            fd=os.open(i.APP.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                return transaction(i,verify,mode,record)
            finally:os.close(fd)
    except (Exception,KeyboardInterrupt) as e:
        return record(2,'STOP',reason=reason(e,i))
