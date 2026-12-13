import os, socket, struct, threading, time, queue, secrets, io, contextlib
from .state import Error,need
from .hardware import generation

def line(*args):
    return '\t'.join(''.join(ch for ch in str(v) if ch.isprintable())[:80] for v in args).encode()

class _PanelInventory:
    """Display hints only. Network decisions and API requests use live probes."""
    EMPTY = ('-', 0, 0, 0)
    def __init__(self, read, clock=time.monotonic):
        self.read=read
        self.clock=clock
        self.sample=(float('-inf'), -1, self.EMPTY)
        self.request=threading.Event()
        self.stopped=threading.Event()

    def current(self, active):
        # A single immutable snapshot. Do not wait for ip, nmcli or sysfs on
        # the thread that must receive ACK and frame packets from the TFT.
        stamp, version, values = self.sample
        age = self.clock()-stamp
        changed = version != generation()
        if changed or age >= (2 if active else 15):
            self.request.set()
        return self.EMPTY if changed or age >= 30 else values

    def refresh(self):
        version=generation()
        try:
            hw=self.read()
            ip=next((s.split('/')[0] for r in hw['network'] if r.get('link')
                     for s in r['ipv4']), '-')
            values=(ip, sum(x['kind']=='storage' for x in hw['usb']),
                    sum(x['kind']=='printer' for x in hw['usb']),
                    int(any(r.get('ap') for r in hw['network'])))
        except Exception:
            # A transient inventory error must not terminate the TFT link.
            values=self.EMPTY
        self.sample=(self.clock(), version, values)

    def run(self):
        while True:
            self.request.wait()
            if self.stopped.is_set():return
            self.refresh()
            # Coalesce requests made while busy. Any event during refresh
            # changes the generation and is picked up by the next panel tick.
            self.request.clear()
            if self.stopped.is_set():return

    def close(self):
        self.stopped.set()
        self.request.set()

class Screen:
    def __init__(self,pair,jobs,hardware,usb):
        self.pair,self.jobs,self.usb=pair,jobs,usb
        self.inventory=_PanelInventory(hardware)
        self.conn=None;self.lock=threading.Lock();self.gate=threading.Lock()
        self.info={};self.waiting={};self.message=''
    def start(self,server):
        def loop():
            while True:
                c,_=server.accept()
                with c:
                    if struct.unpack('3i',c.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]!=0:continue
                    self.conn=c;due=0;last=None;c.settimeout(.24)
                    try:
                        while True:
                            if time.monotonic()>due:
                                panel=self.panel()
                                if panel!=last or time.monotonic()>=getattr(self,"renew",0):
                                    for buf in panel:self.send(buf)
                                    last=panel;self.renew=time.monotonic()+5
                                due=time.monotonic()+.65
                            try:b=c.recv(48000)
                            except socket.timeout:continue
                            if not b:break
                            self.receive(b)
                    except (OSError,ValueError,IndexError,Error,UnicodeError):pass
                    finally:self.conn=None;self.info={}
        def serve():
            try:loop()
            finally:self.inventory.close()
        threading.Thread(target=self.inventory.run,name='pi-panel-inventory',daemon=True).start()
        threading.Thread(target=serve,name='pi-panel-link',daemon=True).start()
    def panel(self):
        sec,p,devices,n=self.pair.panel()
        active=bool(sec or p or n or self.info.get('page')=='connect')
        ip,storage,printers,ap=self.inventory.current(active)
        return (line('STATE',self.pair.tag,ip,n,storage,printers,ap,sec,len(self.jobs.active)),
                line('PAIR',p['id'],p['name'],p['ip'],p['method'],p['code']) if p else b'PAIR',
                line('LIST',*(v for r in devices for v in (r['id'],r['name'],r['control'],r['saved']))))
    def receive(self,b):
        a=b.split(b'\n',1)[0].decode().split('\t')
        tag=a[0]
        if tag=='STATUS' and len(a)>=4:
            self.info=dict(page=a[1],locked=a[2]=='1',asleep=a[3]=='1',camera=a[4] if len(a)>4 else 'none',ip=a[5] if len(a)>5 else '-')
        if tag=='ARM':self.pair.arm()
        if tag=='ACCEPT' and len(a)==5:self.pair.approve(a[1],a[2]=='1',a[3]=='1',a[4]=='1')
        if tag=='DENY':self.pair.deny(a[1])
        if tag=='REVOKE':self.pair.revoke(a[1])
        if tag=='AOA':
            def start_aoa():
                try:answer=self.usb()
                except Exception:answer='Chưa mở được USB Android.'
                with contextlib.suppress(OSError,Error):self.send(line('USB',answer))
            threading.Thread(target=start_aoa,daemon=True).start()
        if tag in ('ACK','RGB') and len(a)>=3:
            q=self.waiting.get(a[1])
            if q and not q.full():q.put((tag,a[2],b.partition(b'\n')[2]))
    def send(self,b):
        with self.lock:
            c=self.conn;need(c is not None,'Chưa có giao diện Pi.',503)
            need(c.send(b)==len(b),'Màn hình bận.',409)
    def call(self,op,*args):
        need(self.gate.acquire(False),'Màn hình đang bận.',409)
        rid=secrets.token_hex(8);q=self.waiting[rid]=queue.Queue(10)
        data=bytearray()
        try:
            self.send(line(op,rid,*args))
            end=time.monotonic()+3
            while True:
                tag,r,b=q.get(timeout=max(0,end-time.monotonic()))
                if tag=='ACK':
                    need(r=='ok' and op!='FRAME','Pi đang bận hoặc trang này cần thao tác tại máy.',403)
                    return dict(ok=True)
                need(op=='FRAME' and len(b)==38400 and r==str(len(data)//960),'Khung hình gián đoạn.',503)
                data+=b
                if len(data)==307200:
                    from PIL import Image
                    im=Image.frombytes('RGB',(480,320),bytes(data),'raw','BGR;16')
                    out=io.BytesIO();im.save(out,format='PNG',compress_level=2)
                    return out.getvalue()
        except (OSError,queue.Empty):raise Error('Màn hình chưa trả lời.',503)
        finally:self.waiting.pop(rid,None);self.gate.release()

