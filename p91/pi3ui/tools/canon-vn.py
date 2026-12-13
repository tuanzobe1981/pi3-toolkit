#!/usr/bin/env python3
"""Offline Canon pre-install and model audit for the specified Pi. No queue or print action."""
import argparse, hashlib, importlib.util, json, os, re, stat, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRIVERS = ROOT / 'drivers'
MODELS = json.loads((ROOT / 'tools/canon-vn.json').read_text(encoding='utf-8'))
spec = importlib.util.spec_from_file_location('base', ROOT / 'tools/print-drivers.py')
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
require = base.require
TWO = {'LBP2900','LBP3000'}
THREE = {'LBP3010','LBP3018','LBP3050'}
FILTER = Path('/usr/lib/cups/filter/rastertopi3capt')
BJNP = Path('/usr/lib/cups/backend/bjnp')
PPD = Path('/usr/share/ppd/pi3-capt')
ALLOWED = {'pi3-capt-filter','cups-backend-bjnp'}

def matches(label,model):
    """Match exact Canon family, digits and suffix. Never use substring matching for numbers."""
    if not re.search(r'(?i)\bcanon\b',label): return False
    prefix,digits,suffix = re.fullmatch('([A-Za-z]+)([0-9]+)([A-Za-z]*)',model).groups()
    prefix = '(?:IR|IMAGERUNNER)' if prefix.upper()=='IR' else prefix
    pattern = (r'(?<![A-Z0-9])'+prefix+r'[ -]*'+digits+suffix+r'(?![A-Z0-9])')
    return re.search(pattern,label,re.I) is not None

def inventory(raw):
    canon={}
    for line in raw.splitlines():
        part=line.split(None,1)
        if len(part)==2 and re.search(r'(?i)\bCanon\b',part[1]):
            canon[part[0]]=part[1]
    require(canon,'No Canon records from local CUPS')
    return {v['model']:[identifier for identifier,label in canon.items() if matches(label,v['model'])]
            for v in MODELS}

def command(*args):
    return subprocess.run(args,env=base.ENV,cwd='/',stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          timeout=120,check=True,text=True,errors='replace').stdout

def status(pkg):
    val=base.run('dpkg-query','-W','-f=${db:Status-Abbrev}|${Version}|${Architecture}',pkg)
    return val.split('|') if val else None

def checked_files(info):
    for rel,pin in info['verify'].items():
        f=Path(rel)
        require(f.is_absolute() and f.is_file() and not f.is_symlink(),'Absent file '+str(f))
        s=f.stat()
        require(s.st_uid==0 and not s.st_mode&0o022 and stat.S_ISREG(s.st_mode) and
                hashlib.sha256(f.read_bytes()).hexdigest()==pin,'Installed file differs '+str(f))
        if f in (FILTER,BJNP):require(s.st_mode&0o001,'Helper is not executable')
        if f.suffix=='.ppd':command('/usr/bin/cupstestppd','-q',str(f))

def report(must_have=False,with_bjnp=False):
    raw=command('/usr/sbin/lpinfo','-h','127.0.0.1:631','-m')
    data=inventory(raw)
    print('Mã máy | Số mục CUPS ghi đúng mã | Ghi chú')
    for model,ids in data.items():
        note='Có tên trong CUPS, chưa in thật' if ids else 'Chưa thấy đúng mã'
        if model=='LBP3000' and ids:note+=' · CAPT thử nghiệm'
        if model=='LBP2900B':note+=' · kiểm tra đúng ID máy'
        print(f'{model} | {len(ids)} | {note}')
    print('Số mã trùng tên:',sum(bool(ids) for ids in data.values()),'/',len(data))
    print('Không suy ra khả năng in từ tên, IPP hay số lượng PPD.')
    if must_have:
        objects=manifest(with_bjnp)
        for info in objects:
            require(installed(info),'Package missing '+info['name'])
            checked_files(info)
        for model in sorted(TWO|THREE):
            expect='CanonLBP-2900-3000.ppd' if model in TWO else 'CanonLBP-3010-3018-3050.ppd'
            require(any(x.endswith(expect) for x in data[model]),'PPD not listed in CUPS: '+model)
        print('PASS: CAPT filter and 2 PPDs present. Printing on physical hardware remains untested.')
    return data

