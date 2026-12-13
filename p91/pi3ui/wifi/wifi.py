#!/usr/bin/env python3
"""Local Wi-Fi setup service. No boot, GPIO, display, relay or SSH configuration."""
import os
from pathlib import Path
import secrets
import re
import socket
import struct
import signal
import stat
import sys
import time
from nm_backend import ADDR, Network, network_guard, scan

RUNTIME=Path('/run/pi3ui-wifi')
GRACE=100
AP_TTL=300
JOIN_TTL=40
HOLD_TTL=45
# Linux asm-generic/socket.h (Pi armhf and arm64). NEW is Y2038-safe
# and returns a pair of 64-bit integers even on 32-bit Linux.
TIMESTAMPNS_NEW=getattr(socket,'SO_TIMESTAMPNS_NEW',64)
UCRED=struct.Struct('=iII')
STAMP=struct.Struct('=qq')
ANC_SIZE=socket.CMSG_SPACE(UCRED.size)+socket.CMSG_SPACE(STAMP.size)
MAX_PACKET=5+32+1+64
MAX_AGE_NS=8*1_000_000_000

def parse_command(data):
    if data in (b'scan',b'hold',b'release',b'saved'):return (data.decode(),None)
    auto=re.fullmatch(rb'auto ([0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}) ([01])',data)
    if auto:return ('auto',(auto.group(1).decode('ascii'),auto.group(2)==b'1'))
    explicit_open=data.startswith(b'open\n')
    if not explicit_open and not data.startswith(b'join\n'):return None
    target,sep,key=data[5:].partition(b'\n')
    if not 1<=len(target)<=32 or explicit_open==bool(sep):return None
    try:ssid=target.decode('utf-8')
    except UnicodeDecodeError:return None
    if not ssid.isprintable():return None
    if explicit_open:return ('join',(ssid,''))
    if not re.fullmatch(rb'[ -~]{8,63}|[a-fA-F0-9]{64}',key):return None
    return ('join',(ssid,key.decode('ascii')))

class LocalSocket:
    """Root-only local datagrams. Nothing is returned on the socket or logged."""
    def __init__(self,folder):
        self.path=folder/'local.sock'
        try:
            info=self.path.lstat()
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid!=os.geteuid():
                raise RuntimeError('Unexpected local endpoint')
            self.path.unlink()
        except FileNotFoundError:pass
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
        try:
            self.sock.setblocking(False)
            self.sock.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
            self.sock.setsockopt(socket.SOL_SOCKET,TIMESTAMPNS_NEW,1)
            self.sock.bind(str(self.path))
            os.chmod(self.path,0o600)
        except Exception:
            self.sock.close()
            raise
    def poll(self):
        try:packet,aux,flags,_=self.sock.recvmsg(MAX_PACKET,ANC_SIZE)
        except BlockingIOError:return None
        if flags&(socket.MSG_TRUNC|socket.MSG_CTRUNC):return None
        uid=sent_ns=None
        for level,kind,raw in aux:
            if level!=socket.SOL_SOCKET:continue
            if kind==socket.SCM_CREDENTIALS and len(raw)==UCRED.size:
                _,uid,_=UCRED.unpack(raw)
            elif kind==TIMESTAMPNS_NEW and len(raw)==STAMP.size:
                sec,ns=STAMP.unpack(raw)
                sent_ns=sec*1_000_000_000+ns
        if uid!=0 or sent_ns is None or not 0<=time.time_ns()-sent_ns<=MAX_AGE_NS:return None
        command=parse_command(packet)
        if command is None and packet.startswith((b'open\n',b'join\n')):return ('invalid',None)
        return command
    def close(self):
        self.sock.close()
        self.path.unlink(missing_ok=True)


def atomic(path,data):
    tmp=path.with_name('.'+path.name+'.tmp')
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as f:
        os.fchmod(f.fileno(),0o600)
        f.write(data)
    tmp.replace(path)

def qr(ssid,password):
    import qrcode
    code=qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,box_size=1,border=4)
    code.add_data('WIFI:T:WPA;S:'+ssid+';P:'+password+';;',optimize=0)
    code.make(fit=True)
    cells=code.get_matrix()
    n=len(cells)
    return ('P1\n%d %d\n'%(n,n)+''.join(' '.join('1' if x else '0' for x in line)+'\n'
        for line in cells)).encode('ascii')

