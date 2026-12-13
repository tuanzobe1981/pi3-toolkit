"""Network Share UI. A worker runs with pi3media privileges and no public listener."""
import os, stat, re, threading, socket, json, tempfile, select, subprocess, ipaddress, time
def servers(data):
    out=set()
    for line in data.splitlines()[:512]:
        a=line.split(';',9)
        if (len(a)!=10 or a[0]!='=' or a[1] not in ('eth0','wlan0') or
            a[2]!='IPv4' or a[4] not in ('_smb._tcp','_workstation._tcp') or a[5]!='local'):continue
        try:addr=ipaddress.IPv4Address(a[7])
        except ValueError:continue
        if not any(addr in ipaddress.IPv4Network(n) for n in ('192.168.0.0/16','172.16.0.0/12','10.0.0.0/8')):continue
        out.add(str(addr))
    return sorted(out,key=ipaddress.IPv4Address)[:128]

def adverts():
    # Enumerate advertised services only. Do not contact advertised addresses.
    if not os.path.exists('/usr/bin/avahi-browse'):return []
    data=bytearray()
    with subprocess.Popen(['/usr/bin/avahi-browse','-aprtkl','-d','local'],stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,close_fds=True) as p:
        end=time.monotonic()+10
        try:
            while len(data)<256*1024 and time.monotonic()<end:
                if not select.select([p.stdout],[],[],.3)[0]:continue
                buf=os.read(p.stdout.fileno(),4096)
                if not buf:break
                data.extend(buf)
        finally:
            if p.poll() is None:p.kill()
    return servers(data.decode('utf8','replace'))

def note(msg):return ('text',msg,'')
def btn(txt,op):return ('button',txt,op)
def pair(txt,op):return ('pair',txt,op)
def tri(txt,op):return ('triple',txt,op)
def value(txt,op):return ('input',txt,op)
def safe(name):return ''.join(c for c in name if c.isprintable()).replace('|','-')[:45]

