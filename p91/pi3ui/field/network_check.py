"""On-demand diagnostics for the Pi's own eth0 and wlan0. No network configuration writes."""
import asyncio
import contextlib
from dataclasses import dataclass
import ipaddress
import json
from pathlib import Path
import re
import secrets
import socket
import ssl
import struct
import time

SYS = Path('/sys/class/net')
TARGET = 'speed.cloudflare.com'
HOST = 'one.one.one.one'
IFACES = ('eth0','wlan0')
MIB = 1024*1024
DL, UL = 6*MIB, 2*MIB
NOW = time.monotonic


@dataclass
class Info:
    nic: str
    link: str = 'absent'
    mac: str = ''
    addr: str = ''
    prefix: int = 0
    gateway: str = ''
    dns: tuple = ()
    dhcp: str = 'Chưa rõ'
    speed: str = ''
    duplex: str = ''
    ssid: str = ''
    signal: str = ''
    band: str = ''
    counters: tuple = (0,0,0,0)
    changes: str = ''

    @property
    def online(self):
        return self.link == 'up' and bool(self.addr) and not ipaddress.IPv4Address(self.addr).is_link_local

    @property
    def key(self):
        return (self.nic,self.link,self.changes,self.addr,self.prefix,self.gateway,self.dns,self.ssid)


def read(p, default=''):
    try:
        return p.read_text().strip()
    except (OSError,UnicodeError):
        return default


def num(x):
    return int(x) if x.isdigit() else 0


def physical(nic):
    if nic not in IFACES:
        raise ValueError()
    p = SYS/nic
    x = Info(nic)
    if not p.is_dir():
        return x
    x.changes = read(p/'carrier_changes')
    x.mac = read(p/'address').upper()
    x.counters = tuple(num(read(p/'statistics'/f)) for f in
                    ('rx_bytes','tx_bytes','rx_errors','tx_errors'))
    carrier = read(p/'carrier')
    x.link = {'1':'up','0':'down'}.get(carrier,'disabled')
    if nic == 'eth0' and x.link == 'up':
        rate = num(read(p/'speed'))
        x.speed = f'{rate} Mb/s' if rate else 'Chưa rõ tốc độ'
        x.duplex = {'full':'Song công toàn phần', 'half':'Bán song công'}.get(read(p/'duplex'),'')
    return x


async def command(*args, seconds=1.7):
    """All arguments are fixed identifiers or a validated IPv4 gateway."""
    try:
        proc = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE,
             stderr=asyncio.subprocess.DEVNULL, stdin=asyncio.subprocess.DEVNULL,
             env={'LC_ALL':'C','PATH':'/usr/sbin:/usr/bin:/sbin:/bin'})
    except OSError:
        return ''
    try:
        data, _ = await asyncio.wait_for(proc.communicate(), seconds)
        return data[:65536].decode('utf-8','replace') if proc.returncode == 0 else ''
    except TimeoutError:
        return ''
    finally:
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()


def v4(value):
    try:
        a=ipaddress.IPv4Address(value)
        return '' if a.is_unspecified or a.is_multicast or a.is_loopback or a.is_reserved else str(a)
    except ValueError:
        return ''


