#!/usr/bin/python3
"""Read-only Pi Connect soak observer. No traffic generation or external libraries."""
import argparse
import csv
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time

SYS=Path('/sys')
PROC=Path('/proc')
UNITS={'core':'pi-connect','tft':'pi3ui','ai':'pi3ai','net':'pi3net','media':'pi3media',
       'field':'pi3field','wifi':'pi3ui-wifi','nm':'NetworkManager','tunnel':'erp-ssh-linux-tunnel'}
MEASURES=('cpu_pct','ram_available_mib','temp_c','undervoltage','under_seen','core_mib','usb_count','carrier_count')
STATES=('active','inactive','activating','deactivating','failed','reloading','maintenance','unknown')
FIELDS=('elapsed_s',*MEASURES,'usb_added','usb_removed','links_up','links_down','default_changed',
        *UNITS,*(k+'_restarts' for k in UNITS))
STEP=5

def _cmd(argv):
    try:
        v=subprocess.run(argv,env={'PATH':'/usr/bin:/usr/sbin:/bin:/sbin','LC_ALL':'C'},cwd='/',
                         stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                         timeout=1.8,encoding='ascii',errors='replace')
        return v.stdout
    except (OSError,subprocess.SubprocessError):return ''

def _read(path,limit=256):
    try:
        with path.open('r',encoding='ascii',errors='replace') as f:return f.read(limit).strip()
    except OSError:return ''

def _bounded(s,maxval):
    return int(s) if re.fullmatch(r'[0-9]{1,20}',s) and int(s)<=maxval else None

def _services():
    raw=_cmd(['/usr/bin/systemctl','show','--no-pager','--property=Id,ActiveState,NRestarts,InvocationID,MemoryCurrent',
              *(v+'.service' for v in UNITS.values())])
    slots={v+'.service':k for k,v in UNITS.items()}
    states={k:'unknown' for k in UNITS};restarts={k:None for k in UNITS};epochs={};mem=None
    for block in re.split(r'\n\s*\n',raw.strip()):
        row=dict(line.split('=',1) for line in block.splitlines() if '=' in line)
        key=slots.get(row.get('Id'))
        if not key:continue
        val=row.get('ActiveState','')
        if val in STATES:states[key]=val
        restarts[key]=_bounded(row.get('NRestarts',''),2**32)
        session=row.get('InvocationID','')
        if re.fullmatch(r'[a-f0-9]{32}',session):epochs[key]=session
        if key=='core':
            size=_bounded(row.get('MemoryCurrent',''),2**44)
            if size is not None:mem=round(size/1048576,2)
    return states,restarts,epochs,mem

def _supply():
    if os.access('/usr/bin/vcgencmd',os.X_OK):
        result=_cmd(['/usr/bin/vcgencmd','get_throttled']).strip()
        if re.fullmatch('throttled=0x[0-9a-fA-F]{1,8}',result):
            flags=int(result.partition('=')[2],16)
            return int(bool(flags&1)),int(bool(flags&65536))
    for d in (SYS/'class/hwmon').glob('hwmon*'):
        if _read(d/'name') in ('raspberrypi_hwmon','rpi_volt','raspberrypi-hwmon'):
            value=_read(d/'in0_lcrit_alarm')
            if value in ('0','1'):return int(value),None
    return None,None

def _topology():
    try:
        usb=set()
        for d in (SYS/'bus/usb/devices').iterdir():
            if re.fullmatch(r'[1-9]\d*-[1-9]\d*(?:\.[1-9]\d*)*',d.name):
                num=_bounded(_read(d/'devnum'),65535)
                if num is not None:usb.add((d.name,num))
    except OSError:usb=None
    try:links={x.name for x in (SYS/'class/net').iterdir() if x.name!='lo' and _read(x/'carrier')=='1'}
    except OSError:links=None
    routes=_read(PROC/'net/route',65536)
    defaults=None
    if routes:
        defaults=set()
        for row in routes.splitlines()[1:]:
            f=row.split()
            if len(f)>7 and f[1]==f[7]=='00000000':defaults.add((f[0],f[6]))
    return usb,links,defaults

def _cpu():
    try:
        values=[int(n) for n in _read(PROC/'stat').splitlines()[0].split()[1:9]]
        if len(values)==8:return sum(values),values[3]+values[4]
    except (ValueError,IndexError):pass
    return None

def _sample():
    mem=re.search(r'^MemAvailable:\s+(\d+) kB',_read(PROC/'meminfo',4096),re.M)
    temp=_read(SYS/'class/thermal/thermal_zone0/temp')
    low,seen=_supply()
    states,restarts,epochs,core_mem=_services()
    usb,links,routes=_topology()
    return dict(cpu=_cpu(),ram_available_mib=int(mem[1])//1024 if mem else None,
                temp_c=round(int(temp)/1000,2) if re.fullmatch(r'-?[0-9]{1,6}',temp) else None,
                undervoltage=low,under_seen=seen,states=states,restarts=restarts,epochs=epochs,core_mib=core_mem,
                usb=usb,links=links,routes=routes)