class App:
    PROFILE='/var/lib/pi3media/.pi3-share-v1'
    PROTOS=('SMB','SFTP','FTP','FTPS','WebDAV','NFS')
    def __init__(self):
        self.db=Store()
        self.clear()
        self.found=[];self.scanning=False;self.error=False
        self.side='Pi';self.dirs={i:() for i in ('Pi','USB','Net')}
        self.page=0;self.selected=None;self.clip=None;self.rows=[];self.challenge=None
        self.online=False
    def clear(self):
        self.proto='SMB';self.host=self.user=self.password=self.base='';self.port=0
        self.saved=False;self.remember=False
    def save(self):
        # Explicit opt-in, outside every export and user-visible folder. Never save the password.
        obj=[self.proto,self.host,self.port,self.base,self.user]
        fd,tmp=tempfile.mkstemp(dir=os.path.dirname(self.PROFILE))
        try:
            with os.fdopen(fd,'w') as f:json.dump(obj,f);f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.PROFILE)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
    def restore(self):
        fd=os.open(self.PROFILE,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'r') as f:
            st=os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_size>4096:raise ValueError
            proto,host,port,base,user=json.load(f)
        if proto not in self.PROTOS or type(port)!=int or not 0<=port<65536:raise ValueError
        if any(not isinstance(s,str) or len(s)>250 or not s.isascii() or not s.isprintable() for s in (host,base,user)):raise ValueError
        self.clear();self.proto,self.host,self.port,self.base,self.user=proto,host,port,base,user
        self.remember=True
    def search(self):
        if self.scanning:return
        self.scanning=True
        def scan():
            try:self.found=adverts()
            except Exception:self.found=[]
            finally:self.scanning=False
        threading.Thread(target=scan,daemon=True).start()
    def home(self):
        self.password='';self.selected=None
        return [note('SMB 2/3 · NAS · Truyền tệp'),pair('Máy trong LAN|Nhập máy chủ','lan|new'),
            pair('Đã ghi nhớ|Phiên hiện tại','saved|Net'),pair('Tệp trên Pi|USB đã gắn','Pi|USB'),
            btn('Chia sẻ cho Windows','export'),
            pair('Bỏ chọn tệp|Ngắt kết nối','drop|disconnect')]
    def browse(self,reset=False):
        if self.side=='Net' and not self.online:raise StoreError('Chưa có phiên. Chọn máy chủ trước.')
        self.rows=self.db.listing(self.side,self.dirs[self.side])
        return self.page_view(0 if reset else self.page)
    def page_view(self,index):
        total=max(1,(len(self.rows)+2)//3);self.page=max(0,min(total-1,index))
        root='/'.join(self.dirs[self.side])
        out=[note('%s %d/%d · /%s'%(self.side,self.page+1,total,safe(root)[-27:]))]
        for i,(name,d,size) in enumerate(self.rows[3*self.page:3*self.page+3]):
            out.append(btn(('Thư mục · ' if d else '')+safe(name),'row'+str(i)))
        if not self.rows:out.append(note('Thư mục trống.'))
        while len(out)<4:out.append(note(' '))
        return out+[tri('Trước|Lên một cấp|Sau','prev|up|next'),tri('Nguồn|Làm mới|'+('Dán' if self.clip else 'Chọn tệp'),'home|reload|paste')]
    def ask(self,what,op):
        self.challenge=op
        return [note(what),note('Tệp '+safe((self.clip[1] if op=='paste' else self.selected)[-1])),
                note('Đích '+self.side+' /'+safe('/'.join(self.dirs[self.side]))),
                note('Kiểm tra đúng tệp và quyền truy cập.'),
                pair('Hủy|Đồng ý','reload|agree')]
    def login(self):
        return [note(self.proto+' · '+safe(self.host)),note('Tài khoản · Có thể dùng DOMAIN\\user'),
             value(self.user,'user'),pair('Quay lại|Tiếp tục','new|user')]
    def handle(self,op,txt):
        self.error=False
        try:return self.step(op,txt)
        except (StoreError,OSError,ValueError) as exc:
            self.password='';self.error=True;self.challenge=None
            msg=str(exc) if isinstance(exc,StoreError) else 'Kiểm tra tệp, địa chỉ và quyền truy cập.'
            return [note('Chưa hoàn tất thao tác'),note(msg[:45]),note(msg[45:90]),pair('Về nguồn|Thử đọc lại','home|reload')]
    def step(self,op,txt):
        decision,self.challenge=self.challenge,None
        if op=='open':self.search();return self.home()
        if op=='home':return self.home()
        if op=='disconnect':
            self.db.disconnect();self.clear();self.online=False;self.dirs['Net']=();self.clip=None
            return self.home()
        if op=='drop':self.clip=None;return self.home()
        if op=='export':return [note('Chia sẻ chỉ đọc trong mạng cục bộ'),note('Phiên riêng có mật khẩu, tối đa 10 phút.'),
                         note('Chỉ bật trên mạng tin cậy.'),pair('Từ Pi|Từ USB','publishpi|publishusb'),btn('Hủy','home')]
        if op in ('lan','seek','left','right'):
            if op=='seek':self.search()
            if op=='lan':self.p=0
            self.p=min(max(0,(len(self.found)-1)//3),max(0,self.p+(op=='right')-(op=='left')))
            self.devices=self.found[self.p*3:self.p*3+3]
            rows=[note('Đang nhận mDNS · Chạm Làm mới' if self.scanning else 'Máy tự giới thiệu · Chọn đúng máy')]
            rows+=[btn(ip,'dev'+str(i)) for i,ip in enumerate(self.devices)]
            if not self.devices:rows.append(note('Có thể nhập IP hoặc tên máy chủ.'))
            return rows+[tri('Trước|Làm mới|Sau','left|seek|right'),pair('Về nguồn|Nhập tay','home|new')]
        if op=='new':
            self.clear()
            return [note('Chọn giao thức'),pair('SMB 2/3|SFTP','SMB|SFTP'),pair('FTPS|FTP','FTPS|FTP'),
                pair('WebDAV|NFS đã gắn','WebDAV|NFS'),btn('Về nguồn','home')]
        if op=='saved':
            if not os.path.exists(self.PROFILE):return [note('Chưa lưu cấu hình máy chủ.'),btn('Về nguồn','home')]
            self.restore()
            return [note(self.proto+' · '+safe(self.host)),note('Tài khoản '+safe(self.user)),
                    pair('Xóa cấu hình|Đăng nhập','forget|login'),btn('Hủy','home')]
        if op=='forget':return [note('Xóa cấu hình đã lưu trên Pi?'),pair('Hủy|Xóa','home|forgetyes')]
        if op=='forgetyes':os.unlink(self.PROFILE);return self.home()
        if op=='login':return self.login()
        if op.startswith('dev'):
            self.clear();self.host=self.devices[int(op[3:])]
            return self.login()
        if op in self.PROTOS:
            self.proto=op
            if op=='NFS':return self.attach()
            return [note(op+' · Tên máy hoặc địa chỉ IP'),
                note('FTP gửi mật khẩu rõ. Nên dùng FTPS.' if op=='FTP' else 'Ví dụ  192.168.1.20  hoặc  nas.local'),
                value('','address'),note('Có thể kèm cổng và /thư-mục.'),
                pair('Quay lại|Tiếp tục','new|address')]
        if op=='address':
            host,_,self.base=txt.strip().partition('/')
            self.host,sep,port=host.partition(':')
            if not self.host or (sep and (not port.isdigit() or not 1<=int(port)<=65535)):raise ValueError
            self.port=int(port) if sep else 0
            return self.login()
        if op=='user':
            self.user=txt
            return [note('Mật khẩu · '+safe(self.host)),('secret','','signin'),
                    note('Tùy chọn lưu địa chỉ và tài khoản.'),
                    pair('Đăng nhập|Vào và lưu','signin|keep'),btn('Hủy','home')]
        if op in ('signin','keep'):
            self.password=txt;self.remember=op=='keep'
            return self.attach()
        if op in self.dirs:self.side=op;return self.browse(True)
        if op in ('prev','next'):return self.page_view(self.page+(1 if op=='next' else -1))
        if op=='reload':return self.browse()
        if op=='up':
            if not self.dirs[self.side]:return self.home()
            self.dirs[self.side]=self.dirs[self.side][:-1];return self.browse(True)
        if op.startswith('row'):
            name,d,size=self.rows[3*self.page+int(op[3:])]
            self.selected=self.dirs[self.side]+(name,)
            if d:self.dirs[self.side]=self.selected;return self.browse(True)
            return [note(safe(name)),note(str(size)+' byte'),pair('Sao chép|Cắt','copy|cut'),
                   pair('Đổi tên|Xóa','rename|delete'),btn('Hủy','reload')]
        if op in ('copy','cut'):
            self.clip=(self.side,self.selected,op=='cut')
            return [note('Chọn nơi đến, mở thư mục rồi nhấn Dán.'),tri('Pi|USB|Mạng','Pi|USB|Net'),btn('Hủy','drop')]
        if op=='paste':
            if not self.clip:raise StoreError('Chọn một tệp trước.')
            return self.ask('Chuyển và xóa bản gốc sau xác minh?' if self.clip[2] else 'Sao chép tệp vào đây?','paste')
        if op=='rename':
            return [note('Đổi tên '+safe(self.selected[-1])),value('','newname'),pair('Hủy|Tiếp tục','reload|newname')]
        if op=='newname':self.newname=txt;return self.ask('Đổi thành '+safe(txt)+'?','rename')
        if op=='delete':return self.ask('Xóa vĩnh viễn tệp đã chọn?','delete')
        if op=='agree' and decision:
            if decision=='rename':self.db.rename(self.side,self.selected,self.newname)
            elif decision=='delete':self.db.delete(self.side,self.selected)
            elif decision=='paste':
                src,parts,move=self.clip
                self.db.copy(src,parts,self.side,self.dirs[self.side],move=move)
                self.clip=None
            self.selected=None
            return [note('Đã hoàn tất thao tác.'),btn('Xem thư mục','reload')]
        return self.home()
    def attach(self):
        self.online=False
        if self.clip and self.clip[0]=='Net':self.clip=None
        self.dirs['Net']=()
        try:self.db.connect(self.proto,self.host,self.user,self.password,self.port,self.base)
        finally:self.password=''
        self.side='Net';self.rows=self.db.listing('Net',())
        self.online=True
        if self.remember:self.save()
        return self.page_view(0)
