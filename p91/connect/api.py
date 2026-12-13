"""Authenticated local API. Only the two pairing endpoints accept unpaired clients."""
import contextlib,hashlib,ipaddress,json,logging,os,re,ssl,threading,time
from http.server import BaseHTTPRequestHandler,HTTPServer
from socketserver import TCPServer,ThreadingMixIn
from urllib.parse import parse_qs,urlsplit
from . import hardware,assistant,files,tft
from .state import Store,Jobs,Pairing,need,Error

class Core:
    def __init__(self,home,tag,rpc,hw=hardware.snapshot,video=None):
        self.db=Store(home);self.jobs=Jobs(self.db);self.pair=Pairing(self.db,tag)
        self.files=files.Files(self.jobs,scratch=home);self.rpc=rpc;self.hw=hw;self.ap=False
        self.tft=tft.Screen(self.pair,self.jobs,self.snapshot,lambda:self.rpc('usb'))
        self.video=video
        self.display_gate=threading.Lock()
        self.last_frame=None
        self.pair.on_revoke=self.revoke
        self.uploads=threading.BoundedSemaphore(2)
        self.ai_history={}
    def snapshot(self):
        hw=self.hw()
        if self.ap:
            for r in hw['network']:
                if r['role']=='builtin_wifi':r['ap']=True
        return hw
    def revoke(self,uid):
        self.jobs.revoke(uid);self.files.remote.pop(uid,None);self.ai_history.pop(uid,None)
        if self.video:
            with contextlib.suppress(Exception):getattr(self.video,"revoke",self.video.close)(uid)
    def status(self,uid,grant):
        hw=self.snapshot();health=self.rpc('health')
        self.ap=health.get('ap',False)
        if not grant:
            hw['usb']=[{k:x[k] for k in ('label','kind','status','app') if k in x} for x in hw['usb']]
            hw['network']=[{k:x.get(k) for k in ('ifname','role','link','default','selected')} for x in hw['network']]
            health={**health,'camera':{'status':health['camera']['status']}}
            hw['conflicts']=['Trùng dải mạng']*len(hw['conflicts'])
        return dict(version='09.1',control=grant,tag=self.pair.tag,**hw,**health,
            screen=self.tft.info if grant else {'page':self.tft.info.get('page','')},
            tasks=self.jobs.read(uid)[:6],connected=self.pair.panel()[3],time=int(time.time()))
    def display(self,uid,op,*args):
        # A displayed frame authorizes at most one contact from its owner.
        # No cached contact may survive a page change, timeout or competing controller.
        need(self.display_gate.acquire(False),'Màn hình đang cập nhật.',409)
        try:
            last,self.last_frame=self.last_frame,None
            if op in ('TAP','TEXT'):
                need(last and last[0]==uid and 0<=time.monotonic()-last[1]<2.6,
                     'Màn hình đã thay đổi. Chờ ảnh mới rồi chạm lại.',409)
            result=self.tft.call(op,*args)
            if op=='FRAME':self.last_frame=(uid,time.monotonic())
            return result
        finally:self.display_gate.release()

    def get(self,path,uid,grant,params):
        if path=='state':return self.status(uid,grant)
        if path=='tasks':return self.jobs.read(uid)
        need(grant,'Thiết bị chỉ được xem trạng thái.',403)
        if path=='frame':return self.display(uid,'FRAME')
        if path=='files':return self.files.listing(uid,params)
        if path=='camera/frame':return self.video.jpeg(uid)
        if path=='camera/profiles':return self.video.profiles(uid)
        if path=='paper':
            from . import paper
            return paper.status(uid)
        if path=='network':return self.rpc('network',dict(payload={'op':'status'},peer=''))
        if path=='serial':
            from .serial import observe
            return observe(params,self.hw())
        raise Error('Không tìm thấy chức năng.',404)
    def post(self,path,uid,d,peer):
        if path=='screen':
            op=d['op']
            if op=='tap':
                x,y=d['x'],d['y'];need(type(x)==int and type(y)==int and 0<=x<480 and 0<=y<320)
                return self.display(uid,'TAP',x,y)
            if op=='open':
                need(re.fullmatch('[a-z-]{2,16}',d['page']))
                return self.display(uid,'OPEN',d['page'])
            if op=='light':
                need(type(d['on'])==bool)
                return self.display(uid,'LIGHT',int(d['on']))
            if op=='text':
                need(re.fullmatch('[ -~]{1,80}',d['text']))
                return self.display(uid,'TEXT',d['text'])
        if path=='network':return self.rpc('network',dict(payload=d,peer=peer))
        if path=='camera/ip':return self.rpc('temporary',dict(d,uid=uid))
        if path=='camera/open':return self.video.open(uid,d)
        if path=='camera/close':self.video.close(uid);return {'ok':True}
        if path=='camera/save':return self.video.save(uid,d,self.files)
        if path=="camera/forget":self.video.forget(uid,d["id"]);return {"ok":True}
        if path=='storage':return self.files.change(uid,d)
        if path=='smb':return self.files.connect(uid,d)
        if path=='transfer':return self.files.transfer(uid,d)
        if path=='eject':
            need(not self.jobs.active,'Chờ tác vụ hoàn tất.')
            return self.rpc('eject',d)
        if path=='tasks':return self.jobs.change(uid,d['id'],d['op'])
        if path=='paper':
            from . import paper
            return paper.run(uid,d,self.files,self.jobs)
        if path=='ai':
            hw=self.hw();info=self.rpc('health')
            key=hashlib.sha256(json.dumps([d.get('text'),hw['internet'],[x['kind'] for x in hw['usb']],self.tft.info.get('page')],ensure_ascii=False).encode()).hexdigest()
            last=self.ai_history.get(uid)
            if last and last[0]==key and time.monotonic()-last[1]<90 and d.get('online'):
                d['online']=False
            out=assistant.ask(d,hw,self.tft.info,info['camera'],self.rpc)
            if out.get('warning'):self.ai_history[uid]=(key,time.monotonic())
            if last and last[0]==key and not d.get('online'):out['warning']='Bước GPT vừa thất bại. Đã chuyển sang kiểm tra cục bộ.'
            if out.get('source')=='GPT':self.ai_history.pop(uid,None)
            return out
        raise Error('Thao tác chưa hỗ trợ.',404)

