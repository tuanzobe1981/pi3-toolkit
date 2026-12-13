"""One foreground local diagnostic at a time, cancelled on page exit or UI failure."""
import asyncio
import contextlib
import ipaddress
import os
from pathlib import Path
import re
import signal
import socket
import struct
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parent))
import camera
import network_check as net
import jack
import attendance
import printer_scan
import ipp_printer

RUN=Path('/run/pi3field')
MONO=time.monotonic


def atomic(p,data):
    tmp=p.with_suffix('.next')
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as out:
        out.write(data)
    tmp.replace(p)


def clean(s,limit=92):
    return ''.join(c for c in str(s) if c.isprintable()).encode()[:limit].decode('utf8','ignore')


def packet(page,status,index,lines):
    rows=[clean(row) for row in lines[:6]]
    rows+=['']*(6-len(rows))
    return (f'F6 {int(MONO()*1000)} {page} {status} {index}\n'+'\n'.join(rows)+'\n').encode()


async def top(folder):
    ssid=''
    bars=0
    next_read=0
    last=None
    while True:
        try:
            lan=net.physical('eth0').link=='up'
            wlan=net.physical('wlan0').link=='up'
            if wlan and (MONO()>=next_read or not last):
                raw=await net.command('/usr/sbin/iw','dev','wlan0','link')
                info=net.parse(net.Info('wlan0'),'[]','[]','',raw)
                ssid=clean(info.ssid,32)
                bars=sum(int(float(info.signal.split()[0]))>=v for v in (-100,-80,-68,-55)) if info.signal else 1
                if not ssid:
                    # Only the currently active connection; never ask NetworkManager to rescan.
                    text=await net.command('/usr/bin/nmcli','-t','-e','no','-f','IN-USE,SSID',
                                           'device','wifi','list','ifname','wlan0','--rescan','no')
                    ssid=next((clean(line[2:],32) for line in text.splitlines() if line.startswith('*:')),'Wi-Fi')
                next_read=MONO()+4
            if not wlan:bars=0;ssid=''
            last=wlan
            atomic(folder/'top',f'T6 {int(MONO()*1000)} {bars} {int(lan)}\n{ssid}\n'.encode())
        except (OSError,ValueError,TypeError):
            pass
        await asyncio.sleep(1)


