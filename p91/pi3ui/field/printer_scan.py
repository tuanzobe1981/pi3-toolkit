"""Foreground local printers. DNS-SD announcements, USB devices and a selected IPP session."""
import asyncio
import contextlib
from dataclasses import dataclass
import ipaddress
from pathlib import Path
import re
import time

import usb_printer as usb
import ipp_printer as ipp
import network_check as net


SYS=Path('/sys/bus/usb/devices')
TYPES=('_ipp._tcp','_ipps._tcp','_printer._tcp','_pdl-datastream._tcp')
RANGES=tuple(map(ipaddress.ip_network,('192.168.0.0/16','172.16.0.0/12','10.0.0.0/8','169.254.0.0/16')))


@dataclass(frozen=True)
class Record:
    name:str
    host:str
    port:int
    rp:str
    kind:str
    local:bool=False

    @property
    def ipp(self):
        return (self.kind in TYPES[:2] and bool(self.rp) and
                (self.local or self.port==631 or (self.kind==TYPES[1] and self.port==443)))


def label(s):
    # Avahi encodes service names using decimal escapes.
    b=re.sub(rb'\\([0-9]{3})',lambda m:bytes([int(m[1])%256]),s.encode())
    return ''.join(c for c in b.decode('utf8','replace') if c.isprintable())[:40]


def parse(line):
    if not line.startswith('=;') or len(line)>4096:return None
    p=line.split(';',9)
    if len(p)!=10:return None
    _,nic,family,title,kind,domain,_,ip,port,txt=p
    if family!='IPv4' or domain!='local' or kind not in TYPES:return None
    try:
        addr=ipaddress.IPv4Address(ip)
        port=int(port)
    except ValueError:return None
    if not 0<port<=65535:return None
    local=nic=='lo' and ip=='127.0.0.1' and 60000<=port<=65535 and kind==TYPES[0]
    if not local and (nic!='eth0' or not any(addr in n for n in RANGES)):return None
    path=re.search(r'(?:^|\s)"rp=([^"]*)"',txt,re.I)
    path='/'+(path[1].lstrip('/') if path else 'ipp/print')
    if not re.fullmatch(r'/[A-Za-z0-9._/-]{1,100}',path) or '..' in path or '//' in path:path=''
    # Never query arbitrary URLs or arbitrary local services advertised as printers.
    if local and path!='/ipp/print':return None
    return Record(label(title),ip,port,path,kind,local)


async def browse(kind):
    proc=await asyncio.create_subprocess_exec('/usr/bin/avahi-browse','-prtk','-d','local',kind,
        stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,stdin=asyncio.subprocess.DEVNULL,
        limit=8192,env={'LC_ALL':'C.UTF-8','PATH':'/usr/bin:/bin'})
    result=[]
    try:
        async with asyncio.timeout(3.0):
            for _ in range(512):
                row=await proc.stdout.readline()
                if not row:break
                entry=parse(row.rstrip().decode('utf8','replace'))
                if entry and entry.kind==kind:result.append(entry)
            else:return result
            if (await proc.wait())!=0:raise OSError('avahi')
    except (TimeoutError,ValueError):
        if not result:raise OSError('avahi')
    finally:
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):proc.kill()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(proc.communicate(),.8)
    return result


async def local_usb(port):
    # Check only the loopback endpoint already announced by the local printing stack.
    # An unprivileged printer announcement is insufficient to select a local listener.
    if not 60000<=port<=65535:return False
    active=await net.command('/usr/bin/systemctl','is-active','ipp-usb.service')
    if active.strip()!='active':return False
    try:
        with Path('/proc/net/tcp').open('r',encoding='ascii') as f:
            for line in f:
                fields=line.split()
                if (len(fields)>9 and fields[1]==f'0100007F:{port:04X}' and
                    fields[3]=='0A' and fields[7]=='0'):return True
    except OSError:pass
    return False


