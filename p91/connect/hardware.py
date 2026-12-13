"""Read-only Linux inventory for Pi Connect. No mount, device execution or ARP request."""
import copy
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import threading
import time

SYS = Path('/sys')
PROC = Path('/proc')
ENV = {'PATH':'/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL':'C.UTF-8'}
NIC = re.compile(r'[A-Za-z0-9][a-zA-Z0-9._-]{0,14}')
PORT = re.compile(r'[1-9][0-9]*-[1-9][0-9]*(?:\.[1-9][0-9]*)*')
KIND = {
    'storage':('Lưu trữ USB','files'), 'printer':('Máy in','printer'),
    'scanner':('Máy quét','scanner'), 'webcam':('Webcam','camera'),
    'wifi':('Wi-Fi USB','network'), 'ethernet':('LAN USB','network'),
    'serial':('Cổng nối tiếp','serial'), 'phone':('Điện thoại / thiết bị di động','connect'),
    'audio':('Âm thanh / micro','audio'), 'hub':('Bộ chia USB','devices'),
    'hid':('Thiết bị nhập','devices'), 'unknown':('Chưa nhận dạng','devices')
}

def _clean(s, limit=96):
    return ' '.join(''.join(c if c.isprintable() else ' ' for c in s).split())[:limit]

def read(p, n=256):
    try:
        with p.open('rb') as f:
            return _clean(f.read(n).decode('utf-8','replace'))
    except OSError:
        return ''

def _link(p):
    try:
        return _clean(os.path.basename(os.readlink(p)))
    except OSError:
        return ''

def _children(p):
    try: return sorted(p.iterdir())[:512]
    except OSError: return []

def _real(p):
    try:return p.resolve(strict=True)
    except (OSError,RuntimeError):return None

def _id(p):
    val=read(p).lower()
    return val if re.fullmatch('[0-9a-f]{4}',val) else ''

def _usb_parent(path):
    return next((d for d in (path,*path.parents) if PORT.fullmatch(d.name)),None) if path else None

def _internal_lan(usb,driver):
    # The original Pi 3B+ LAN7800 is behind the internal USB hub, not a spare USB port.
    if not usb or driver not in ('lan78xx','smsc95xx'):return False
    return bool(re.fullmatch(r'\d+-1\.1(?:\.1)?',usb.name) and _id(usb/'idVendor')=='0424'
                and _id(usb/'idProduct') in ('7800','ec00'))

def _wireless(p):
    return (p/'wireless').exists() or (p/'phy80211').exists() or read(p/'uevent').find('DEVTYPE=wlan')>=0

def _tether(driver,usb):
    if driver in ('rndis_host','ipheth'):return True
    return (driver in ('cdc_ncm','cdc_ether') and usb is not None and
            (_id(usb/'idVendor') in ('04e8','18d1','05ac') or 'android' in read(usb/'product').lower()))

def _role(p):
    dev=_real(p/'device')
    driver=_link(p/'device/driver')
    usb=_usb_parent(dev)
    if not dev:return 'other',driver
    if _wireless(p):
        return ('usb_wifi' if usb else 'builtin_wifi'),driver
    if _tether(driver,usb):return 'tether',driver
    if read(p/'type')!='1':return 'other',driver
    if not usb or _internal_lan(usb,driver):return 'builtin_lan',driver
    return 'usb_lan',driver

def _leaves(category,match):
    result={}
    for p in _children(SYS/'class'/category):
        if not re.fullmatch(match,p.name):continue
        dev=_usb_parent(_real(p/'device'))
        if dev:result.setdefault(dev.name,[]).append(p.name)
    return result

