"""Private file storage, PC reports, local pictures. No media playback or recording."""
import json
import os
import re
import select
import shutil
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'field'))
from upload import Portal, private
from files import Files
from album import Album
import computer

DATA=Path('/var/lib/pi3media')
RUN=Path('/run/pi3media')
CLOCK=time.monotonic


def address_of(links):
    for label in ('wlan0','eth0'):
        for link in links:
            if (link.get('ifname')!=label or 'UP' not in link.get('flags',[]) or
                'NO-CARRIER' in link.get('flags',[]) or link.get('operstate')=='DOWN'):continue
            for item in link.get('addr_info',[]):
                if (item.get('scope')=='global' and item.get('family')=='inet' and
                    item.get('local')!='192.168.4.1' and private(item['local'])):return item['local']
    return ''

def wifi_ip():
    try:
        return address_of(json.loads(subprocess.check_output(['/usr/sbin/ip','-j','-4','addr','show'],
                            stderr=subprocess.DEVNULL,timeout=1)))
    except (OSError,KeyError,IndexError,ValueError,TypeError,subprocess.SubprocessError):return ''

def make_code(url):
    import qrcode
    qr=qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,box_size=1,border=4)
    qr.add_data(url,optimize=0)
    qr.make(fit=True)
    cells=qr.get_matrix()
    n=len(cells)
    return ('P1\n%d %d\n'%(n,n)+''.join(' '.join('1' if x else '0' for x in row)+'\n'
                                              for row in cells)).encode('ascii')

def atomic(p,data,durable=False):
    tmp=p.with_name('.'+p.name+'.tmp')
    fd=os.open(tmp,os.O_CREAT|os.O_WRONLY|os.O_TRUNC|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as f:
        os.fchmod(f.fileno(),0o600)
        f.write(data)
        if durable:
            f.flush();os.fsync(f.fileno())
    tmp.replace(p)
    if durable:
        fd=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)

class Desk:
    def __init__(self,base,run,portal=Portal,addr=wifi_ip):
        self.base,self.run,self.addr=base,run,addr
        self.code=run/'receive.pbm'
        self.files=Files(base,run,lambda:None)
        self.gallery=Album(base,run)
        self.web=portal(base/'common',lambda _:False,lambda:None)
        self.web.video_folder=base/'common'
        self.heartbeat=self.next_ip=0.
        self.web_note=self.ip=''
        self.job=ThreadPoolExecutor(max_workers=1)
        self.pending=None
        self.last_request=None

    def close_web(self):
        self.web.close()
        self.ip=self.web_note=''
        self.code.unlink(missing_ok=True)

    def pc(self,index):
        try:
            n,status,lines=computer.describe(index,self.base/'common')
        except Exception:
            n,status,lines=0,'error',['Chưa mở được báo cáo']
        rows=[''.join(c for c in r if c.isprintable()).encode()[:92].decode('utf8','ignore') for r in lines[:6]]
        rows+=['']*(6-len(rows))
        atomic(self.run/'pc',(f'F6 {int(CLOCK()*1000)} pc {status} {n}\n'+'\n'.join(rows)+'\n').encode())

    def task(self,line):
        if line.startswith('pc ') or line in ('pc-close','photo-close'):
            self.gallery.command('photo-close')
        if line.startswith('pc '):
            self.pc(int(line.split()[1]))
        else:
            (self.run/'pc').unlink(missing_ok=True)
            if line not in ('pc-close','photo-close'):self.gallery.command(line)

    def command(self,line):
        if line.startswith('fs '):
            self.files.command(line)
        elif re.fullmatch(r'(photo|wall|pc) [0-9]{1,2}|wall-reset|pc-close|photo-close',line):
            # Serialize image decoding in RAM without stalling the UI heartbeat.
            if self.pending and not self.pending.done():
                self.last_request=line
            else:
                self.last_request=None
                self.pending=self.job.submit(self.task,line)
        elif line in ('ping 0','ping'):
            self.heartbeat=CLOCK()+6.
        elif line in ('close','leave'):
            self.close_web()
            if line=='leave':self.heartbeat=0.
        elif line=='open' and not self.ip and CLOCK()<self.heartbeat:
            ip=self.addr()
            if not ip:
                self.web_note='Hãy kết nối Wi-Fi hoặc LAN'
                return
            try:
                self.web.open(ip)
                self.ip=ip
                self.web_note=''
                self.next_ip=CLOCK()+2
                try:atomic(self.code,make_code(self.web.status()[0]))
                except (OSError,ImportError,ValueError):self.web_note='Nhập địa chỉ trên trình duyệt'
            except (ValueError,OSError,RuntimeError):
                self.web_note='Kiểm tra mạng nội bộ của Pi'

    def frame(self):
        if self.pending and self.pending.done() and self.last_request:
            cmd,self.last_request=self.last_request,None
            self.command(cmd)
        url,pin,ttl=self.web.status()
        now=CLOCK()
        if self.ip and (not ttl or now>self.heartbeat or (now>=self.next_ip and self.addr()!=self.ip)):
            self.close_web()
            url,pin,ttl='','',0
            self.web_note='Phiên nhận đã đóng'
        if now>=self.next_ip:self.next_ip=now+2
        free=shutil.disk_usage(self.base).free*10//(1024**3)
        head=f'P4 {int(now*1000)} 0 0 0 0 0 0 0 0 {free} {ttl} 0'
        rows=[head,'','Sẵn sàng',url,pin,self.web_note,' '.join(['0']*32),'','','','']
        return ('\n'.join(rows)+'\n').encode()

    def close(self):
        self.close_web()
        self.files.close()
        self.job.shutdown(wait=True,cancel_futures=True)
        for name in ('pc','photo','image','state'):
            (self.run/name).unlink(missing_ok=True)


def serve():
    os.umask(0o077)
    stop=threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,lambda *_:stop.set())
    path=RUN/'control.sock'
    path.unlink(missing_ok=True)
    desk=Desk(DATA,RUN)
    with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as ch:
        ch.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
        ch.bind(str(path))
        os.chmod(path,0o600)
        try:
            while not stop.is_set():
                atomic(RUN/'state',desk.frame())
                if not select.select([ch],[],[],.16)[0]:continue
                buf,anc,flags,_=ch.recvmsg(400,socket.CMSG_SPACE(12))
                if flags&(socket.MSG_CTRUNC|socket.MSG_TRUNC):continue
                if any(l==socket.SOL_SOCKET and t==socket.SCM_CREDENTIALS and len(raw)==12 and
                       struct.unpack('=iII',raw)[1]==0 for l,t,raw in anc):
                    try:desk.command(buf.decode('utf8'))
                    except UnicodeDecodeError:pass
        finally:
            desk.close()
            path.unlink(missing_ok=True)


if __name__=='__main__':serve()