def parse(x, addr, routes, nm, wifi=''):
    try:
        links=json.loads(addr)
        vals = [a for d in links if d.get('ifname')==x.nic for a in d.get('addr_info',[])
            if a.get('family')=='inet' and v4(a.get('local','')) and 'tentative' not in a.get('flags',[])]
        if vals:
            a = min(vals,key=lambda a:ipaddress.IPv4Address(a['local']).is_link_local)
            x.addr = a['local']
            x.prefix = int(a['prefixlen'])
            if not 0<=x.prefix<=32:
                raise ValueError()
            if a.get('dynamic') or 'dynamic' in a.get('flags',[]):
                x.dhcp='Động'
    except (AttributeError,TypeError,KeyError,ValueError):
        x.addr=''
    try:
        rr=[r for r in json.loads(routes) if r.get('dev')==x.nic and
            r.get('dst') in ('default','0.0.0.0/0') and v4(r.get('gateway',''))]
        if rr:
            x.gateway=min(rr,key=lambda r:int(r.get('metric',0)))['gateway']
    except (ValueError,TypeError,KeyError,AttributeError):
        pass
    x.dns=tuple(dict.fromkeys(v4(match) for match in re.findall(
             r'^IP4\.DNS(?:\[\d+\])?:\s*([\d.]+)',nm,re.M) if v4(match)))[:2]
    if re.search(r'^DHCP4\.OPTION.*(?:dhcp_server_identifier|dhcp_lease_time)',nm,re.M):
        x.dhcp='DHCP'
    ssid=re.search(r'^\s*SSID: (.+)$',wifi,re.M)
    if ssid:
        x.ssid=''.join(c for c in ssid[1] if c.isprintable())[:29]
    db=re.search(r'signal:\s*(-?[\d.]+) dBm',wifi)
    if db:x.signal=db[1]+' dBm'
    hz=re.search(r'freq:\s*(\d+)',wifi)
    if hz:x.band=hz[1]+' MHz'
    speed=re.search(r'tx bitrate:\s*([\d.]+) MBit/s',wifi)
    if speed:x.speed=speed[1]+' Mb/s'
    return x


async def sample(nic):
    x=physical(nic)
    if x.link!='up':
        return x
    tasks=[command('/usr/sbin/ip','-j','-4','addr','show','dev',nic),
           command('/usr/sbin/ip','-j','-4','route','show','default','dev',nic),
           command('/usr/bin/nmcli','-t','-f','IP4.DNS,DHCP4.OPTION','device','show',nic)]
    if nic=='wlan0':
        tasks.append(command('/usr/sbin/iw','dev',nic,'link'))
    return parse(x,*await asyncio.gather(*tasks))


def bound(x, kind):
    # If binding fails do not retry on the OS default route (possibly the other interface).
    if x.nic not in IFACES or not x.online:
        raise ValueError('no source')
    sock=socket.socket(socket.AF_INET,kind)
    try:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,x.nic.encode()+b'\0')
        if sock.getsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,16).rstrip(b'\0') != x.nic.encode():
            raise OSError('wrong interface')
        sock.bind((x.addr,0))
        sock.setblocking(False)
        return sock
    except BaseException:
        sock.close()
        raise


def skip_label(b,p):
    while p<len(b):
        n=b[p]
        if n==0:return p+1
        if n & 192 == 192 and p+1<len(b):return p+2
        if n>63:break
        p+=n+1
    raise ValueError()


def reply(data,ident,question):
    tid,flags,q,a,_,_=struct.unpack_from('!6H',data)
    if (tid!=ident or not flags&0x8000 or flags&0x020f or q!=1 or
            data[12:12+len(question)]!=question):
        return ''
    p=12+len(question)
    for _ in range(min(32,a)):
        p=skip_label(data,p)
        typ,cl,_,size=struct.unpack_from('!HHIH',data,p)
        p+=10
        if p+size>len(data):return ''
        if typ==cl==1 and size==4:
            ip=ipaddress.IPv4Address(data[p:p+4])
            if ip.is_global and not ip.is_multicast:return str(ip)
        p+=size
    return ''


async def resolve(x):
    """Query only the DNS server(s) associated with the selected interface."""
    question=b''.join(bytes([len(p)])+p.encode() for p in TARGET.split('.'))+b'\x00\x00\x01\x00\x01'
    loop=asyncio.get_running_loop()
    for addr in x.dns:
        ident=secrets.randbits(16)
        raw=struct.pack('!6H',ident,0x100,1,0,0,0)+question
        try:
            async with asyncio.timeout(1.3):
                with bound(x,socket.SOCK_DGRAM) as s:
                    await loop.sock_connect(s,(addr,53))
                    await loop.sock_sendall(s,raw)
                    data=await loop.sock_recv(s,4096)
                    ip=reply(data,ident,question)
                    if ip:return ip,addr
        except (OSError,ValueError,struct.error):
            pass
    return '',''