def _row(t,before,now):
    result={k:now.get(k) for k in MEASURES}
    result.update(elapsed_s=round(t,3))
    old_cpu=before.get('cpu')
    cpu=now['cpu']
    if old_cpu and cpu and cpu[0]>old_cpu[0]:
        n=100*(1-(cpu[1]-old_cpu[1])/(cpu[0]-old_cpu[0]))
        if 0<=n<=100:result['cpu_pct']=round(n,2)
    for key,num,added,removed in (('usb','usb_count','usb_added','usb_removed'),('links','carrier_count','links_up','links_down')):
        old,new=before.get(key),now[key]
        if new is not None:result[num]=len(new)
        if new is not None and old is not None:
            result[added]=len(new-old);result[removed]=len(old-new)
    if before.get('routes') is not None and now['routes'] is not None:
        result['default_changed']=int(before['routes']!=now['routes'])
    for k in UNITS:
        value=now['states'].get(k)
        result[k]=value if value in STATES else 'unknown'
        result[k+'_restarts']=now['restarts'].get(k)
    return result

def _summary(rows,begun,elapsed,requested,start_utc,sessions,interrupted):
    def vals(key):return [row[key] for row in rows if row.get(key) is not None]
    numbers={}
    for key in MEASURES:
        v=vals(key)
        numbers[key]=dict(samples=len(v),minimum=min(v) if v else None,maximum=max(v) if v else None,
                          average=round(sum(v)/len(v),3) if v else None)
    services={}
    for key in UNITS:
        states=vals(key)
        turns=vals(key+'_restarts')
        services[key]=dict(first=states[0] if states else 'unknown',last=states[-1] if states else 'unknown',
                           not_active=sum(v!='active' for v in states),session_changes=sessions[key],
                           restarts_first=turns[0] if turns else None,restarts_last=turns[-1] if turns else None)
    counts={k:sum(vals(k)) if vals(k) else None for k in ('usb_added','usb_removed','links_up','links_down','default_changed')}
    expected=(requested+STEP-1)//STEP+1
    full=len(rows)==expected and elapsed>=requested and not interrupted
    data_ok=all(numbers[k]['samples']>=expected-int(k=='cpu_pct') for k in (
        'cpu_pct','ram_available_mib','temp_c','undervoltage','usb_count','carrier_count'))
    stable=all(not item['not_active'] and not item['session_changes'] for item in services.values())
    rc=0 if full and stable and data_ok and not numbers['undervoltage']['maximum'] else 3
    if interrupted:rc=2
    return dict(version='09.1',start_utc=start_utc,end_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
                requested_s=requested,elapsed_s=round(elapsed,3),period_s=STEP,samples=len(rows),expected_samples=expected,
                thirty_minute_window=bool(full and requested>=1800),services=services,metrics=numbers,events=counts,
                actual_phone_disconnects='NOT_MEASURED',video_latency_ms='NOT_MEASURED',concurrent_user_workload='NOT_VERIFIED',
                measurement='PASSIVE_ONLY',exit_code=rc,status={0:'OBSERVED',3:'PARTIAL',2:'STOP'}[rc])

def run(seconds,folder,clock=time.monotonic,sleep=time.sleep,sample=_sample):
    if type(seconds) is not int or not 1<=seconds<=7200:raise ValueError('duration')
    folder=Path(folder)
    folder.mkdir(mode=0o700,exist_ok=True)
    s=folder.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.geteuid() or stat.S_IMODE(s.st_mode)!=0o700:raise ValueError('folder')
    if any(os.path.lexists(folder/name) for name in ('samples.csv','summary.json')):raise ValueError('exists')
    rows=[];previous={};sessions={k:0 for k in UNITS};seen={};interrupted=False
    start_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
    begin=clock();slot=0
    with (folder/'samples.csv').open('x',encoding='ascii',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=FIELDS)
        writer.writeheader()
        try:
            while True:
                wait=begin+slot-clock()
                if wait>0:sleep(wait)
                t=clock()-begin
                now=sample()
                row=_row(t,previous,now)
                rows.append(row)
                writer.writerow(row);f.flush()
                for k in UNITS:
                    epoch=now['epochs'].get(k)
                    if not epoch:continue
                    if k in seen and seen[k]!=epoch:sessions[k]+=1
                    seen[k]=epoch
                previous=now
                if slot>=seconds:break
                slot=min(seconds,max(slot+STEP,STEP*int((clock()-begin)//STEP)))
        except (Exception,KeyboardInterrupt):
            interrupted=True
    summary=_summary(rows,begin,clock()-begin,seconds,start_utc,sessions,interrupted)
    with (folder/'summary.json').open('x',encoding='ascii') as f:
        json.dump(summary,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
    return summary['exit_code']

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds',type=int,default=1800)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    def stop(*_):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,stop)
    try:result=run(args.seconds,args.output)
    except (KeyboardInterrupt,Exception):
        print('STOP · Kiểm tra thư mục riêng, quyền ghi và thời lượng.')
        result=2
    print('OBSERVE_EXIT='+str(result))
    return result

if __name__=='__main__':sys.exit(main())
