"""R4 removes R3's browser deployment. No apt upgrade, autoremove or browser reinstallation."""
from pathlib import Path
import json, os, re, subprocess
from baseline import PINS as R3
from pins import PINS
WEB=Path('/opt/pi3browse')
SOCK=Path('/run/pi3browse.sock')
SOCKET='pi3browse.socket'
TEMPLATE='pi3browse@.service'
API='connect/api.py'
PKG='chromium-headless-shell'
BIN=Path('/usr/lib/chromium')
BINS=(BIN/PKG,Path('/usr/bin')/PKG)
DBC='/usr/bin/dpkg'
ENV=dict(LC_ALL='C',HOME='/root',PATH='/usr/sbin:/usr/bin:/sbin:/bin',
         DPKG_COLORS='never',DEBIAN_FRONTEND='noninteractive',NEEDRESTART_MODE='l')
def need(ok,tag):
    if not ok:raise ValueError('web_'+tag)

def paths(i):
    return {API:i.PROGRAM/API,'connect/mobile.py':i.PROGRAM/'connect/mobile.py',
            'browser/engine.py':WEB/'engine.py','browser/route.py':WEB/'route.py',
            'browser/'+SOCKET:i.UNIT_FILE.parent/SOCKET,
            'browser/'+TEMPLATE:i.UNIT_FILE.parent/TEMPLATE}
def copies(i,base):
    return {k:base/('r3-'+p.name) for k,p in paths(i).items()}
def read_ok(i,p,h,mode):
    b=i.read(p,mode)
    need(i.digest(b)==h,'changed_'+p.name)
    return b

def cmd(*args,timeout=35,allow=(0,)):
    proc=subprocess.run(args,cwd='/',env=ENV,umask=0o022,stdin=subprocess.DEVNULL,
                        capture_output=True,timeout=timeout)
    need(proc.returncode in allow,'failed_'+Path(args[0]).name)
    return proc.returncode,proc.stdout.decode('utf-8','replace').strip()
def pkg():
    rc,raw=cmd('/usr/bin/dpkg-query','-W','-f=${db:Status-Status} ${Architecture} ${Version} ${db:Status-Want}',PKG,allow=(0,1))
    if rc==1:
        need(not raw and not any(os.path.lexists(p) for p in BINS),'unmanaged_chromium_binary')
        return 'absent',''
    values=raw.split()
    need(len(values)==4 and values[1]=='armhf' and values[3] in ('install','deinstall','purge')
         and values[0] in ('installed','config-files','not-installed'),'unexpected_package_state')
    return ('absent' if values[0]=='not-installed' else values[0]),values[2]
def no_process():
    # Check executable identity, not command-line substring matches.
    for item in Path('/proc').iterdir():
        if not item.name.isdigit():continue
        try:exe=os.readlink(item/'exe').removesuffix(' (deleted)')
        except (FileNotFoundError,ProcessLookupError,PermissionError):continue
        need(exe not in tuple(map(str,BINS)),'browser_running')
def instances(i):
    output=i.run(i.SYSTEMCTL,'list-units','--no-legend','--plain','--no-pager',
                 '--state=active,activating,deactivating,reloading','--type=service')
    return any(re.match(r'^pi3browse@\S+\.service(?:\s|$)',row.strip()) for row in output.splitlines())
def package_plan(i,base):
    # The R3 report proves the origin of the exact operating-system package.
    old=json.loads(i.read(base.parent/'pc91r3'/'result.json',0o600))
    need(old.get('release')=='09.1-R3' and old.get('result')=='VERIFIED'
         and old.get('browser')==PKG and old.get('browser_installed') is True
         and old.get('ui_sha256')==R3[i.NATIVE],'unknown_install_source')
    need(not cmd(DBC,'--audit')[1],'dpkg_audit')
    state,ver=pkg()
    if state!='absent':
        need(ver==old.get('browser_version'),'package_version_changed')
        if state=='installed':
            owner=cmd('/usr/bin/dpkg-query','-S',str(BIN/PKG))[1]
            need(owner in (PKG+': '+str(BIN/PKG),PKG+':armhf: '+str(BIN/PKG)),'unexpected_binary_owner')
        # dpkg can only touch the named package. Refuse unsatisfied reverse dependencies.
        cmd(DBC,'--no-act','--purge',PKG)
    return state,ver