def clean(s):
    return ''.join(ch if ch.isprintable() else ' ' for ch in s)[:60]

class Service:
    def __init__(self,nm,portal,folder,guard=network_guard,scanner=scan,make_qr=qr,clock=time.monotonic,local=None):
        self.local=local
        self.hold_until=self.ignore_join_until=0
        self.reopen_until=0
        self.pending=None
        self.ssids=[]
        self.savedfile=folder/'saved'
        self.savedfile.unlink(missing_ok=True)
        self.networks=folder/'networks'
        self.networks.unlink(missing_ok=True)
        self.nm=nm
        self.Portal=portal
        self.guard=guard
        self.scanner=scanner
        self.make_qr=make_qr
        self.now=clock
        self.folder=folder
        self.state='idle'
        self.status=None
        self.web=self.owned=None
        self.old='/'
        self.next_poll=0
        self.wait_from=None
        self.auto_done=False
        self.error_until=0
        self.qrfile=folder/'qr.pbm'
        self.qrfile.unlink(missing_ok=True)
        self.show('idle',msg='Chờ Wi-Fi')
    def show(self,state,name='',ip='',msg=''):
        fields=(state,clean(name),clean(ip),clean(msg))
        if fields!=self.status:
            atomic(self.folder/'status',('\n'.join(fields)+'\n').encode('utf-8'))
            self.status=fields
        self.state=state
    def hide(self,keep_qr=False):
        if self.web is not None:
            self.web.close()
            self.web=None
        self.qrfile.unlink(missing_ok=True)
        if not keep_qr:self.image=None
    def finish(self,reason='',resume=True):
        self.hide()
        self.reopen_until=0
        owned=self.owned
        self.owned=None
        self.pending=None
        self.next_poll=self.now()+1
        self.wait_from=None
        self.auto_done=True
        old=self.old
        self.old='/'
        if owned is not None:
            try:self.nm.stop(owned)
            except Exception:pass
        if resume and old!='/':
            try:
                # NM may still report our deactivating AP. Never preempt another connection.
                for _ in range(20):
                    active=self.nm.link().path
                    if active=='/':
                        self.nm.restore(old)
                        break
                    if not owned or active!=owned.path:break
                    time.sleep(.1)
            except Exception:pass
        self.error_until=self.now()+10 if reason else 0
        self.show('error' if reason else 'idle',msg=reason or 'Đã đóng thiết lập')
    def prefer_station(self):
        # Old offline test doubles do not implement profile enumeration.
        profiles=getattr(self.nm,'profiles',None)
        if profiles is None:return False
        try:return any(item.auto for item in profiles())
        except Exception:return True  # Never seize the radio when unsure.

    def saved_networks(self,values):
        self.hold_until=self.now()+HOLD_TTL
        try:
            if values is None:
                rows=self.nm.remembered()
                status='ready'
            else:
                if self.state in ('starting','joining') or self.pending:
                    raise ValueError('Please wait for the connection to settle')
                rows=self.nm.update_auto(*values)
                status='updated'
            data=[status]
            for group in rows[:96]:
                item=group[0]
                data.append('%s %d %d %d %s'%(item.uid,any(p.auto for p in group),
                    any(p.active for p in group),item.security=='open',item.ssid))
            payload=('\n'.join(data)+'\n').encode('utf8')
        except Exception:
            payload=b'error\n'
        atomic(self.savedfile,payload)

    def start(self,link,auto):
        self.wait_from=None
        if not link.ready or link.busy:
            self.show('error',msg='Wi-Fi chưa sẵn sàng')
            self.error_until=self.now()+5
            return
        if auto and self.prefer_station():return
        reason=self.guard(auto)
        if reason:
            if not auto:
                self.show('error',link.ssid,link.ip,reason)
                self.error_until=self.now()+8
            return
        self.show('starting',msg='Đang quét Wi-Fi')
        self.ssids=self.scanner() or []
        # A connection could have come up during the scan.
        latest=self.nm.link()
        if (not latest.ready or latest.busy or latest.path!=link.path or
            (auto and (latest.ip or self.prefer_station())) or self.guard(auto)):
            self.finish('Mạng vừa thay đổi')
            return
        self.old=latest.profile
        alphabet='ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
        self.apname='PI3-'+secrets.token_hex(3).upper()
        key=''.join(secrets.choice(alphabet) for _ in range(16))
        self.image=self.make_qr(self.apname,key)
        self.owned=self.nm.create(self.apname,key,True)
        self.deadline=self.now()+25
        self.show('starting',msg='Đang mở điểm phát')
    def request(self):
        path=self.folder/'request'
        try:
            meta=path.lstat()
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid!=os.geteuid() or meta.st_size>16:
                return None
            command=path.read_text('ascii',errors='ignore').strip()
            if command not in ('start','stop'):return None
            path.unlink()
            return command
        except FileNotFoundError:return None
    def list_networks(self):
        self.hold_until=self.now()+HOLD_TTL
        atomic(self.networks,b'scanning\n')
        if self.state=='ap':
            # One radio. Never disrupt a portal or scan while serving clients.
            names=self.ssids
        elif self.owned or self.state=='joining':
            names=None
        else:
            try:names=self.scanner()
            except Exception:names=None
        if names is None:
            atomic(self.networks,b'error\n')
            return
        self.ssids=list(dict.fromkeys(n for n in names if n.isprintable()
                           and 1<=len(n.encode('utf-8'))<=32))[:48]
        atomic(self.networks,('ready\n'+''.join(n+'\n' for n in self.ssids)).encode('utf-8'))

    def reject(self,reason,link=None):
        self.error_until=self.now()+8
        if self.owned and self.state in ('ap','joining'):
            # AP and any SSH terminal through it must survive this refusal.
            self.pending=None
            if self.web is None:
                self.web=self.Portal(self.ssids)
                atomic(self.qrfile,self.image)
            self.deadline=self.ap_deadline
            self.reopen_until=self.error_until
            self.show('error',msg=reason)
            self.state='ap'
        else:
            self.show('error',link.ssid if link else '',link.ip if link else '',reason)
    def prepare_join(self,values,via_portal):
        if self.state in ('starting','joining'):return
        now=self.now()
        link=self.nm.link()
        if now<self.ignore_join_until:
            self.reject('Chờ vài giây rồi thử lại',link)
            return
        ap=self.state=='ap'
        if ap:
            if now>=self.deadline or link.path!=self.owned.path or link.ip!=ADDR:
                self.finish('Điểm phát đã dừng')
                return
        elif not link.ready or link.busy or self.owned:
            self.reject('Wi-Fi chưa sẵn sàng',link)
            return
        reason=self.guard(None)
        if reason:
            self.reject(reason,link)
            return
        if ap:self.hide(keep_qr=True)
        else:self.old=link.profile
        self.pending=values
        self.pending_path=link.path
        self.ignore_join_until=now+8
        self.show('joining',msg='Đang kết nối')
        self.next_poll=self.now()+(1.5 if via_portal else .3)
        self.deadline=self.now()+JOIN_TTL
    def activate_join(self):
        ap=bool(self.owned)
        link=self.nm.link()
        if self.now()>=self.deadline:
            self.finish('Yêu cầu đã hết hạn')
            return
        if link.path!=self.pending_path or not link.ready or (not ap and link.busy):
            self.finish('Mạng vừa thay đổi')
            return
        # Recheck immediately before the disruptive operation, including
        # when a portal's HTTP response had to be flushed first.
        reason=self.guard(None)
        if reason:
            self.pending=None
            if not ap:self.old='/'
            self.reject(reason,link)
            return
        ssid,key=self.pending
        self.pending=None
        if ap:
            self.nm.stop(self.owned)
            self.owned=None
            self.image=None
        self.target=ssid
        try:self.owned=self.nm.create(ssid,key,False,hidden=ssid not in self.ssids)
        except Exception:self.finish('Kết nối lỗi. Hãy thử lại')
    def step(self):
        action=self.request()
        now=self.now()
        if action=='stop':
            if self.owned or self.pending:self.finish()
            else:self.auto_done=True
            return
        packet=self.local.poll() if self.local else None
        if packet:
            cmd,values=packet
            if cmd=='hold':self.hold_until=now+HOLD_TTL
            elif cmd=='release':self.hold_until=0
            elif cmd in ('saved','auto'):
                self.saved_networks(values)
                return
            elif cmd=='scan':
                self.list_networks()
                return
            elif self.state not in ('starting','joining'):
                if cmd=='join':self.prepare_join(values,False)
                elif cmd=='invalid':self.reject('Kiểm tra tên mạng và mật khẩu',self.nm.link())
                return
        if self.state=='ap' and now<self.deadline:
            if self.reopen_until and now>=self.reopen_until:
                self.reopen_until=0
                self.show('ap',self.apname,ADDR,'Quét mã QR trên điện thoại')
            submitted=self.web.poll()
            if submitted:
                self.prepare_join(submitted,True)
                return
        if now<self.next_poll and not action:return
        self.next_poll=now+.7
        if self.state=='joining' and self.pending:
            self.activate_join()
            return
        link=self.nm.link()
        if self.owned:
            ours=link.path==self.owned.path
            if self.state=='starting':
                if ours and link.ip==ADDR:
                    self.web=self.Portal(self.ssids)
                    atomic(self.qrfile,self.image)
                    self.ap_deadline=self.deadline=now+AP_TTL
                    self.show('ap',self.apname,ADDR,'Quét mã QR trên điện thoại')
                elif now>=self.deadline:self.finish('Không mở được điểm phát')
            elif self.state=='ap':
                if not ours or link.ip!=ADDR:self.finish('Mất điểm phát')
                elif now>=self.deadline:self.finish('Hết thời gian thiết lập')
            elif self.state=='joining':
                if ours and link.ip and not link.busy and link.ssid==self.target:
                    try:self.nm.commit(self.owned)
                    except Exception:
                        self.finish('Không lưu được Wi-Fi')
                        return
                    self.owned=None
                    self.old='/'
                    self.auto_done=False
                    self.error_until=0
                    self.show('online',link.ssid,link.ip,'Đã lưu Wi-Fi')
                elif now>=self.deadline or (not ours and now>self.deadline-JOIN_TTL+5):
                    self.finish('Kết nối lỗi. Hãy thử lại')
            return
        if action=='start':
            self.start(link,False)
            return
        if now<self.error_until:return
        if not link.ready:
            self.wait_from=None
            self.show('idle',msg='Chờ NetworkManager')
        elif link.ip:
            self.wait_from=None
            self.auto_done=False
            self.show('online',link.ssid,link.ip,'Đã kết nối')
        else:
            self.show('offline',msg='Chưa kết nối Wi-Fi')
            if self.wait_from is None:self.wait_from=now
            if now>=self.hold_until and not self.auto_done and not link.busy and now-self.wait_from>=GRACE:
                self.start(link,True)

def main():
    from portal import Portal
    os.umask(0o077)
    RUNTIME.mkdir(mode=0o700,exist_ok=True)
    info=RUNTIME.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.geteuid() or info.st_mode&0o077:
        raise SystemExit('Private runtime directory required')
    stop=False
    def quit_now(*args):
        nonlocal stop
        stop=True
    signal.signal(signal.SIGTERM,quit_now)
    signal.signal(signal.SIGINT,quit_now)
    while not stop:
        nm=None
        app=None
        local=None
        try:
            nm=Network()
            local=LocalSocket(RUNTIME)
            app=Service(nm,Portal,RUNTIME,local=local)
            while not stop:
                app.step()
                time.sleep(.06)
        except Exception:
            # Never print a traceback, command output, SSID or authentication data.
            print('Wi-Fi setup is unavailable. Retrying.',file=sys.stderr,flush=True)
        finally:
            if app is not None:
                try:app.finish('Kiểm tra NetworkManager' if not stop else '')
                except Exception:pass
            if local is not None:local.close()
            if nm is not None:nm.close()
        if not stop:time.sleep(5)

if __name__=='__main__':main()
