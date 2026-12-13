"""Bounded identity, revocation, anti-replay and independent task journal."""
import collections, contextlib, hashlib, json, re, secrets, sqlite3, threading, time
from pathlib import Path

class Error(Exception):
    def __init__(self,message,status=400):
        self.status=status
        super().__init__(message)

def need(ok,msg='Yêu cầu không hợp lệ.',status=400):
    if not ok: raise Error(msg,status)

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

class Store:
    def __init__(self,home):
        home=Path(home);home.mkdir(parents=True,mode=0o700,exist_ok=True)
        self.lock=threading.RLock()
        self.db=sqlite3.connect(home/'events.db',check_same_thread=False,isolation_level=None)
        self.db.executescript("""
        PRAGMA busy_timeout=4000;
        CREATE TABLE IF NOT EXISTS devices (id TEXT PRIMARY KEY,name TEXT,auth TEXT UNIQUE,control INTEGER,saved INTEGER);
        CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY,owner TEXT,title TEXT,device TEXT,started INTEGER,updated INTEGER,state TEXT,done INTEGER,total INTEGER,note TEXT);
        CREATE TABLE IF NOT EXISTS ops (owner TEXT,key TEXT,at INTEGER,PRIMARY KEY(owner,key));
        DELETE FROM devices WHERE saved=0;
        UPDATE jobs SET state='interrupted',note='Dịch vụ đã khởi động lại. Kiểm tra tệp đích trước khi thử lại.'
         WHERE state IN ('queued','running','paused');
        """)
        self.db.row_factory=sqlite3.Row
    def sql(self,s,a=()):
        with self.lock:return self.db.execute(s,a).fetchall()
    def once(self,owner,key):
        need(isinstance(key,str) and re.fullmatch(r'[A-Za-z0-9_-]{12,64}',key),'Thiếu mã thao tác.')
        stamp=int(time.time())
        with self.lock:
            self.sql('DELETE FROM ops WHERE at<?',(stamp-7*86400,))
            need(self.sql('SELECT count(*) FROM ops WHERE owner=?',(owner,))[0][0]<25000,'Quá nhiều thao tác.',429)
            try:self.sql('INSERT INTO ops VALUES(?,?,?)',(owner,key,stamp))
            except sqlite3.IntegrityError:raise Error('Thao tác này đã được tiếp nhận. Xem trạng thái trước khi thử lại.',409)
    def close(self): self.db.close()

class Pairing:
    def __init__(self,store,tag,clock=time.monotonic):
        self.s,self.tag,self.now=store,tag,clock
        self.until=0; self.pending=None;self.seen={};self.lock=store.lock
        self.on_revoke=lambda uid:None
    def arm(self):
        with self.lock:self.until=self.now()+120;self.pending=None
    def expire(self):
        t=self.now()
        if t>=self.until:self.pending=None
        for r in self.s.sql('SELECT id FROM devices WHERE saved=0'):
            if t-self.seen.get(r[0],-1000)>90:self.revoke(r[0])
    def start(self,data,ip):
        with self.lock:
            self.expire()
            need(self.now()<self.until,'Chọn Ghép điện thoại trên Pi trước.',403)
            need(not self.pending,'Pi đang xác nhận một điện thoại khác.',409)
            need(len(self.list())<16,'Hãy thu hồi một thiết bị cũ trước.',409)
            name=''.join(c for c in str(data.get('name','')) if c.isprintable())[:32].strip()
            need(bool(name),'Tên điện thoại trống.')
            method='USB' if ip=='127.0.0.1' else ('USB mạng' if 'usb' in str(data.get('method')).lower() else 'LAN/Wi-Fi')
            pid=secrets.token_hex(8)
            self.pending=dict(id=pid,name=name,ip=ip,method=method,code='%08d'%secrets.randbelow(10**8),attempts=0,accepted=False)
            return dict(id=pid,tag=self.tag)
    def approve(self,pid,remember,reconnect,control):
        with self.lock:
            self.expire()
            if self.pending and secrets.compare_digest(pid,self.pending['id']):
                self.pending.update(accepted=True,saved=bool(remember and reconnect),control=bool(control))
    def deny(self,pid):
        with self.lock:
            if self.pending and self.pending['id']==pid:self.pending=None;self.until=0
    def finish(self,data,ip):
        with self.lock:
            self.expire();p=self.pending
            need(p and p['id']==data.get('id') and p['ip']==ip,'Lượt ghép không hợp lệ hoặc đã hết hạn.',403)
            need(p['accepted'],'Hãy bấm Chấp nhận trên màn hình Pi.',409)
            code=str(data.get('code',''))
            if not re.fullmatch('[0-9]{8}',code) or not secrets.compare_digest(code,p['code']):
                p['attempts']+=1
                if p['attempts']>=4:self.deny(p['id'])
                raise Error('Mã xác nhận không đúng.',403)
            token=secrets.token_urlsafe(32)
            self.s.sql('INSERT INTO devices VALUES (?,?,?,?,?)',(p['id'],p['name'],digest(token),p['control'],p['saved']))
            self.seen[p['id']]=self.now();self.deny(p['id'])
            return dict(token=token,name='Pi 3 · '+self.tag[:6],remember=p['saved'],control=p['control'])
    def list(self):
        return [dict(r) for r in self.s.sql('SELECT id,name,control,saved FROM devices ORDER BY rowid')]
    def check(self,token,control=False):
        with self.lock:
            self.expire()
            need(token and len(token)<128,'Hãy kết nối lại với Pi.',401)
            rows=self.s.sql('SELECT id,control FROM devices WHERE auth=?',(digest(token),))
            need(rows,'Điện thoại chưa ghép đôi hoặc quyền đã bị thu hồi.',401)
            uid,grant=rows[0]
            need(not control or grant,'Điện thoại này chỉ có quyền xem trạng thái.',403)
            self.seen[uid]=self.now()
            return uid,bool(grant)
    def revoke(self,uid):
        with self.lock:
            self.s.sql('DELETE FROM devices WHERE id=?',(uid,))
            self.seen.pop(uid,None);self.on_revoke(uid)
    def panel(self):
        with self.lock:
            self.expire()
            return max(0,int(self.until-self.now())),dict(self.pending or {}),self.list(),sum(self.now()-v<16 for v in self.seen.values())

