"""Fixed operations over inherited socketpairs. No privileged listener on the network."""
import contextlib, ipaddress, json, os, pwd, socket, struct, subprocess, sys, threading, time
from pathlib import Path
from .state import need,Error
from . import aoa,hardware,fieldnet

BASE=Path(__file__).resolve().parents[1]
def send(s,obj):
    blob=json.dumps(obj,ensure_ascii=False,allow_nan=False).encode()
    need(len(blob)<2550000)
    s.sendall(struct.pack('>I',len(blob))+blob)

def read(s):
    def take(n):
        a=bytearray()
        while len(a)<n:
            b=s.recv(min(n-len(a),65536))
            if not b:raise EOFError
            a.extend(b)
        return bytes(a)
    size=struct.unpack('>I',take(4))[0];need(0<size<2550000)
    return json.loads(take(size))

class Client:
    def __init__(self,sockets):
        self.sockets=sockets;self.locks=[threading.Lock() for s in sockets]
    def __call__(self,op,args=None):
        n=1 if op=='ai' else 2 if op in ('network','usb','temporary','eject') else 0
        need(self.locks[n].acquire(timeout=1),'Pi đang bận. Hãy thử lại sau.',409)
        try:
            sock=self.sockets[n]
            try:
                send(sock,[op,args or {}]);ok,value=read(sock)
            except (EOFError,OSError):
                sock.close();raise Error('Dịch vụ nền chưa sẵn sàng.',503)
            if not ok:raise Error(value,409)
            return value
        finally:self.locks[n].release()

class Temporary:
    """One non-routed, expiring address on an isolated built-in Ethernet."""
    def __init__(self):self.child=None;self.owner=None;self.timer=None
    def handle(self,data):
        from pi3ui.field import cable
        if self.child and self.child.poll() is not None:self.close()
        if data.get('release'):
            need(self.owner in (None,data['uid']))
            self.close();return dict(stopped=True)
        need(not self.child and data.get('confirm') is True,'Đang có phiên IP tạm hoặc chưa xác nhận.')
        host=data['ip'];cidr=cable.candidate(host)
        hw=hardware.network_snapshot(strict=True)
        eth=[r for r in hw['network'] if r['role']=='builtin_lan' and r['link']]
        need(len(eth)==1 and eth[0]['ifname']=='eth0' and not eth[0]['ipv4'] and not eth[0]['default'],
             'Cần cáp riêng trên eth0 chưa có IPv4 hoặc tuyến mặc định.')
        network=ipaddress.ip_interface(cidr).network
        need(not any(network.overlaps(ipaddress.ip_interface(i).network) for r in hw['network'] for i in r['ipv4']),
             'Trùng dải mạng đang dùng.')
        need(hardware.camera()['status'] not in ('conflict','unavailable'),'Không xác nhận được đường cáp riêng.')
        p=self.child=subprocess.Popen(['/usr/bin/python3','-I','-B',str(BASE/'pi3ui/field/cable.py'),host],
              stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.owner=data['uid']
        for i in range(20):
            time.sleep(.12)
            if p.poll() is not None:break
            if cable.addresses()==[(cidr.split('/')[0],cable.LABEL)]:
                self.timer=threading.Timer(600,p.stdin.close);self.timer.daemon=True;self.timer.start()
                return dict(ip=cidr,seconds=600)
        self.close();raise Error('Chưa đặt được IP tạm.')
    def close(self):
        if self.timer:self.timer.cancel()
        if self.child:
            self.child.stdin.close()
            with contextlib.suppress(subprocess.TimeoutExpired):self.child.wait(timeout=3)
        self.child=self.owner=None

class Broker:
    def __init__(self):
        self.aoa=aoa.Bridge();self.temp=Temporary()
    def request(self,op,d):
        if op=='health':
            return dict(camera=hardware.camera(),usb_method=self.aoa.status,
                ai=Path('/run/pi3ai/control.sock').is_socket(),ap=fieldnet.ap_active())
        if op=='network':
            try:return fieldnet.handle(d['payload'],d['peer'])
            except ValueError as e:raise Error(str(e)[:150]) from None
        if op=='temporary':return self.temp.handle(d)
        if op=='usb':return self.aoa.start()
        if op=='eject':
            from pi3ui.apps import storage
            mid=d['root'];need(d.get('confirm') is True and mid.startswith('usb'))
            sources=[src for n,path,fs,src,sub in storage._st_mounts() if 'usb'+str(n)==mid and
                sub=='/' and path.startswith(('/mnt/','/media/')) and storage._st_usb(src)]
            need(len(sources)==1,'Ổ USB đã thay đổi.')
            v=subprocess.run(['/usr/bin/udisksctl','unmount','--no-user-interaction','-b',sources[0]],timeout=15,capture_output=True)
            need(v.returncode==0,'Không thể ngắt ổ. Hãy đóng tất cả tệp trước.')
            return dict(ok=True)
        if op=='ai':
            account=pwd.getpwnam('pi3ai')
            p=subprocess.run(['/usr/bin/python3','-I','-B',str(BASE/'server.py'),'gpt'],cwd='/',
                user=account.pw_uid,group=account.pw_gid,extra_groups=[],
                input=json.dumps(d,ensure_ascii=False).encode(),env={'PATH':'/usr/bin:/bin','LC_ALL':'C.UTF-8'},
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=38)
            need(p.returncode==0,'GPT chưa sẵn sàng.')
            return json.loads(p.stdout)
        raise Error('Tác vụ không được cấp quyền.')
    def serve(self,s):
        try:
            while True:
                op,d=read(s)
                try:value=(True,self.request(op,d))
                except Error as e:value=(False,str(e))
                except Exception:value=(False,'Không thể hoàn thành. Kiểm tra quyền và phụ thuộc trên Pi.')
                send(s,value)
        except (OSError,EOFError,Error,ValueError):pass
        finally:s.close()

