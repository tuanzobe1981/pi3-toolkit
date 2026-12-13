"""Transient address only on an isolated eth0 with no global IPv4. Lifetime tied to UI."""
import ipaddress
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import time

IP='/usr/sbin/ip'
LABEL='eth0:pitest'
CARRIER=Path('/sys/class/net/eth0/carrier')
PRIVATE=[ipaddress.IPv4Network(s) for s in ('192.168.0.0/16','172.16.0.0/12','10.0.0.0/8')]


def ip(*args):
    return subprocess.check_output([IP,*args],timeout=1.4,stderr=subprocess.DEVNULL,
        env={'LC_ALL':'C','PATH':'/usr/sbin:/usr/bin:/sbin:/bin'})


def candidate(host):
    a=ipaddress.IPv4Address(host)
    if not any(a in n for n in PRIVATE) or int(a)%256 in (0,255):
        raise ValueError()
    net=ipaddress.IPv4Network(host+'/24',strict=False)
    return str(net[250] if a!=net[250] else net[249])+'/24'


def addresses():
    data=json.loads(ip('-j','-4','addr','show','dev','eth0'))
    return [(item.get('local'),item.get('label','')) for device in data if device.get('ifname')=='eth0'
            for item in device['addr_info'] if item.get('scope')=='global']


def command(action, addr):
    if action not in ('add','change','del'):raise ValueError()
    args=['-4','addr',action,addr,'dev','eth0','label',LABEL]
    if action!='del':args+=['metric','4096','valid_lft','18','preferred_lft','16']
    return args


def hold(camera):
    addr=candidate(camera)
    if CARRIER.read_text().strip()!='1' or addresses():return
    if json.loads(ip('-j','-4','route','show','default','dev','eth0')):return
    if json.loads(ip('-j','-4','route','show','table','local','exact',addr.partition('/')[0]+'/32')):return
    if select.select([0],[],[],0)[0]:return
    # Only on a direct cable confirmed by the operator. 'add' never replaces a lease.
    own=(addr.split('/')[0],LABEL)
    ip(*command('add',addr))
    try:
        while not select.select([0],[],[],4)[0]:
            if CARRIER.read_text().strip()!='1' or addresses()!=[own]:break
            ip(*command('change',addr))
    finally:
        if own in addresses():
            ip(*command('del',addr))


if __name__=='__main__':
    if os.geteuid()!=0 or len(sys.argv)!=2 or not re.fullmatch('[0-9.]{7,15}',sys.argv[1]):
        raise SystemExit(2)
    try:
        hold(sys.argv[1])
    except (OSError,ValueError,subprocess.SubprocessError):
        raise SystemExit(1)