def _classify(display,vid,pid,drivers,classes,netnames,serial_nodes):
    words=display.casefold()
    ids={r[0] for r in classes}
    guesses=[]
    def add(k,label=''):
        if k not in [c[0] for c in guesses]: guesses.append((k,label))
    if '09' in ids or 'hub' in drivers:add('hub')
    if ('07' in ids or 'usblp' in drivers):add('printer')
    barcode=bool(re.search(r'bar ?code|qr[- ]?code|honeywell voyager',words))
    if ('06' in ids and ('scan' in words or 'document' in words)) or ('scanner' in words and not barcode and '03' not in ids):add('scanner')
    if '08' in ids or drivers.intersection(('uas','usb-storage')):
        label='Đầu đọc thẻ' if re.search(r'card.reader|sd.reader|multi.card',words) else (
               'Ổ SSD USB' if re.search(r'\bssd\b',words) else 'Ổ HDD USB' if re.search(r'\bhdd\b',words) else '')
        add('storage',label)
    if '0e' in ids or 'uvcvideo' in drivers:add('webcam')
    if (vid=='18d1' and pid in ('2d00','2d01','2d02','2d03','2d04','2d05') or
        any(d in drivers for d in ('rndis_host','ipheth')) or
        re.search(r'\bandroid\b|\bmtp\b|galaxy|pixel phone|iphone',words)):
        add('phone')
    for name in netnames:
        role,_=_role(SYS/'class/net'/name)
        add({'usb_wifi':'wifi','tether':'phone'}.get(role,'ethernet'))
    if 'e0' in ids and any('bluetooth' in d or d=='btusb' for d in drivers):add('unknown','Bluetooth')
    if (serial_nodes or drivers.intersection(('cdc_acm','cp210x','ftdi_sio','ch341','pl2303','usbserial','option')) or
        vid in ('303a','2341','2a03')):
        detail=next((label for b,label in [
            ('esp32' in words or vid=='303a','Espressif / ESP32'),('arduino' in words or vid in ('2341','2a03'),'Arduino'),
            (re.search(r'rs[ -]?485',words),'USB RS485'),(re.search(r'rs[ -]?232',words),'USB RS232') ] if b),'USB UART / Serial')
        add('serial',detail)
    if '01' in ids or 'snd-usb-audio' in drivers:
        add('audio','Micro USB' if 'microphone' in words else '')
    if '03' in ids or 'usbhid' in drivers:
        keys={cl[2] for cl in classes if cl[0:2]==('03','01')}
        detail='Máy đọc mã vạch' if barcode else {
            frozenset(('01',)):'Bàn phím',frozenset(('02',)):'Chuột',frozenset(('01','02')):'Bàn phím và chuột'
        }.get(frozenset(keys),'Thiết bị nhập HID')
        add('hid',detail)
    return guesses or [('unknown','')]

def usb_inventory():
    root=SYS/'bus/usb/devices'
    net=_leaves('net',NIC.pattern)
    tty=_leaves('tty',r'tty(?:USB|ACM)\d+')
    webcam=_leaves('video4linux',r'video\d+')
    result=[]
    for p in _children(root):
        port=p.name
        if not PORT.fullmatch(port):continue
        number=read(p/'devnum')
        if not number.isdecimal():continue
        vid,pid=_id(p/'idVendor'),_id(p/'idProduct')
        if not vid or not pid:continue
        model,maker=read(p/'product'),read(p/'manufacturer')
        classes=[];drivers=set();parts=[]
        for interface in _children(p):
            if not re.fullmatch(re.escape(port)+r':\d+\.\d+',interface.name):continue
            cl=tuple(read(interface/('bInterface'+name)).lower() for name in ('Class','SubClass','Protocol'))
            classes.append(cl)
            driver=_link(interface/'driver')
            if driver:drivers.add(driver)
            part=read(interface/'interface')
            if part:parts.append(part)
        if any(_internal_lan(p,d) for d in drivers):continue
        # Do not report the on-board Pi hub as a removable accessory.
        if port.split('-',1)[-1] in ('1','1.1') and vid=='0424' and pid in ('2512','2514','2517','9514'):continue
        if read(p/'bDeviceClass')=='09':classes.append(('09','',''))
        interfaces=net.get(port,[])[:16]
        nodes=['/dev/'+n for n in tty.get(port,[])[:16]]
        choices=_classify(' '.join([model,maker,*parts]),vid,pid,drivers,classes,interfaces,nodes)
        kind,label=choices[0]
        label=label or KIND[kind][0]
        power=None
        try: power='self' if int(read(p/'bmAttributes'),16)&64 else 'bus'
        except ValueError:pass
        denied=read(p/'authorized')=='0'
        status='blocked' if denied else 'driver' if drivers else 'detected'
        error='Thiết bị chưa được Linux cho phép.' if denied else (
            'Chưa thấy driver gắn với giao diện USB.' if not drivers else '')
        serial=read(p/'serial')
        if read(p/'devnum')!=number:continue
        result.append(dict(port=port,kind=kind,label=label,kinds=[k for k,l in choices],app=KIND[kind][1],
                           name=model or label,maker=maker,model=model,vid=vid,pid=pid,serial=serial,
                           driver=', '.join(sorted(drivers)),interfaces=interfaces,serial_nodes=nodes,
                           video_nodes=['/dev/'+n for n in webcam.get(port,[])[:16]],power=power,
                           status=status,error=error,speed=read(p/'speed'),max_power=read(p/'bMaxPower')))
        if len(result)>=64:break
    return result

