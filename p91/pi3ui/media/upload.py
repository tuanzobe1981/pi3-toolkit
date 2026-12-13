"""Short-lived, write-only media import over trusted private Wi-Fi or wired LAN."""
import contextlib
import fcntl
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import math
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import struct
import threading
import time
import unicodedata
from urllib.parse import unquote

PORT = 8766
TTL = 600
AUDIO = ('.mp3', '.wav', '.flac')
VIDEO = ('.mp4', '.mov', '.mkv')
DATA = ('.pdf', '.txt', '.csv', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
        '.odt', '.ods', '.odp', '.rtf', '.jpg', '.jpeg', '.png', '.webp', '.gif',
        '.bmp', '.tif', '.tiff', '.heic', '.heif', '.avif', '.zip', '.7z', '.rar',
        '.tar', '.gz', '.epub', '.srt', '.vtt', '.json', '.md')
IDLE = 30
CHUNK = 256 * 1024
RESERVE = 2 * 1024 ** 3
NETWORKS = tuple(map(ipaddress.ip_network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))

PAGE = """<!doctype html><html lang="vi"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#081925">
<title>Gửi tệp tới Pi</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#081925;color:#f4faff;font:16px/1.5 system-ui,sans-serif}
main{margin:clamp(1rem,6vh,4rem) auto;padding:0 18px 24px;max-width:560px}
header{color:#74dbc9;font-size:13px;letter-spacing:1.5px;font-weight:750}
h1{font-size:clamp(26px,6.8vw,34px);margin:10px 0;line-height:1.2}
p,small,footer{color:#b4c9d8}p{margin:10px 0 22px}footer,small{font-size:14px}
section{margin:18px 0;border-radius:20px;padding:20px;background:#102b3d;border:1px solid #28516a}
label{font-weight:650}input,button{border-radius:12px;padding:14px;font:inherit;border:1px solid #55788e;
width:100%;margin:10px 0;background:#071d2c;color:white;min-height:52px}
#pin{font-size:25px;letter-spacing:6px;text-align:center}
button{background:#67e3cc;border:0;font-weight:750;color:#06252d;cursor:pointer}
button:disabled{opacity:.55;cursor:default}button#stop{background:#1b394e;color:#fff}
progress{width:100%;height:12px;accent-color:#67e3cc}
#note{color:#a1f1e1;overflow-wrap:anywhere}#log{margin:0;padding:0;list-style:none}
li{padding:12px 0 0;overflow-wrap:anywhere}li+li{border-top:1px solid #2a4b5f;margin-top:12px}
li span{font-size:13px;color:#76efcc;font-weight:700}li.video span{color:#cdbaff}
li small{display:block;margin-top:4px}li .done{color:#76efcc}li .bad{color:#ffc399}
#types{display:flex;gap:10px;flex-wrap:wrap}
#types span{padding:6px 11px;background:#153f45;color:#91ebda;border-radius:7px;font-size:13px}
#types .video{color:#dfd3ff;background:#302f50}#free{display:block;margin:8px 0}
</style></head><body><main>
<header>PI 3 B+ &nbsp; / &nbsp; THẺ NHỚ</header>
<h1>Gửi tệp tới máy công cụ</h1>
<p id="intro">Chọn ảnh JPG, PNG, WebP hoặc báo cáo PI-CHECK-*.json. Tệp đã nhận sẽ hiện trong <strong>Quản lý tệp → Chung</strong> trên Pi.</p>
<div id="types"><span>Ảnh nền</span><span class="video" id="vtag">Báo cáo máy tính</span><span id="dtag">Ảnh, tài liệu và tệp nén</span></div>
<section><form id="unlock" autocomplete="off">
<label for="pin">Nhập 8 số hiện trên màn hình Pi</label>
<input id="pin" type="password" inputmode="numeric" maxlength="8" pattern="[0-9]{8}" required>
<button id="join">Kết nối</button></form>
<form id="pick" hidden><label for="files">Chọn một hoặc nhiều tệp</label>
<input id="files" type="file" multiple required accept=".json,.jpg,.jpeg,.png,.webp">
<small id="free"></small>
<details id="detail"><summary>Định dạng được hỗ trợ</summary><small id="formats"></small></details>
<button id="send" disabled>Gửi vào thẻ nhớ</button>
<progress id="bar" hidden aria-label="Tiến độ tệp hiện tại" max="100"></progress>
<button type="button" id="stop" hidden>Dừng gửi</button>
</form><div id="note" role="status" aria-live="polite"></div><ul id="log"></ul></section>
<footer>Chỉ dùng trên mạng nội bộ tin cậy. Có thể bắt đầu gửi tệp mới trong 10 phút đầu của phiên.
Tệp đang truyền được phép gửi xong. Giữ trang này và màn hình nhận tệp trên Pi trong lúc gửi.</footer>
<script>
const el=id=>document.getElementById(id),note=t=>el('note').textContent=t;
const input=el('files'),bar=el('bar'),send=el('send'),stop=el('stop');
const extra='__DATA_EXT__'.split(',');
let key='',cancel=false,pending=null,movies=false,shared=false,capacity=0;
const size=n=>n<1048576?Math.ceil(n/1024)+' KiB':n<1073741824?(n/1048576).toFixed(1)+' MiB':(n/1073741824).toFixed(2)+' GiB';
function space(n){capacity=n;el('free').textContent='Có thể thêm '+size(n)+'. Pi đã dành 2 GiB cho hệ thống.'}
function kind(f){
 const name=f.name.toLowerCase(),ext=name.slice(name.lastIndexOf('.'));
 if(['.jpg','.jpeg','.png','.webp'].includes(ext))return 'Ảnh';
 if(ext==='.json')return 'Báo cáo';
 if(shared&&extra.includes(ext))return 'Tệp';
 return '';
}
function badge(item,msg,style=''){item.textContent=msg;item.className=style}
function queue(){
 el('log').replaceChildren();
 const result=Array.from(input.files,f=>{
  const group=kind(f),li=document.createElement('li'),title=document.createElement('span'),status=document.createElement('small');
  if(group==='Báo cáo')li.className='video';
  title.textContent=(group||'Chưa hỗ trợ')+' · '+size(f.size);
  badge(status,group?(shared?'Sẽ lưu vào Chung':'Sẵn sàng gửi'):'Định dạng không hỗ trợ',group?'':'bad');
  li.append(title,document.createElement('br'),document.createTextNode(f.name),status);
  el('log').append(li);return {f,group,status}
 });
 return result;
}
input.onchange=()=>{
 const items=queue(),count=items.filter(t=>t.group).length;
 send.disabled=!count;send.textContent=count?'Gửi '+count+' tệp vào thẻ nhớ':'Gửi vào thẻ nhớ';
 note(items.length>count?'Chỉ gửi các tệp được hỗ trợ.':'');
};
el('unlock').onsubmit=async e=>{
 e.preventDefault();el('join').disabled=true;note('Đang kết nối…');
 try{
  const r=await fetch('/unlock',{method:'POST',body:'',headers:{'X-Pi-Pin':el('pin').value}});
  if(!r.ok){note(r.status===429?'Thử lại sau 1 phút.':'Mã chưa đúng hoặc phiên đã hết hạn.');return}
  const [token,n,mode]=(await r.text()).split(' ');key=token;shared=mode==='2';movies=mode==='1'||shared;
  el('vtag').hidden=!movies;el('dtag').hidden=!shared;
  if(!shared)el('intro').textContent='Chọn tệp trên điện thoại hoặc máy tính để lưu vào thẻ nhớ của Pi.';
  input.accept=extra.join(',');
  el('formats').textContent=input.accept.split(',').map(t=>t.slice(1).toUpperCase()).join(', ');
  space(Number(n));el('unlock').hidden=true;el('pick').hidden=false;note('');
 }catch(e){note('Mất kết nối. Hãy kiểm tra địa chỉ trên Pi.')}
 finally{el('pin').value='';el('join').disabled=false}
};
function upload(f,status){return new Promise(resolve=>{
 const req=pending=new XMLHttpRequest();req.open('PUT','/upload');
 req.setRequestHeader('X-Pi-Key',key);req.setRequestHeader('X-Name',encodeURIComponent(f.name));
 req.upload.onprogress=e=>{if(e.lengthComputable){
   const pc=Math.floor(100*e.loaded/e.total);bar.value=pc;
   badge(status,pc<100?'Đang gửi '+pc+'% · '+size(e.loaded)+' / '+size(f.size):'Pi đang kiểm tra tệp…')
 }};
 req.onloadend=()=>{pending=null;resolve([req.status,req.responseText])};req.send(f);
})}
stop.onclick=()=>{cancel=true;if(pending)pending.abort()};
el('pick').onsubmit=async e=>{
 e.preventDefault();const files=queue().filter(t=>t.group);
 input.disabled=send.disabled=true;bar.hidden=stop.hidden=cancel=false;let done=0,halt=false;
 try{for(const [i,{f,group,status}] of files.entries()){
   if(halt||cancel){badge(status,'Chưa gửi');continue}
   note((i+1)+' / '+files.length+' · '+f.name);bar.value=0;
   const [s,body]=f.size>capacity?[507,'']:await upload(f,status);
   if(s===201){done++;space(Number(body));badge(status,shared?'Đã lưu · Quản lý tệp → Chung':'Đã lưu trên Pi','done')}
   else{
    badge(status,cancel?'Đã dừng gửi':({0:'Mất kết nối. Kiểm tra tệp trên Pi.',400:'Kiểm tra tên và định dạng',
     403:'Hết phiên. Mở lại trên Pi.',409:'Trùng tên. Tệp cũ được giữ nguyên.',415:'Tệp không hợp lệ hoặc chưa hỗ trợ',
     423:'Pi đang bận',507:'Không đủ dung lượng'}[s]||'Chưa lưu được'),'bad');
    if(s===0||s===403)halt=true
   }
 }}finally{
 bar.hidden=stop.hidden=true;input.disabled=false;input.value='';send.disabled=true;send.textContent='Gửi vào thẻ nhớ';
 note('Đã lưu '+done+' / '+files.length+' tệp.'+(halt?' Hãy mở lại phiên nếu đã hết hạn.':''))}
};
</script></main></body></html>""".replace('__DATA_EXT__',','.join(DATA)).encode()