def manifest(with_bjnp):
    packages=json.loads((DRIVERS/'lock.json').read_text(encoding='utf-8'))
    require(len(packages)==2 and {p['name'] for p in packages}==ALLOWED,'Unexpected package set')
    return [p for p in packages if with_bjnp or p['name']!='cups-backend-bjnp']

def installed(info):
    state=status(info['name'])
    if state is None:return False
    require(len(state)==3 and state[0].strip()=='ii' and state[1:]==[info['version'],'armhf'],
            'Existing package needs review: '+info['name'])
    return True

def validate_simulation(sim,planned):
    result={}
    for l in sim.splitlines():
        require(not l.startswith(('Remv ','Purg ')),'Unexpected removal')
        if l.startswith('Inst '):
            m=re.match(r'^Inst ([a-z0-9+.-]+)(?::armhf)? \(([^ )]+)',l)
            require(m and m[1] not in result,'Unexpected change: '+l)
            result[m[1]]=m[2]
        if l.startswith('Conf '):
            require(l.split()[1].split(':')[0] in planned,'Unexpected configuration: '+l)
    require(result==planned,'More packages, different versions or missing dependencies')

def stage(info,directory):
    origin=DRIVERS/info['path']
    require(DRIVERS in origin.resolve().parents and origin.is_file() and not origin.is_symlink()
            and origin.stat().st_size<2000000,'Invalid package path')
    b=origin.read_bytes()
    require(hashlib.sha256(b).hexdigest()==info['sha256'],'Package digest mismatch')
    target=directory/origin.name
    with target.open('xb') as f:f.write(b)
    for key,expected in [('Package',info['name']),('Architecture','armhf'),('Version',info['version'])]:
        require(command('/usr/bin/dpkg-deb','-f',str(target),key).strip()==expected,'Unexpected '+key)
    return str(target)

def install(apply,with_bjnp):
    base.target()
    base.guard()
    require(base.run('systemctl','is-active','cups.service')=='active','Local CUPS inactive')
    require(command('/usr/bin/lpstat','-h','127.0.0.1:631','-W','not-completed','-o').strip()=='',
            'Print jobs pending')
    planned={}
    with tempfile.TemporaryDirectory(prefix='pi3-canon-',dir='/var/tmp') as tmp:
        debs=[]
        for pkg in manifest(with_bjnp):
            if installed(pkg):
                checked_files(pkg)
                print('Present',pkg['name'])
                continue
            for f in pkg['verify']:
                require(not os.path.lexists(f),'Existing file '+f)
            debs.append(stage(pkg,Path(tmp)))
            planned[pkg['name']]=pkg['version']
        if debs:
            args=['/usr/bin/apt-get','-s','--no-download','--no-remove','--no-upgrade',
                  '--no-install-recommends','install',*debs]
            validate_simulation(command(*args),planned)
            print('Checked offline additions:',planned,flush=True)
            if apply:
                command('/usr/bin/dpkg','--install',*debs)
                base.guard()
        if not apply:
            print('PLAN OK · no installation')
            return
    report(True,with_bjnp)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['list','audit','plan','apply','verify'])
    parser.add_argument('--with-bjnp',action='store_true',help='Include optional BJNP network backend')
    args=parser.parse_args()
    os.environ.clear()
    os.environ.update(base.ENV)
    if args.action=='list':
        for m in MODELS: print(m['priority'],m['group'],m['model'])
    elif args.action in ('audit','verify'):report(args.action=='verify',args.with_bjnp)
    else:install(args.action=='apply',args.with_bjnp)

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,base.Refused,subprocess.SubprocessError) as err:
        sys.exit('STOP '+str(err)+' | check dpkg --audit and actual state before retry')