def _query(args,required=False):
    try:
        p=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                         cwd='/',env=ENV,check=True,timeout=2,encoding='utf-8',errors='replace')
        if len(p.stdout)>512*1024:raise ValueError
        return p.stdout
    except (OSError, subprocess.SubprocessError,ValueError):
        if required:raise ValueError('Không đọc được trạng thái mạng.') from None
        return ''

def ip_rows(*args,required=False):
    try:
        rows=json.loads(_query(['/usr/sbin/ip','-4','-j',*args],required))
        if not isinstance(rows,list) or not all(isinstance(r,dict) for r in rows):raise ValueError
        return rows
    except ValueError:
        if required:raise ValueError('Không đọc được bảng mạng IPv4.') from None
        return []

def conflicts(rows):
    result=[];segments=[]
    for row in rows:
        for cidr in row['ipv4']:
            net=ipaddress.IPv4Interface(cidr).network
            if net.is_link_local:continue
            for name,other in segments:
                if name!=row['ifname'] and other.overlaps(net):
                    result.append(f"{name} ({other}) ∩ {row['ifname']} ({net})")
            segments.append((row['ifname'],net))
    return result[:16]

def _ap(name):
    output=_query(['/usr/sbin/iw','dev',name,'info'])
    if output:return bool(re.search(r'^\s*type AP\s*$',output,re.M))
    uid=_query(['/usr/bin/nmcli','-g','GENERAL.CON-UUID','device','show',name]).strip()
    if re.fullmatch(r'[0-9a-fA-F-]{36}',uid):
        return _query(['/usr/bin/nmcli','-g','802-11-wireless.mode','connection','show','uuid',uid]).strip()=='ap'
    return False

def network_snapshot(strict=False):
    addresses=ip_rows('addr','show',required=strict)
    routes=ip_rows('route','show','table','main',required=strict)
    defaults={r.get('dev') for r in routes if r.get('dst')=='default'}
    # Route selection by kernel only. This does not send traffic.
    targets=[ip_rows('route','get',addr) for addr in ('1.1.1.1','9.9.9.9')]
    selected=[t[0].get('dev') if len(t)==1 else None for t in targets]
    route=selected[0] if selected[0]==selected[1] else None
    rows=[]
    for p in _children(SYS/'class/net'):
        if not NIC.fullmatch(p.name) or p.name=='lo':continue
        role,driver=_role(p)
        ips=[]
        for row in addresses:
            if row.get('ifname')!=p.name:continue
            for item in row.get('addr_info',[]):
                if item.get('family')!='inet':continue
                try:ips.append(str(ipaddress.IPv4Interface((item['local'],item['prefixlen']))))
                except (KeyError,ValueError,TypeError):
                    if strict:raise ValueError('Địa chỉ IPv4 không hợp lệ.') from None
        rows.append(dict(ifname=p.name,role=role,mac=read(p/'address'),driver=driver,
                         link=read(p/'carrier')=='1',ipv4=ips,default=p.name in defaults,selected=route==p.name,
                         ap=bool(role=='builtin_wifi' and ips and _ap(p.name))))
    connected=_query(['/usr/bin/nmcli','-g','CONNECTIVITY','general','status']).strip().lower()
    return dict(network=rows,route=route,conflicts=conflicts(rows),
                internet=connected if connected in ('none','portal','limited','full') else 'unknown')