def private(ip):
    address = ipaddress.IPv4Address(ip)
    return any(address in net for net in NETWORKS)


def network(ip, sock):
    """Select the interface which owns this exact station address."""
    if not private(ip) or ip=='192.168.4.1':
        raise ValueError('Private station IPv4 required')
    for interface in (b'wlan0', b'eth0'):
        req = struct.pack('256s', interface)
        def read(op):
            return socket.inet_ntoa(fcntl.ioctl(sock.fileno(), op, req)[20:24])
        try:
            if read(0x8915)!=ip:  # SIOCGIFADDR
                continue
            subnet=ipaddress.ip_network((ip,read(0x891b)),strict=False)  # SIOCGIFNETMASK
            if read(0x8915)==ip and any(subnet.subnet_of(net) for net in NETWORKS):
                return interface,subnet
        except OSError:
            continue
    raise ValueError('Address not assigned to a supported local interface')


class Refusal(Exception):
    pass


def filename(encoded, allow_data=False):
    if not encoded or len(encoded)>720 or not encoded.isascii() or re.search('%(?![0-9a-fA-F]{2})',encoded):
        raise Refusal(400)
    try:
        name = unicodedata.normalize('NFC', unquote(encoded, errors='strict'))
    except UnicodeDecodeError:
        raise Refusal(400) from None
    if (not name.isprintable() or name.startswith('.') or name != name.strip() or
            any(c in name for c in ('/',chr(92),':')) or len(name.encode())>240 or
            Path(name).suffix.lower() not in AUDIO + VIDEO + (DATA if allow_data else ())):
        raise Refusal(400)
    return name