async def find(only_usb):
    groups=await asyncio.gather(*(browse(t) for t in (TYPES[:1] if only_usb else TYPES)),return_exceptions=True)
    link=net.physical('eth0').link=='up'
    entries={}
    for g in groups:
        if isinstance(g,Exception):continue
        for item in g:
            if not item.local and (not link or only_usb):continue
            if item.local and not await local_usb(item.port):continue
            k=(item.local,item.host,item.port if item.local else 0)
            if k not in entries or (item.ipp and not entries[k].ipp):
                entries[k]=item
    return sorted(entries.values(),key=lambda r:(not r.local,'canon' not in r.name.lower(),r.host,r.port)),isinstance(groups[0],Exception)


def fingerprint():
    try:
        devices=tuple(sorted(p.name for p in SYS.iterdir() if p.name[0].isdigit()))
    except OSError:devices=()
    return devices,net.read(net.SYS/'eth0'/'carrier'),net.read(net.SYS/'eth0'/'carrier_changes')


def title(index,total,local,manual):
    return (f'USB {index+1}/{total}' if manual else f'{index+1}/{total} '+('USB' if local else 'LAN'))


def brief(name):
    # Keep identifying model in the first line. Do not repeat the hostname/address.
    return re.sub(r'^(?:USB|LAN)(?:\s+\d+/\d+)?\s*·\s*','',name)[:24]


async def select(index,only_usb):
    entries,missing=await find(only_usb)
    count=usb.count()
    published=sum(e.local for e in entries)
    capable=[i for i in range(count) if usb.ipp_capable(i)] if published else []
    hide=bool(published and len(capable)==published)
    if hide:count=usb.count(legacy_only=True)
    if not hide:
        entries=[e for e in entries if not e.local]
    total=min(100,count+len(entries))
    if not total:
        if only_usb:return 0,'warn',['Chưa thấy máy in USB','Bật nguồn, kiểm tra cáp USB','Đang chờ kết nối...']
        return 0,'warn',['Chưa tìm thấy máy in','Kiểm tra nguồn và dây USB / LAN',
            'Máy photo cần bật chức năng in',
            'Kiểm tra Avahi trên Pi' if missing else 'Máy in có thể chưa bật Bonjour',
            'Chọn cổng → LAN để nhập IP','Vẫn đang chờ kết nối...']
    i=min(max(index,0),total-1)
    if i<count:
        ix,status,rows=await asyncio.to_thread(usb.describe,i,legacy_only=hide)
        if i!=ix or not rows:return 0,'warn',['USB vừa thay đổi','Chạm Quét máy in']
        local=True
    else:
        d=entries[i-count]
        local=d.local
        if d.ipp:
            _,status,rows=await ipp.describe_advertised(d.host,d.port,d.rp,d.kind==TYPES[1],local)
            if status=='error' and rows[0] in ('LAN · Máy in IPP','USB · Máy in IPP'):
                rows=[d.name]+list(rows[1:])
        else:
            status='warn'
            rows=[d.name,'Đã phát hiện qua mạng LAN',d.host,'Chưa có trạng thái IPP',
                'Chọn cổng → LAN để thử bằng IP','Kiểm tra IPP trên máy in']
    result=[(title(i,total,local,only_usb)+' · '+brief(rows[0]))[:36]]+list(rows[1:6])
    if local:
        result=[v.replace('127.0.0.1','USB') for v in result]
    return i,status,result


async def watch(index,only_usb,publish):
    prior=None
    while True:
        stamp=fingerprint()
        if prior!=stamp:
            publish('busy',0,['Đang tìm máy in USB...' if only_usb else 'Đang quét máy in...'])
            if prior is not None:index=0
        try:
            i,st,rows=await select(index,only_usb)
        except (OSError,ValueError,IndexError,asyncio.TimeoutError):
            i,st,rows=0,'warn',['Chưa đọc được máy in','Kiểm tra cáp và nguồn']
        if fingerprint()!=stamp:
            prior=stamp
            continue
        publish(st,i,rows)
        prior=stamp
        index=i
        until=time.monotonic()+(4 if only_usb else 8)
        while time.monotonic()<until and fingerprint()==stamp:
            await asyncio.sleep(.55)