_last_cpu=None
def system_stats():
    global _last_cpu
    stats=dict(cpu_pct=None,ram_available_mib=None,ram_total_mib=None,temp_c=None,undervoltage=None,under_seen=None)
    try:
        fields=[int(v) for v in read(PROC/'stat').split()[1:9]]
        point=sum(fields),fields[3]+fields[4]
        if _last_cpu and point[0]>_last_cpu[0]:
            pct=100*(1-(point[1]-_last_cpu[1])/(point[0]-_last_cpu[0]))
            if 0<=pct<=100:stats['cpu_pct']=round(pct,1)
        _last_cpu=point
    except (ValueError,IndexError):pass
    try:
        with (PROC/'meminfo').open() as f:data=f.read(4096)
        for field,name in [('MemTotal','ram_total_mib'),('MemAvailable','ram_available_mib')]:
            item=re.search('^'+field+r':\s+(\d+) kB',data,re.M)
            if item:stats[name]=int(item[1])//1024
    except OSError:pass
    try:stats['temp_c']=round(int(read(SYS/'class/thermal/thermal_zone0/temp'))/1000,1)
    except ValueError:pass
    for directory in _children(SYS/'class/hwmon'):
        if read(directory/'name') in ('raspberrypi_hwmon','rpi_volt','raspberrypi-hwmon'):
            alarm=read(directory/'in0_lcrit_alarm')
            if alarm in ('1','0'):stats['undervoltage']=alarm=='1'
    if os.access('/usr/bin/vcgencmd',os.X_OK):
        flag=re.fullmatch(r'throttled=0x([0-9a-fA-F]{1,8})',_query(['/usr/bin/vcgencmd','get_throttled']).strip())
        if flag:
            mask=int(flag[1],16)
            stats.update(undervoltage=bool(mask&1),under_seen=bool(mask&0x10000))
    return stats

_lock=threading.Lock()
_cache=None
_expires=0.
_generation=0

def generation():
    # Read-only invalidation hint for the display. Never wait on probes here.
    return _generation

def snapshot():
    global _cache,_expires
    with _lock:
        if not _cache or time.monotonic()>=_expires:
            _cache=dict(usb=usb_inventory(),system=system_stats(),**network_snapshot())
            _expires=time.monotonic()+2
        return copy.deepcopy(_cache)

def invalidate():
    global _expires,_generation
    with _lock:
        _expires=0.
        _generation+=1

def watch(callback=None):
    """Observe kernel events, bounded and coalesced. Fallback is snapshot TTL, no polling thread."""
    stop=threading.Event()
    def run():
        try:
            with socket.socket(socket.AF_NETLINK,socket.SOCK_DGRAM|socket.SOCK_CLOEXEC,15) as s:
                s.bind((0,1))
                s.settimeout(1)
                while not stop.is_set():
                    try:data,origin=s.recvfrom(4096)
                    except socket.timeout:continue
                    if origin[0]!=0 or not any(p in data.split(b'\0') for p in (
                        b'SUBSYSTEM=usb',b'SUBSYSTEM=net',b'SUBSYSTEM=tty',b'SUBSYSTEM=block',b'SUBSYSTEM=video4linux')):continue
                    if stop.wait(.18):return
                    invalidate()
                    if callback:
                        try:callback()
                        except Exception:pass
        except (AttributeError,OSError):pass
    threading.Thread(target=run,name='pi-hardware',daemon=True).start()
    return stop

# No active discovery. Accept a single gratuitous announcement on an otherwise
# isolated, dedicated Pi Ethernet jack. Never invoke the camera or change routes.
_hint_lock=threading.Lock()
_hint={'status':'idle','ip':'','ifname':'','seconds':0}

def camera():
    with _hint_lock:return dict(_hint)

def _publish(status,device='',addr='',seconds=0):
    with _hint_lock:_hint.update(status=status,ip=addr,ifname=device,seconds=seconds)

def _private(addr):
    return any(addr in ipaddress.IPv4Network(net) for net in
               ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')) or (
               ipaddress.IPv4Address('169.254.1.0')<=addr<=ipaddress.IPv4Address('169.254.254.255'))