def local(ip):
    try:addr=ipaddress.IPv4Address(ip)
    except ValueError:return False
    return addr.is_loopback or any(addr in ipaddress.ip_network(net) for net in ('192.168.0.0/16','10.0.0.0/8','172.16.0.0/12','169.254.0.0/16'))

class Server(ThreadingMixIn,HTTPServer):
    daemon_threads=True
    allow_reuse_address=True
    allow_reuse_port=False
    def __init__(self,addr,app,tls):
        self.app=app;self.tls=tls;self.guard=threading.BoundedSemaphore(10)
        super().__init__(addr,Handler)
    def server_bind(self):
        # Allow restart after closed HTTPS sessions, never a shared listener.
        # Skip HTTPServer's reverse DNS lookup on isolated networks.
        TCPServer.server_bind(self)
        self.server_name='Pi Connect';self.server_port=self.server_address[1]
    def verify_request(self,request,address):
        return local(address[0]) and self.guard.acquire(False)
    def process_request_thread(self,request,address):
        try:
            request.settimeout(7)
            with self.tls.wrap_socket(request,server_side=True) as tls:
                tls.settimeout(40)
                self.finish_request(tls,address)
        except (OSError,ValueError):pass
        finally:self.guard.release();request.close()

_logger=logging.getLogger('pi-connect.upload')

