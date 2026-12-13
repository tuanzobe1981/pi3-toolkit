"""Explicit Android accessory mode. The only TCP upstream is pinned local Pi Connect."""
import re, select, socket, struct, threading, time
from pathlib import Path
from .state import need

HEADER=struct.Struct('>BIH')
class Frames:
    def __init__(self):self.buf=bytearray()
    def feed(self,data):
        self.buf.extend(data)
        while len(self.buf)>=7:
            op,k,n=HEADER.unpack_from(self.buf)
            need(op in (1,2,3) and k and n<=8192 and ((op==2)==(n>0)))
            if len(self.buf)<7+n:return
            payload=bytes(self.buf[7:7+n]);del self.buf[:7+n]
            yield op,k,payload

def android(d):
    if d.idVendor==0x18d1 and d.idProduct in (0x2d00,0x2d01):return True
    if d.idVendor not in (0x04e8,0x18d1,0x2717,0x22b8,0x2a70,0x12d1):return False
    for i in d.get_active_configuration():
        if i.bInterfaceClass==6 and i.bInterfaceSubClass==1:return True
        if i.bInterfaceClass==255 and i.bInterfaceSubClass==66:return True
    return False

def switch(dev):
    if dev.idVendor==0x18d1 and dev.idProduct in (0x2d00,0x2d01):return
    protocol=bytes(dev.ctrl_transfer(0xc0,51,0,0,2,timeout=900))
    need(len(protocol)==2 and int.from_bytes(protocol,'little')>=1,'Điện thoại không báo hỗ trợ AOA.')
    for i,label in enumerate(('Quoc Tuan','Pi Connect','Pi 3B+','1','','Pi3')):
        msg=label.encode()+b'\0'
        need(dev.ctrl_transfer(0x40,52,0,i,msg,timeout=900)==len(msg))
    dev.ctrl_transfer(0x40,53,0,0,b'',timeout=1200)

class Bridge:
    def __init__(self):
        self.lock=threading.Lock();self.status='idle'
    def start(self):
        if not self.lock.acquire(False):return 'Cổng USB đang chạy.'
        try:
            import usb.core,usb.util
            candidates=[d for d in usb.core.find(find_all=True) if android(d)]
            if len(candidates)!=1:
                self.lock.release()
                return 'Cắm riêng một Android và chọn truyền tệp USB.'
            dev=candidates[0];where=(dev.bus,dev.port_numbers)
            switch(dev);usb.util.dispose_resources(dev)
            self.status='waiting'
            threading.Thread(target=self.serve,args=(where,),daemon=True).start()
            return 'Mở Pi Connect và cho phép truy cập USB.'
        except ImportError:self.lock.release();return 'Thiếu python3-usb. Có thể dùng USB mạng.'
        except Exception:self.lock.release();return 'Kiểm tra cáp dữ liệu và chế độ USB.'
    def serve(self,where):
        import usb.core,usb.util
        channels={};dev=None;claimed=False
        try:
            for i in range(40):
                dev=next((d for d in usb.core.find(find_all=True,idVendor=0x18d1) if
                          d.idProduct in (0x2d00,0x2d01) and (d.bus,d.port_numbers)==where),None)
                if dev:break
                time.sleep(.25)
            if not dev:return
            interface=dev.get_active_configuration()[(0,0)]
            eps=[ep for ep in interface if (ep.bmAttributes&3)==2]
            inp=next(e for e in eps if e.bEndpointAddress&128)
            out=next(e for e in eps if not e.bEndpointAddress&128)
            usb.util.claim_interface(dev,0);claimed=True
            def send(op,k,data=b''):
                b=HEADER.pack(op,k,len(data))+data
                if out.write(b,timeout=3000)!=len(b):raise OSError
            parser=Frames();self.status='connected'
            while True:
                try:data=bytes(inp.read(16384,timeout=12 if channels else 350))
                except usb.core.USBTimeoutError:data=b''
                for op,k,buf in parser.feed(data):
                    if op==1:
                        need(len(channels)<8 and k not in channels)
                        channels[k]=socket.create_connection(('127.0.0.1',9443),timeout=2)
                    elif op==2 and k in channels:
                        try:channels[k].sendall(buf)
                        except OSError:channels.pop(k).close();send(3,k)
                    elif op==3 and k in channels:channels.pop(k).close()
                for j in range(32):
                    rd=select.select(list(channels.values()),[],[],0)[0]
                    if not rd:break
                    for k,c in list(channels.items()):
                        if c not in rd:continue
                        try:buf=c.recv(8192)
                        except OSError:buf=b''
                        if buf:send(2,k,buf)
                        else:send(3,k);channels.pop(k).close()
        except Exception:pass
        finally:
            for c in channels.values():c.close()
            try:
                if claimed:usb.util.release_interface(dev,0)
                if dev:usb.util.dispose_resources(dev)
            finally:self.status='idle';self.lock.release()