class Handle:
    def __init__(self,jobs,jid,owner):
        self.jobs,self.id,self.owner=jobs,jid,owner
        self.stop=threading.Event();self.paused=threading.Event()
        self.done=self.total=0;self.last=0;self.cancel_fn=None;self.rate=None;self.origin=None
    def log(self,state,msg):
        self.jobs.s.sql('UPDATE jobs SET updated=?,state=?,done=?,total=?,note=? WHERE id=?',
            (int(time.time()),state,self.done,self.total,str(msg)[:150],self.id))
    def progress(self,done,total):
        self.done,self.total=done,total
        now=time.monotonic()
        if self.origin is None or done<self.origin[1]:
            self.origin=(now,done)
        if now-self.last>1:
            sec=now-self.origin[0]
            bps=int((done-self.origin[1])/sec) if sec>=1 else 0
            self.rate=(now,bps,(total-done+bps-1)//bps) if bps>0 and total>done else None
            self.log('running','Đang thực hiện');self.last=now
        self.check()
    def check(self):
        if self.paused.is_set():
            self.log('paused','Đã tạm dừng giữa hai khối dữ liệu.')
            while self.paused.is_set() and not self.stop.wait(.25):pass
            self.last=0;self.origin=None;self.rate=None
        need(not self.stop.is_set(),'Đã hủy tác vụ.',409)
    def cancel(self):
        self.stop.set()
        if self.cancel_fn:self.cancel_fn()

class Jobs:
    def __init__(self,store):
        self.s=store;self.active={};self.lane=threading.Lock()
    def submit(self,owner,title,device,worker):
        with self.s.lock:
            need(len(self.active)<8,'Hàng đợi đã đầy.',429)
            jid=secrets.token_hex(8);h=Handle(self,jid,owner)
            t=int(time.time())
            self.s.sql('DELETE FROM jobs WHERE id NOT IN (SELECT id FROM jobs ORDER BY rowid DESC LIMIT 150) AND state NOT IN ("running","paused","queued")')
            self.s.sql('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?)',(jid,owner,title,device,t,t,'queued',0,0,'Chờ tới lượt'))
            self.active[jid]=h
        def start():
            try:
                with self.lane:
                    h.check();h.log('running','Đang xử lý')
                    result=worker(h)
                    h.log('done',result or 'Hoàn tất')
            except Exception as exc:
                h.log('cancelled' if h.stop.is_set() else 'failed','Đã hủy. Kiểm tra phần đã ghi.' if h.stop.is_set()
                      else str(exc) if isinstance(exc,Error) else 'Không hoàn tất. Kiểm tra quyền, ổ đĩa và kết nối.')
            finally:
                with self.s.lock:self.active.pop(jid,None)
        threading.Thread(target=start,daemon=True).start()
        return dict(job=jid)
    def change(self,uid,jid,op):
        with self.s.lock:
            h=self.active.get(jid);need(h and h.owner==uid,'Tác vụ đã kết thúc hoặc không thuộc điện thoại.',409)
            if op=='cancel':h.cancel()
            elif op=='pause':h.paused.set()
            elif op=='resume':h.paused.clear()
            else:raise Error('Thao tác tác vụ không hợp lệ.')
        return {'ok':True}
    def read(self,uid):
        with self.s.lock:
            rows=[dict(r) for r in self.s.sql('SELECT * FROM jobs WHERE owner=? ORDER BY rowid DESC LIMIT 48',(uid,))]
            for r in rows:
                h=self.active.get(r['id'])
                rate=h.rate if h else None
                if rate and r['state']=='running' and time.monotonic()-rate[0]<4:
                    r.update(bps=rate[1],eta=rate[2])
            return rows
    def revoke(self,uid):
        with self.s.lock:
            for h in list(self.active.values()):
                if h.owner==uid:h.cancel()