class UploadBody:
    """Track bytes consumed, separately from bounded legacy request cleanup."""
    def __init__(self,handler,n,expect):
        self.handler=handler
        self.size=n
        self.expect=expect
        self.stage='authorize'
        self.received=0
        self.discarded=0
    def ready(self):
        if self.expect:
            # No body permission until authentication, idempotency, active
            # transfer limits, destination, space and file creation succeeded.
            self.handler.wfile.write(b'HTTP/1.1 100 Continue\r\n\r\n')
            self.handler.wfile.flush()
        self.stage='receive'
    def read(self,n):
        buf=self.handler.rfile.read(n)
        self.received+=len(buf)
        if self.received==self.size:self.stage='verify'
        return buf
    def discard(self):
        # 09.0 sends a body straight away. For modest requests, drain the
        # exact remainder BEFORE the error reply, without waiting for EOF.
        # Do not read an unaccepted 100-continue body or unbounded payloads.
        if self.expect and self.stage not in ('receive','verify'):return
        left=self.size-self.received
        if not 0<left<=2*1024**2:return
        stop=time.monotonic()+1.5
        sock=self.handler.connection
        previous=sock.gettimeout()
        try:
            while left:
                delay=stop-time.monotonic()
                if delay<=0:break
                sock.settimeout(min(delay,.3))
                part=self.handler.rfile.read1(min(left,65536))
                if not part:break
                left-=len(part)
                self.discarded+=len(part)
        finally:
            sock.settimeout(previous)
    def report(self,code,reason):
        # Never emit the request path, file name, peer, token or payload.
        _logger.warning('upload stage=%s error=%s http=%d expected=%d received=%d discarded=%d expect=%d',
            self.stage,reason,code,self.size,self.received,self.discarded,int(self.expect))

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    server_version='PiConnect';sys_version=''
    def log_message(self,*args):pass
    def send(self,code,value):
        if isinstance(value,bytes):
            mime='image/png' if value.startswith(b'\x89PNG') else 'image/jpeg';body=value
        else:
            mime='application/json; charset=utf-8'
            body=json.dumps(value,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
        self.begin(code,mime,len(body));self.wfile.write(body)
    def begin(self,code,mime,length):
        self.started=True;self.send_response(code)
        self.send_header('Content-Type',mime);self.send_header('Content-Length',str(length))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Connection','close');self.end_headers()
    def handle_expect_100(self):
        # BaseHTTPRequestHandler would otherwise send permission before work().
        return True
    def body(self,n):
        data=json.loads(self.rfile.read(n))
        need(isinstance(data,dict))
        return data
    def work(self):
        self.close_connection=True;self.started=False
        app=self.server.app;peer=self.client_address[0];incoming=None
        try:
            url=urlsplit(self.path)
            need(self.path.startswith('/v1/') and not url.netloc and not url.fragment and len(self.path)<=4096)
            path=url.path[4:]
            need('Transfer-Encoding' not in self.headers and not self.headers.get('Origin') and
                all(len(self.headers.get_all(k,[]))<=1 for k in ('Authorization','Content-Length','Host')))
            raw_length=self.headers.get('Content-Length')
            if self.command=='PUT':need(raw_length is not None,'Thiếu kích thước tệp.',411)
            need(raw_length is None or re.fullmatch('[0-9]{1,12}',raw_length))
            n=int(raw_length or '0')
            expect=self.headers.get_all('Expect',[])
            need(not expect or (len(expect)==1 and expect[0].strip().lower()=='100-continue' and
                 self.request_version=='HTTP/1.1' and self.command=='PUT' and path=='upload' and n>0),
                 'Chỉ gửi yêu cầu chờ xác nhận cho tệp có dữ liệu.',417)
            need(0<=n<=(8*1024**3 if self.command=='PUT' else 3600000 if path=='ai' else 24576),'Dữ liệu quá lớn.',413)
            if self.command=='PUT' and path=='upload':
                incoming=UploadBody(self,n,bool(expect))
            args=parse_qs(url.query,keep_blank_values=True,max_num_fields=16)
            need(all(len(v)==1 for v in args.values()))
            params={k:v[0] for k,v in args.items()}
            if path in ('pair/start','pair/finish') and self.command=='POST':
                need(n<=1024 and not params)
                fn=app.pair.start if path=='pair/start' else app.pair.finish
                self.send(200,fn(self.body(n),peer));return
            auth=self.headers.get('Authorization','')
            need(auth.startswith('Bearer '),'Hãy ghép điện thoại với Pi trước.',401)
            uid,grant=app.pair.check(auth[7:],self.command!='GET')
            def live():app.pair.check(auth[7:],True)
            if self.command=='GET':
                if path=='download':
                    live()
                    with app.files.download(uid,params) as (fd,size):
                        self.begin(200,'application/octet-stream',size)
                        while size:
                            live();buf=os.read(fd,min(131072,size))
                            if not buf:break
                            self.wfile.write(buf);size-=len(buf)
                    return
                answer=app.get(path,uid,grant,params)
            elif self.command=='PUT' and path=='upload':
                app.db.once(uid,params.get('rid'))
                need(app.uploads.acquire(False),'Đang nhận hai tệp. Vui lòng chờ.',409)
                try:
                    incoming.stage='prepare'
                    answer=app.files.upload(uid,params,incoming,n,live,ready=incoming.ready)
                    incoming.stage='complete'
                finally:app.uploads.release()
            elif self.command=='POST':
                d=self.body(n);live();app.db.once(uid,d.pop('rid',None))
                answer=app.post(path,uid,d,peer)
            else:raise Error('Địa chỉ không hợp lệ.',404)
            app.pair.check(auth[7:])
            self.send(200,answer)
        except Exception as e:
            if self.started:return
            if isinstance(e,Error):code,msg=e.status,str(e)
            elif isinstance(e,files.CapacityError):code,msg=507,str(e)
            elif files.is_full(e):code,msg=507,'Đích lưu hết chỗ, vượt hạn mức hoặc không hỗ trợ kích thước tệp. Hãy chọn nơi lưu khác.'
            elif isinstance(e,files.s.StoreError):code,msg=409,str(e)
            elif isinstance(e,(KeyError,ValueError,TypeError,IndexError,OverflowError)):code,msg=400,'Dữ liệu không hợp lệ.'
            else:code,msg=503,'Chức năng chưa sẵn sàng. Kiểm tra dịch vụ hoặc thiết bị.'
            if incoming:
                with contextlib.suppress(OSError):incoming.discard()
                if code>=500 or incoming.stage in ('receive','verify'):
                    incoming.report(code,type(e).__name__)
            with contextlib.suppress(OSError):
                self.send(code,dict(error=msg))
                if incoming is None and not self.headers.get('Expect') and self.headers.get('Content-Length','0')!='0':
                    # Legacy non-upload error. Bound any pending TLS input.
                    deadline=time.monotonic()+.25
                    self.connection.settimeout(.15)
                    for _ in range(32):
                        if time.monotonic()>deadline or not self.rfile.read1(16384):break
    do_GET=do_POST=do_PUT=work