def available(folder):
    fs = os.statvfs(folder)
    return max(0, fs.f_bavail*fs.f_frsize - RESERVE - 1024*1024)


class Session:
    def __init__(self, portal, ip):
        self.portal = portal
        self.host = ip+':'+str(PORT)
        self.origin = 'http://'+self.host
        self.pin = f'{secrets.randbelow(100000000):08d}'
        self.key = secrets.token_hex(32)
        self.deadline = time.monotonic()+TTL
        self.lock = threading.Lock()
        self.upload = threading.Lock()
        self.progress_until = 0
        self.attempts = []
        self.closed = False

    def active(self):
        return not self.closed and time.monotonic()<self.deadline

    def live(self):
        # An admitted transfer may finish after the pairing deadline. Never
        # permit another file or another PIN once that deadline has passed.
        return self.active() or (not self.closed and self.upload.locked()
                                 and time.monotonic() < self.progress_until)

    def unlock(self, pin):
        with self.lock:
            now = time.monotonic()
            if not self.active():
                raise Refusal(403)
            self.attempts = [t for t in self.attempts if t>now-60]
            if len(self.attempts)>=5:
                raise Refusal(429)
            if not pin.isascii() or not hmac.compare_digest(pin, self.pin):
                self.attempts.append(now)
                raise Refusal(403)
            return self.key+' '+str(available(self.portal.folder))+' '+str(self.portal.mode())

    def receive(self, token, encoded, length, stream, completed=None):
        if not self.active() or not token.isascii() or not hmac.compare_digest(token, self.key):
            raise Refusal(403)
        mode = self.portal.mode()
        name = filename(encoded,allow_data=mode==2)
        folder = self.portal.folder
        if Path(name).suffix.lower() in VIDEO:
            if not mode:
                raise Refusal(415)
            if mode==1:
                folder = Path(self.portal.video_folder)
        if length<1:
            raise Refusal(400)
        if not self.upload.acquire(False):
            raise Refusal(423)
        try:
            if not self.active():
                raise Refusal(403)
            self.progress_until = time.monotonic()+IDLE
            self._store(folder, name, length, stream)
            with contextlib.suppress(Exception):
                self.portal.changed()
            if completed is not None:
                # Keep the active socket alive until the HTTP success reply.
                completed(folder)
        finally:
            self.progress_until = 0
            self.upload.release()

    def _store(self, folder, name, length, stream):
        temp = '.upload-'+secrets.token_hex(16)+Path(name).suffix.lower()
        folder_fd = os.open(folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        created = False
        try:
            if os.stat(folder_fd).st_uid!=os.geteuid() or os.stat(folder_fd).st_mode&0o022:
                raise Refusal(500)
            try:
                os.stat(name, dir_fd=folder_fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise Refusal(409)
            if length>available(folder_fd):
                raise Refusal(507)
            fd = os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=folder_fd)
            created = True
            read = getattr(stream,'read1',stream.read)
            with os.fdopen(fd,'wb') as f:
                while length:
                    if not self.live():
                        raise Refusal(403)
                    chunk = read(min(CHUNK,length))
                    if not chunk or len(chunk)>length:
                        raise Refusal(400)
                    if not self.live():
                        raise Refusal(403)
                    self.progress_until = time.monotonic()+IDLE
                    if len(chunk)>available(folder_fd):
                        raise Refusal(507)
                    f.write(chunk)
                    length -= len(chunk)
                f.flush()
                os.fsync(f.fileno())
            if not self.live():
                raise Refusal(403)
            if Path(name).suffix.lower() in DATA:
                # Storage only. No conversion, extraction, execution or download endpoints.
                # Reject obvious disguised executable / HTML headers as well.
                checkfd = os.open(temp, os.O_RDONLY|os.O_NOFOLLOW, dir_fd=folder_fd)
                with os.fdopen(checkfd, 'rb') as obj:
                    prefix = obj.read(512)
                if (prefix.startswith((b'MZ',b'\x7fELF')) or
                        prefix.removeprefix(b'\xef\xbb\xbf').lstrip().lower().startswith(
                            (b'#!', b'<html', b'<!doctype html', b'<script', b'<svg'))):
                    raise Refusal(415)
            elif not self.portal.validate(folder/temp):
                raise Refusal(415)
            with self.lock:
                if not self.live():
                    raise Refusal(403)
                if not stat.S_ISREG(os.stat(temp,dir_fd=folder_fd,follow_symlinks=False).st_mode):
                    raise Refusal(400)
                try:
                    os.link(temp,name,src_dir_fd=folder_fd,dst_dir_fd=folder_fd,follow_symlinks=False)
                except FileExistsError:
                    raise Refusal(409) from None
        finally:
            try:
                if created:
                    os.unlink(temp,dir_fd=folder_fd)
                    os.fsync(folder_fd)
            finally:
                os.close(folder_fd)


class Handler(BaseHTTPRequestHandler):
    server_version = 'Pi'
    sys_version = ''
    def log_message(self,*args):
        pass
    def reply(self, code, body=b'', html=False):
        self.send_response(code)
        self.send_header('Connection','close')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Content-Type','text/html; charset=utf-8' if html else 'text/plain; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','same-origin')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(body)

    def one(self,name):
        values=self.headers.get_all(name,[])
        return values[0] if len(values)==1 else ''

    def handle_action(self):
        s=self.server.session
        if self.one('Host')!=s.host or not s.active():
            raise Refusal(403)
        if self.command=='GET' and self.path=='/':
            if self.headers.get_all('Origin') and self.one('Origin')!=s.origin:
                raise Refusal(403)
            return self.reply(200,PAGE,True)
        if self.one('Origin')!=s.origin or 'Transfer-Encoding' in self.headers or 'Content-Encoding' in self.headers:
            raise Refusal(403)
        length=self.one('Content-Length')
        if not re.fullmatch('[0-9]{1,20}',length):
            raise Refusal(411)
        if self.command=='POST' and self.path=='/unlock' and int(length)==0:
            return self.reply(200,s.unlock(self.one('X-Pi-Pin')).encode())
        if self.command=='PUT' and self.path=='/upload':
            return s.receive(self.one('X-Pi-Key'),self.one('X-Name'),int(length),self.rfile,
                             lambda folder:self.reply(201,str(available(folder)).encode()))
        raise Refusal(404)

    def do_GET(self):
        try:
            self.handle_action()
        except Refusal as err:
            self.reply(err.args[0])
        except OSError as err:
            self.reply(507 if err.errno==28 else 500)
        except Exception:
            self.reply(500)
    do_POST=do_PUT=do_GET


class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,ip,session):
        self.session=session
        self.clients=set()
        super().__init__((ip,PORT),Handler,bind_and_activate=False)
        try:
            self.subnet=self._bind_interface(ip)
            self.server_bind()
            self.server_activate()
        except BaseException:
            self.server_close()
            raise

    def _bind_interface(self,ip):
        iface,subnet=network(ip,self.socket)
        self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,iface+bytes(1))
        return subnet

    def server_bind(self):
        # Skip HTTPServer's reverse DNS lookup on offline networks.
        self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        self.socket.bind(self.server_address)
        self.server_name,self.server_port=self.socket.getsockname()

    def verify_request(self,request,address):
        return private(address[0]) and ipaddress.IPv4Address(address[0]) in self.subnet

    def process_request(self,request,address):
        with self.session.lock:
            if len(self.clients)>=6 or not self.session.active():
                self.shutdown_request(request)
                return
            request.settimeout(12)
            self.clients.add(request)
        super().process_request(request,address)

    def process_request_thread(self,request,address):
        try:
            super().process_request_thread(request,address)
        finally:
            with self.session.lock:
                self.clients.discard(request)

    def handle_error(self,*args):
        pass