class Controller:
    def __init__(self,folder=RUN):
        self.folder=folder
        self.work=None
        self.retiring=set()
        self.token=0
        self.page='idle'
        self.until=0.
        self.stamp=0.
        self.dirty=True
        self.status=('idle',0,[])

    def close(self):
        self.token+=1
        if self.work:
            self.work.cancel()
            self.retiring.add(self.work)
            self.work.add_done_callback(self.retiring.discard)
            self.work=None
        self.status=('idle',0,[])
        self.page='idle'
        self.dirty=True
        (self.folder/'frame').unlink(missing_ok=True)

    def command(self,data):
        if data==b'close':
            self.close()
            return
        if data==b'ping':
            if self.page!='idle' and self.until>MONO():self.until=MONO()+2.6
            return
        cam=re.fullmatch(rb'(camera|view) ([0-9]{1,2})',data)
        brand=re.fullmatch(rb'brand ([0-2])',data)
        view=re.fullmatch(rb'(direct|viewbrand) ([0-2]) ([0-9.]{7,15})\n([ -~]{1,32})\n([ -~]{1,64})',data)
        tone=re.fullmatch(rb'tone ([0-9]{1,2}|100)',data)
        printers=re.fullmatch(rb'(usb|discover) ([0-9]{1,2})',data)
        printer_ip=re.fullmatch(rb'(printer|printdirect) ([0-9.]{7,15})',data)
        clockin=re.fullmatch(rb'(clockin|clockdirect) ([0-9.]{7,15}) ([0-9]{1,5})',data)
        if clockin:page='clockin'
        elif printers or printer_ip:page='printer'
        elif cam or brand or view:page='camera'
        elif tone or data==b'jack':page='jack'
        elif data in (b'net',b'detail',b'wifi'):page=data.decode()
        elif data in (b'speed',b'speedlan'):
            page='wifi' if data==b'speed' else 'net'
            if self.page!=page and not (self.page=='detail' and page=='net'):return
        else:return
        self.close()
        self.page=page
        self.until=MONO()+2.6
        self.status=('busy',0,['Đang kiểm tra...'])
        token=self.token
        def publish(status,index,lines):
            if self.token==token:
                self.dirty=True
                self.status=(status,index,list(lines))
        previous=tuple(self.retiring)
        async def run():
            try:
                if previous:await asyncio.wait(previous)
                if token!=self.token:return
                if clockin:
                    await attendance.check(clockin[2].decode(),int(clockin[3]),clockin[1]==b'clockdirect',publish)
                elif printers:
                    await printer_scan.watch(int(printers[2]),printers[1]==b'usb',publish)
                elif printer_ip:
                    host=str(ipaddress.IPv4Address(printer_ip[2].decode()))
                    if printer_ip[1]==b'printdirect':
                        publish('busy',0,['Đang kiểm tra cáp LAN...'])
                        for _ in range(16):
                            if (await net.sample('eth0')).online:break
                            await asyncio.sleep(.2)
                        else:
                            publish('error',0,['Chưa có địa chỉ LAN','Kiểm tra cáp, nguồn và IP máy in'])
                            return
                    i,st,rows=await ipp_printer.describe(host)
                    publish(st,i,rows)
                elif page=='jack':
                    await jack.test(int(tone[1]) if tone else 0,publish)
                elif page!='camera':
                    await net.monitor(page,data in (b'speed',b'speedlan'),publish)
                elif view:
                    host=view[3].decode()
                    ipaddress.IPv4Address(host)
                    if view[1]==b'direct':
                        publish('busy',int(view[2]),['Đang kiểm tra cáp LAN...'])
                        for _ in range(16):
                            if (await net.sample('eth0')).online:break
                            await asyncio.sleep(.2)
                        else:
                            publish('error',int(view[2]),['Chưa có địa chỉ LAN','Kiểm tra cáp, nguồn và IP camera'])
                            return
                    await camera.preview_brand(int(view[2]),host,view[4].decode(),view[5].decode(),
                                               self.folder,publish)
                elif cam and cam[1]==b'view':
                    await camera.preview(int(cam[2]),self.folder,publish)
                else:
                    i,st,rows=camera.brand_description(int(brand[1])) if brand else camera.describe(int(cam[2]))
                    publish(st,i,rows)
            except Exception:
                publish('error',0,['Không hoàn tất phép thử','Kiểm tra thiết bị và kết nối'])
        self.work=asyncio.create_task(run())

    def tick(self):
        now=MONO()
        if self.page!='idle' and now>self.until:self.close()
        if self.dirty or (self.page!='idle' and now>=self.stamp+.24):
            atomic(self.folder/'state',packet(self.page,*self.status))
            self.stamp=now
            self.dirty=False

NS_NEW = getattr(socket, 'SO_TIMESTAMPNS_NEW', 64)
UCRED = struct.Struct('=iII')
NS = struct.Struct('=qq')
AUX = socket.CMSG_SPACE(UCRED.size) + socket.CMSG_SPACE(NS.size)


def trusted(aux, flags):
    if flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC):
        return False
    root = recent = False
    for level, kind, data in aux:
        if level != socket.SOL_SOCKET:
            continue
        if kind == socket.SCM_CREDENTIALS and len(data) == UCRED.size:
            pid, uid, _ = UCRED.unpack(data)
            root = pid > 0 and uid == 0
        elif kind == NS_NEW and len(data) == NS.size:
            sec, ns = NS.unpack(data)
            recent = 0 <= time.time_ns() - sec*10**9 - ns < 1_000_000_000
    return root and recent


async def main():
    ctl = Controller()
    monitor=asyncio.create_task(top(RUN))
    end = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, end.set)
    path = RUN / 'control.sock'
    path.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
        channel.setblocking(False)
        channel.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        channel.setsockopt(socket.SOL_SOCKET, NS_NEW, 1)
        channel.bind(str(path))
        os.chmod(path, 0o600)
        ctl.close()
        try:
            while not end.is_set():
                for _ in range(16):
                    try:
                        data, aux, flags, _ = channel.recvmsg(180, AUX)
                    except BlockingIOError:
                        break
                    if trusted(aux, flags):
                        ctl.command(data)
                    data = None
                ctl.tick()
                await asyncio.sleep(.02 if ctl.page!='idle' else .075)
        finally:
            monitor.cancel()
            await asyncio.gather(monitor,return_exceptions=True)
            ctl.close()
            path.unlink(missing_ok=True)
            await asyncio.gather(*ctl.retiring, return_exceptions=True)


if __name__ == '__main__':
    os.umask(0o077)
    asyncio.run(main())