def backup(i,base):
    i.directory(WEB)
    need(set(p.name for p in WEB.iterdir())=={'engine.py','route.py'},'extra_files')
    need(not instances(i),'browser_busy')
    for unit,filename in ((SOCKET,SOCKET),('pi3browse@local.service',TEMPLATE)):
        state=i.state(unit)
        need(state.get('FragmentPath')==str(i.UNIT_FILE.parent/filename)
             and not state.get('DropInPaths'),'unit_override')
    no_process()
    package_plan(i,base)
    read_ok(i,i.SOURCE/API,PINS[API],0o600)
    for k,p in paths(i).items():
        b=read_ok(i,p,R3[k],0o644)
        out=copies(i,base)[k]
        if not os.path.lexists(out):i.atomic(out,b,0o600)
        read_ok(i,out,R3[k],0o600)
def remove(i,base):
    files=paths(i)
    for k,p in files.items():
        read_ok(i,copies(i,base)[k],R3[k],0o600)
        read_ok(i,p,R3[k],0o644)
    need(not instances(i),'browser_busy')
    i.operation('disable','--now',SOCKET)
    need(not instances(i) and not os.path.lexists(SOCK),'socket_still_live')
    new=read_ok(i,i.SOURCE/API,PINS[API],0o600)
    i.atomic(files[API],new,0o644)
    i.operation('restart',i.SERVICE)
    i.connect_ready()
    for k,p in files.items():
        if k==API:continue
        read_ok(i,p,R3[k],0o644)
        p.unlink()
        i.sync_dir(p.parent)
    WEB.rmdir()
    i.sync_dir(WEB.parent)
    i.operation('daemon-reload')
def verify(i,base):
    read_ok(i,i.PROGRAM/API,PINS[API],0o644)
    for k,p in paths(i).items():
        if k!=API:need(not os.path.lexists(p),'leftover_'+p.name)
    for p in (WEB,SOCK,i.UNIT_FILE.parent/'sockets.target.wants'/SOCKET):
        need(not os.path.lexists(p),'leftover_'+p.name)
    need(not instances(i),'browser_still_running')
    # A named list-unit-files query can exit 1 on "no matches". Filter the
    # successful unit inventory instead, keeping command errors distinct.
    out=i.run(i.SYSTEMCTL,'list-unit-files','--no-legend','--no-pager')
    need(not any(row.split()[0] in (SOCKET,TEMPLATE) for row in out.splitlines() if row.strip()),'unit_still_installed')
    no_process()
    return dict(browser_service=False,browser_socket=False,web_api=False,web_files=False)

def purge(i,base):
    evidence=verify(i,base)
    state,version=package_plan(i,base)
    if state!='absent':
        # A system package transaction must be allowed to finish once started.
        cmd(DBC,'--purge',PKG,timeout=None)
    need(pkg()[0]=='absent' and not any(os.path.lexists(p) for p in BINS),'purge_incomplete')
    need(not cmd(DBC,'--audit')[1],'dpkg_after_purge')
    no_process()
    return dict(evidence,browser_result='PURGED' if state!='absent' else 'ALREADY_ABSENT',
                package=PKG,previous_version=version,dpkg_status='absent',binary_present=False,
                scope='R3_BROWSER_ONLY',autoremove=False)

def restore(i,base):
    files=paths(i)
    data={k:read_ok(i,p,R3[k],0o600) for k,p in copies(i,base).items()}
    for k,p in files.items():
        if os.path.lexists(p):
            allowed=(R3[k],PINS[API]) if k==API else (R3[k],)
            need(i.digest(i.read(p,0o644)) in allowed,'restore_conflict_'+p.name)
    if not os.path.lexists(WEB):
        WEB.mkdir(mode=0o755)
        WEB.chmod(0o755)
        i.sync_dir(WEB.parent)
    i.directory(WEB)
    for k,p in files.items():
        if k!=API and not os.path.lexists(p):i.atomic(p,data[k],0o644)
    i.atomic(files[API],data[API],0o644)
    i.operation('daemon-reload')
    i.operation('enable','--now',SOCKET)
    i.operation('restart',i.SERVICE)
    i.connect_ready()
    for k,p in files.items():read_ok(i,p,R3[k],0o644)