class Portal:
    def __init__(self,folder,validate,changed):
        self.folder=Path(folder)
        self.video_folder=None
        self.validate=validate
        self.changed=changed
        self.guard=threading.RLock()
        self.server=None

    def mode(self):
        if self.video_folder is None:
            return 0
        return 2 if Path(self.video_folder)==self.folder else 1

    def open(self,ip):
        if not private(ip):
            raise ValueError('Not a private address')
        with self.guard:
            self.close()
            session=Session(self,ip)
            server=Server(ip,session)
            self.server=server
            try:
                threading.Thread(target=server.serve_forever,args=(.1,),daemon=True).start()
                self.timer=threading.Timer(TTL,self._expire,args=(server,))
                self.timer.daemon=True
                self.timer.start()
            except BaseException:
                session.closed=True
                server.server_close()
                self.server=None
                raise

    def _expire(self,server):
        with self.guard:
            if self.server is server:
                if server.session.live():
                    self.timer=threading.Timer(1,self._expire,args=(server,))
                    self.timer.daemon=True
                    self.timer.start()
                else:
                    self.close()

    def status(self):
        with self.guard:
            if self.server is not None:
                session=self.server.session
                if session.live():
                    ttl=min(TTL,max(1,math.ceil(session.deadline-time.monotonic())))
                    return session.origin,session.pin,ttl
                self.close()
            return '','',0

    def close(self):
        with self.guard:
            server=self.server
            if server is None:
                return
            self.server=None
            session=server.session
            with session.lock:
                session.closed=True
                clients=list(server.clients)
            self.timer.cancel()
            for client in clients:
                with contextlib.suppress(OSError):
                    client.shutdown(socket.SHUT_RDWR)
            try:
                server.shutdown()
            finally:
                server.server_close()