def _isolated(device):
    p=SYS/'class/net'/device
    if read(p/'carrier')!='1' or (p/'master').exists() or (p/'bridge').exists():raise ValueError
    if int(read(p/'flags'),16)&0x0d00:raise ValueError
    own=bytes.fromhex(read(p/'address').replace(':',''))
    if len(own)!=6 or own==bytes(6) or own[0]&1:raise ValueError
    local=set();others=set()
    for row in ip_rows('addr','show',required=True):
        for a in row.get('addr_info',[]):
            if a.get('family')!='inet':continue
            if row['ifname']==device:raise ValueError
            local.add(ipaddress.IPv4Address(a['local']))
    with (PROC/'net/route').open() as f:
        next(f)
        for line in f:
            parts=line.split()
            if parts[0]==device and int(parts[3],16)&1:raise ValueError
    if (PROC/'net/ipv6_route').exists():
        with (PROC/'net/ipv6_route').open() as f:
            for line in f:
                parts=line.split()
                if parts[-1]==device and int(parts[8],16)&1:
                    dst=ipaddress.IPv6Address(int(parts[0],16))
                    if int(parts[4],16) or not (dst.is_link_local or dst.is_multicast):raise ValueError
    with (PROC/'net/arp').open() as f:
        next(f)
        for line in f:
            parts=line.split()
            if parts[-1]==device and int(parts[2],16)&2:others.add(bytes.fromhex(parts[3].replace(':','')))
    if len(others)>1:raise ValueError
    return own,local,others

class _Observation:
    def __init__(self,device,start):
        self.device=device;self.start=start;self.ip=None;self.peers=set();self.own=None
    def verify(self,local):
        own,self.local,others=local
        if self.own and own!=self.own:raise ValueError
        self.own=own;self.peers.update(others)
        if len(self.peers)>1 or self.ip in self.local:raise ValueError
    def notice(self,b,origin):
        dev,proto,direction,family,mac=origin
        if (dev!=self.device or proto!=0x806 or direction!=1 or family!=1 or len(mac)!=6 or
            mac==self.own or mac==bytes(6) or mac[0]&1):return
        self.peers.add(mac)
        if len(self.peers)>1:raise ValueError
        if (len(b)<28 or b[:7]!=b'\0\1\x08\0\6\4\0' or b[7] not in (1,2)
            or b[8:14]!=mac or b[14:18]!=b[24:28] or b[14:18]==bytes(4)):return
        ip=ipaddress.IPv4Address(b[14:18])
        if ip in self.local or not _private(ip) or (self.ip and self.ip!=ip):raise ValueError
        self.ip=ip

def _observe(device,stop):
    obs=_Observation(device,time.monotonic())
    obs.verify(_isolated(device))
    with socket.socket(socket.AF_PACKET,socket.SOCK_DGRAM|socket.SOCK_CLOEXEC,0) as s:
        s.bind((device,0x806));s.settimeout(.25)
        due=0.;packets=0
        while not stop.is_set():
            now=time.monotonic()
            if now>=obs.start+60:
                obs.verify(_isolated(device))
                s.setblocking(False)
                try:s.recv(1,socket.MSG_PEEK)
                except BlockingIOError:pass
                else:raise ValueError
                _publish('hint' if obs.ip else 'silent',device,str(obs.ip or ''))
                return
            if now>=due:
                obs.verify(_isolated(device))
                _publish('listening',device,seconds=60-int(now-obs.start))
                due=now+1
            try:b,origin=s.recvfrom(64)
            except socket.timeout:continue
            packets+=1
            if packets>256:raise ValueError
            if time.monotonic()<obs.start+60:obs.notice(b,origin)

def watch_camera():
    """Run on the privileged local side only. Returns an Event to stop monitoring."""
    stop=threading.Event()
    def run():
        previous=None;check=0;recheck=0.;devices=[]
        while not stop.is_set():
            if time.monotonic()>=check:
                devices=[p for p in _children(SYS/'class/net') if NIC.fullmatch(p.name) and _role(p)[0]=='builtin_lan']
                check=time.monotonic()+3
            p=devices[0] if len(devices)==1 else None
            name=p.name if p else ''
            ident=(name,read(p/'ifindex')) if p and read(p/'carrier')=='1' else None
            if not ident:
                previous=None;_publish('idle' if p else 'unavailable',name)
            elif ident!=previous:
                previous=ident
                try:_observe(name,stop)
                except (ValueError,KeyError,IndexError,StopIteration):_publish('conflict',name)
                except (AttributeError,OSError,TypeError):_publish('unavailable',name)
            elif camera()['status']=='hint' and time.monotonic()>=recheck:
                try:_isolated(name)
                except Exception:_publish('conflict',name)
                recheck=time.monotonic()+3
            if not ident or camera()['status']!='hint':recheck=0.
            stop.wait(.3)
        _publish('idle')
    threading.Thread(target=run,name='pi-link-hints',daemon=True).start()
    return stop