async def gateway_time(x):
    if not x.gateway:return ''
    text=await command('/usr/bin/ping','-n','-4','-I',x.nic,'-c','1','-W','1',x.gateway)
    t=re.search(r'time([=<])([\d.]+)\s*ms',text)
    return ('<' if t[1]=='<' else '')+t[2]+' ms' if t else 'Không đáp ping'


async def tls(x,ip,host):
    s=bound(x,socket.SOCK_STREAM)
    try:
        await asyncio.get_running_loop().sock_connect(s,(ip,443))
        return await asyncio.open_connection(sock=s,ssl=ssl.create_default_context(),
                    server_hostname=host,ssl_handshake_timeout=3,ssl_shutdown_timeout=.3)
    except BaseException:
        s.close()
        raise


async def reach(x):
    # Independent of local DNS. A failed test does not prove a bad cable or no Internet.
    try:
        async with asyncio.timeout(3.5):
            _,w=await tls(x,'1.1.1.1',HOST)
            w.close()
            return True
    except (OSError,ValueError):
        return False


async def transfer(x,ip,upload=False):
    count=UL if upload else DL
    method,path=('POST','/__up') if upload else ('GET','/__down?bytes='+str(count))
    async with asyncio.timeout(22):
        r,w=await tls(x,ip,TARGET)
        try:
            hdr=(f'{method} {path} HTTP/1.1\r\nHost: {TARGET}\r\nConnection: close\r\n'
                 'Accept-Encoding: identity\r\nCache-Control: no-cache\r\n')
            if upload:hdr+=f'Content-Length: {count}\r\nContent-Type: application/octet-stream\r\n'
            start=NOW()
            w.write((hdr+'\r\n').encode())
            if upload:
                block=bytes(65536)
                for i in range(0,count,len(block)):
                    w.write(block[:count-i])
                    await w.drain()
            await w.drain()
            response=await r.readuntil(b'\r\n\r\n')
            if not re.match(rb'HTTP/1\.[01] 2[0-9]{2} ',response):
                raise ValueError('test refused')
            if not upload:
                if b'text/html' in response.lower():raise ValueError()
                chunked=b'transfer-encoding: chunked' in response.lower()
                remain=count
                while remain:
                    n=remain
                    if chunked:
                        raw=await r.readline()
                        if len(raw)>80:raise ValueError()
                        n=int(raw.partition(b';')[0],16)
                        if not 0<n<=remain:raise ValueError()
                    remain-=n
                    while n:
                        data=await r.read(min(n,65536))
                        if not data:raise ValueError('short transfer')
                        n-=len(data)
                    if chunked and await r.readexactly(2)!=b'\r\n':raise ValueError()
            return round(count*8/1e6/max(.001,NOW()-start),2)
        finally:
            w.close()


def rows(x,ping='',dns=None,https=None,detail=False):
    if detail:
        rx,tx,bad_rx,bad_tx=x.counters
        mask=ipaddress.IPv4Network('0.0.0.0/'+str(x.prefix)).netmask if x.addr else '—'
        return ['MAC   '+(x.mac or '—'),'Mặt nạ   '+str(mask),
                'Cấp IP   '+x.dhcp,'Đã nhận   %.2f MiB'%(rx/MIB),
                'Đã gửi   %.2f MiB'%(tx/MIB),f'Lỗi RX {bad_rx} · TX {bad_tx}']
    wifi=x.nic=='wlan0'
    if x.link!='up':
        first={'absent':'Không thấy cổng mạng','disabled':'Cổng chưa sẵn sàng'}.get(
            x.link, 'Chưa kết nối Wi-Fi' if wifi else 'Chưa có liên kết LAN')
        return [first, 'Chọn Đổi Wi-Fi để kết nối' if wifi else 'Kiểm tra cáp và đầu bên kia',
                'IP   —','Gateway   —','DNS   —','Internet   Chưa kiểm tra']
    if wifi:
        top=['Wi-Fi   '+(x.ssid or 'Đã kết nối'),
             ' · '.join(y for y in [x.signal,x.band,x.speed] if y) or 'Chưa đọc được sóng']
    else:
        top=['LAN   Đã có liên kết',' · '.join(y for y in [x.speed,x.duplex] if y)]
    if not x.online:
        return top+['IP   '+(x.addr+' · Tự gán' if x.addr else 'Đang chờ cấp IPv4'),
                    'Gateway   —','DNS   —','Internet   Chưa kiểm tra']
    top+=['IP   '+x.addr+'/'+str(x.prefix)]
    gw=(x.gateway+(' · '+ping if ping else '')) if x.gateway else 'Chưa có'
    dn=(dns if dns else x.dns[0])+(' · OK' if dns else ' · Chưa đáp' if dns=='' else '') if x.dns else 'Chưa có'
    net='Đang kiểm tra' if https is None else ('Có kết nối' if https else 'Chưa xác minh')
    return top+['Gateway   '+gw,'DNS   '+dn,'Internet   '+net]


