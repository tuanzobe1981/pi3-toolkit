"""Keep only the current address set. Identity and authenticated transport stay with the agent."""
import ipaddress
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import threading
import time

ADAPTER = Path('/etc/pi3ui/report-ip-registered')
MARKER = Path('/run/pi3ui-ip-report/pending')
ENV = {'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C'}
INTERFACE = re.compile(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,14}')
CHECK = 15.0
QUIET = 0.35
MAX_WAIT = 1.0
RETRY = (2, 5, 10, 20, 40, 60, 120)


def classify(name):
    base = Path('/sys/class/net')/name
    try:
        if (base/'type').read_text().strip() != '1' or not (base/'device').exists():
            return None
        if (base/'wireless').exists() or (base/'phy80211').exists():
            return 'wifi'
        return 'lan'
    except OSError:
        return None


def ipv4(value):
    if not isinstance(value, str):
        return None
    try:
        ip = ipaddress.IPv4Address(value)
    except ValueError:
        return None
    if (ip.is_loopback or ip.is_unspecified or ip.is_multicast or ip.is_link_local or
            ip.is_reserved or value=='192.168.4.1' or int(ip)<1<<24):
        return None
    return str(ip)


def payload(addrs, routes, kind=classify):
    by_name = {}
    for dev in addrs:
        name = dev.get('ifname','')
        flags = set(dev.get('flags',[]))
        if (not INTERFACE.fullmatch(name) or name=='lo' or 'LOOPBACK' in flags or
                'UP' not in flags or 'NO-CARRIER' in flags or dev.get('operstate') in ('DOWN','LOWERLAYERDOWN')):
            continue
        typ = kind(name)
        if typ not in ('wifi','lan'):
            continue
        good = set()
        for addr in dev.get('addr_info',[]):
            if (addr.get('family')!='inet' or addr.get('scope')!='global' or
                    addr.get('tentative') or addr.get('dadfailed') or addr.get('deprecated') or
                    addr.get('valid_life_time')==0):
                continue
            ip = ipv4(addr.get('local'))
            if ip:
                good.add(ip)
        if good:
            by_name[name] = dict(name=name,kind=typ,ipv4=sorted(good,key=ipaddress.IPv4Address))
    primary = None
    eligible = [r for r in routes if r.get('dst') in ('default','0.0.0.0/0') and
                r.get('type','unicast')=='unicast' and 'linkdown' not in r.get('flags',[])]
    if eligible:
        route=min(eligible,key=lambda r:int(r.get('metric',0)))
        name=route.get('dev')
        if name in by_name:
            items=by_name[name]['ipv4']
            preferred=route.get('prefsrc')
            primary=dict(interface=name,address=preferred if preferred in items else items[0])
    return dict(version=1,primary=primary,interfaces=[by_name[n] for n in sorted(by_name)])


def ip_json(*args):
    proc=subprocess.run(['/usr/sbin/ip','-j','-4',*args],env=ENV,stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,timeout=2)
    obj=json.loads(proc.stdout)
    if not isinstance(obj,list):
        raise ValueError('Invalid interface snapshot')
    return obj


def snapshot():
    return payload(ip_json('addr','show'),ip_json('route','show','default'))


def trusted_adapter(path):
    try:
        if not path.is_absolute() or path.resolve(strict=True)!=path:
            return False
        for item in [path,*path.parents]:
            s=item.lstat()
            if s.st_uid!=0 or s.st_mode&0o022:
                return False
            if item==path:
                if not stat.S_ISREG(s.st_mode) or not (s.st_mode&0o100) or s.st_mode&0o6000:
                    return False
            elif not stat.S_ISDIR(s.st_mode):
                return False
        return True
    except (OSError,RuntimeError):
        return False


def deliver(data):
    # No SSH commands, hostnames, credentials, URLs or identity supplied here.
    if not trusted_adapter(ADAPTER):
        return False
    wire=(json.dumps(data,separators=(',',':'),ensure_ascii=True)+'\n').encode('ascii')
    try:
        with subprocess.Popen([str(ADAPTER)],cwd='/',env=ENV,stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True) as proc:
            try:
                proc.communicate(wire,timeout=9)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
                return False
            return proc.returncode==0
    except (OSError,subprocess.SubprocessError):
        return False


class Reporter:
    """An event invalidates the previous ACK even when DHCP assigned the same IP."""
    def __init__(self):
        self.last=None
        self.pending=True
        self.due=0
        self.poll=0
        self.failures=0
        self.first=None

    def event(self,now):
        if self.first is None:
            self.first=now
        self.due=min(now+QUIET,self.first+MAX_WAIT)
        self.pending=True
        self.failures=0

    def retry(self,now):
        self.due=now+RETRY[min(self.failures,len(RETRY)-1)]
        self.failures+=1
        self.pending=True

    def step(self,now,read=snapshot,send=deliver):
        if self.first is not None and now<self.due:
            return
        if now<self.poll and not(self.pending and now>=self.due):
            return
        self.first=None
        self.poll=now+CHECK
        try:
            data=read()
        except (OSError,ValueError,TypeError,AttributeError,subprocess.SubprocessError):
            self.retry(now)
            return
        if data!=self.last:
            self.last=data
            self.pending=True
            self.failures=0
            self.due=now
        if not self.pending or now<self.due:
            return
        if not data['interfaces']:
            self.retry(now)
            return
        try:
            ack=send(data)
        except (OSError,subprocess.SubprocessError):
            ack=False
        if ack:
            self.pending=False
            self.failures=0
        else:
            self.retry(now)


def main():
    stop=threading.Event()
    signal.signal(signal.SIGTERM,lambda *_:stop.set())
    signal.signal(signal.SIGINT,lambda *_:stop.set())
    reporter=Reporter()
    previous=None
    while not stop.is_set():
        now=time.monotonic()
        try:
            revision=MARKER.stat().st_mtime_ns
        except FileNotFoundError:
            revision=None
        if revision!=previous:
            previous=revision
            reporter.event(now)
        reporter.step(now)
        stop.wait(.2)


if __name__=='__main__':
    main()