async def check(x, speed, publish):
    ping,(ip,dns),ok=await asyncio.gather(gateway_time(x),resolve(x),reach(x))
    info=rows(x,ping,dns,ok)
    if not speed:
        publish('ok' if ok and dns else 'warn',0,info)
        return
    if not ip:
        publish('warn',0,info[:5]+['Cần DNS để đo tốc độ'])
        return
    report=[info[0],info[2],info[3],'Tải xuống   Đang đo...','Tải lên   Đang chờ','Cloudflare · 8 MiB dữ liệu thử']
    publish('busy',0,report.copy())
    done=0
    for up in (False,True):
        n=4 if up else 3
        title='Tải lên' if up else 'Tải xuống'
        report[n]=title+'   Đang đo...'
        publish('busy',0,report.copy())
        try:
            rate=await transfer(x,ip,up)
            report[n]=title+('   %.2f Mb/s'%rate).replace('.',',')
            done+=1
        except (OSError,ValueError,asyncio.IncompleteReadError,asyncio.LimitOverrunError):
            report[n]=title+'   Không đo được'
    report[5]='Cloudflare · Kết quả tại thời điểm đo' if done else 'Kiểm tra DNS, mạng và giờ Pi'
    publish('ok' if done==2 else 'warn',0,report)


async def monitor(page,speed,publish):
    nic='wlan0' if page=='wifi' else 'eth0'
    current=None
    task=None
    next_sample=next_check=0.
    tested=False
    cached=None
    def fresh(status,index,lines):
        nonlocal cached
        raw=physical(nic)
        if (raw.link,raw.changes)!=(current.link,current.changes):return
        if not speed and status in ('ok','warn'):
            cached=status,index,lines
        publish(status,index,lines)
    try:
        while True:
            raw=physical(nic)
            if (not current or (raw.link,raw.changes)!=(current.link,current.changes)
                    or NOW()>=next_sample):
                x=await sample(nic) if raw.link=='up' else raw
                if current and current.key!=x.key:
                    if task:
                        task.cancel()
                        await asyncio.gather(task,return_exceptions=True)
                        task=None
                    next_check=0.
                    cached=None
                    if tested:speed=False
                current=x
                next_sample=NOW()+2
                if page=='detail' and not speed:
                    publish('ok' if x.online else 'warn',0,rows(x,detail=True))
                elif not x.online:
                    publish('warn',0,rows(x))
                    speed=False
                elif NOW()>=next_check and (not task or task.done()) and not (tested and speed):
                    publish('busy',0,rows(x))
                    task=asyncio.create_task(check(x,speed,fresh))
                    next_check=NOW()+20
                    tested=True
                elif cached and not speed and (not task or task.done()):
                    state,i,lines=cached
                    fresh(state,i,rows(current)[:2]+lines[2:])
            if task and task.done():
                task.result()
                task=None
            await asyncio.sleep(.32)
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)
