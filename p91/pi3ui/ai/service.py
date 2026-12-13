"""Private Pi3AI socket. A menu action or an overlay request initiates a turn."""
from pathlib import Path
from dataclasses import dataclass, field
import time
import argparse, json, os, re, socket, stat, struct, sys, tempfile, threading
if __name__=='__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from provider import Client, ProviderError, allowed_model, key_ready
from core import Engine, store, clean, APPS, parse_facts, overlay_facts

ROOT=Path('/var/lib/pi3ai')
RUN=Path('/run/pi3ai')
ERR={'auth':'Khóa GPT không hợp lệ hoặc đã bị thu hồi.', 'key':'Chưa nạp được khóa GPT trên Pi.',
     'timeout':'Hết thời gian kết nối GPT.', 'ratelimit':'Kiểm tra hạn mức GPT và thử lại sau.',
     'network':'Chưa kết nối được OpenAI.', 'model':'Chọn lại mô hình GPT.'}
def private(path,content):
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as out:out.write(content)
        os.replace(tmp,path)
    finally:Path(tmp).unlink(missing_ok=True)
def models(rows):
    if not isinstance(rows,list):return []
    return list(dict.fromkeys(x for x in rows if allowed_model(x)))[:256]
@dataclass
class Turn:
    ident: str
    args: tuple
    model: str
    expires: float
    cancel: threading.Event = field(default_factory=threading.Event)
    started: bool = False
    draft: dict | None = None
    sent: bytes = b''


def overlay_bytes(ident, kind, lines, choices=()):
    # Only the service supplies protocol separators, never language model text.
    if not lines or any(not line or not line.isprintable() for line in lines):
        raise ValueError('lines')
    if choices:
        if kind not in ('READ', 'RULE') or len(choices)>2 or any(
                item not in ('check', 'explain', 'fix', 'retry') for item in choices):
            raise ValueError('choices')
        lines = [*lines, 'next\t'+'\t'.join(choices)]
    payload = ('\n'.join([ident, kind, *lines])+'\n').encode()
    if len(payload)>8192:
        raise ValueError('oversized')
    return payload


class Service:
    def __init__(self,root=ROOT,run=RUN,client=Client,probe=None,ready=key_ready):
        self.root,self.run,self.client,self.ready=Path(root),Path(run),client,ready
        self.engine=Engine(root,client=client,**({'probe':probe} if probe else {}))
        self.cache=self.root/'models.json'
        self.selected='gpt-4.1-mini' if ready() else '';self.rows=[self.selected] if self.selected else [];self.pinned=False
        self.gate=threading.Lock()
        self.overlay=self.run/'overlay'
        self.overlay.unlink(missing_ok=True)
        self.turn_lock=threading.Lock()
        self.turn=None
        self.workers=0
        self.seen={}
        try:
            if self.cache.is_symlink() or self.cache.stat().st_size>65536:raise ValueError()
            c=json.loads(self.cache.read_text())
            self.rows=models(c['models'])
            self.selected=c['selected'] if c['selected'] in self.rows else ''
            self.pinned=c.get('offline') is True
            if self.pinned:self.selected=''
        except (OSError,ValueError,KeyError,TypeError,AttributeError):pass
        self.publish('idle','Sẵn sàng')
    def save(self):
        store(self.cache,dict(models=self.rows,selected=self.selected,offline=self.pinned))
    def publish(self,status,message,answers=()):
        lines=['provider\topenai','status\t'+status,'ready\topenai\t'+str(int(self.ready())),
               'message\t'+clean(message,75),'selected\topenai\t'+self.selected]
        lines+=['model\topenai\t'+v for v in self.rows]
        lines+=['answer\t'+clean(v,650) for v in answers[:8]]
        data=('\n'.join(lines)+'\n').encode()
        if len(data)>131072:raise ValueError('oversized')
        private(self.run/'state',data)
    def _cancel(self):
        if self.turn:
            self.turn.cancel.set()
            self.turn=None
        self.overlay.unlink(missing_ok=True)

    def _publish_turn(self, turn, kind, lines, choices=(), draft=None):
        data=overlay_bytes(turn.ident, kind, lines, choices)
        private(self.overlay, data)
        turn.sent=data
        turn.draft=draft
        turn.expires=time.monotonic()+300

    def _complete(self, turn):
        # Only a published RULE can be accepted. The datagram never carries code.
        if turn.draft is None:
            return
        info=self.overlay.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid()
                or info.st_mode&0o777!=0o600 or info.st_nlink!=1
                or info.st_size!=len(turn.sent) or self.overlay.read_bytes()!=turn.sent):
            raise ValueError('changed')
        draft,turn.draft=turn.draft,None
        self._publish_turn(turn, 'DONE', self.engine.accept(draft))

    def _work(self, turn):
        try:
            lines,draft,choices=self.engine.assist(*turn.args, model=turn.model, cancel=turn.cancel)
            if draft:
                lines=['Quy tắc · '+draft['title'], draft['code'], *lines]
            with self.turn_lock:
                if turn is not self.turn or turn.cancel.is_set():
                    return
                if time.monotonic()>=turn.expires:
                    self._publish_turn(turn,'ERROR',['Đã hết thời gian chờ.'])
                else:
                    self._publish_turn(turn,'RULE' if draft else 'READ',lines,choices,draft)
        except Exception:
            with self.turn_lock:
                if turn is self.turn and not turn.cancel.is_set():
                    self._publish_turn(turn,'ERROR',['Chưa đọc được thông tin. Hãy kiểm tra lại.'])

    def _worker(self, turn):
        try:
            self._work(turn)
        finally:
            with self.turn_lock:
                self.workers-=1
                self._start_pending()

    def _start_pending(self):
        # One replacement can begin while a canceled worker unwinds. Rapid taps
        # keep only the latest unstarted request, never a queue of billable work.
        turn=self.turn
        if turn is None or turn.started or self.workers>=2:
            return
        turn.started=True
        if time.monotonic()>=turn.expires:
            self._publish_turn(turn,'ERROR',['Đã hết thời gian chờ.'])
            return
        self.workers+=1
        try:
            threading.Thread(target=self._worker,args=(turn,),daemon=True).start()
        except RuntimeError:
            self.workers-=1
            self._publish_turn(turn,'ERROR',['Dịch vụ đang bận.'])

    def overlay_packet(self, data, threaded=False):
        if len(data)>399 or any(b<32 and b!=9 or b>126 for b in data):
            return
        fields=data.decode('ascii').split('\t')
        if len(fields)<2 or not re.fullmatch(r'[a-f0-9]{16}',fields[1]):
            return
        command,ident=fields[:2]
        with self.turn_lock:
            now=time.monotonic()
            if command in ('cancel','accept'):
                turn=self.turn
                if len(fields)!=2 or not turn or ident!=turn.ident:
                    return
                if command=='cancel':
                    self._cancel()
                elif turn.draft is not None:
                    try:
                        if now>=turn.expires:
                            raise ValueError('expired')
                        self._complete(turn)
                    except (OSError,ValueError,TypeError,SyntaxError):
                        self._publish_turn(turn,'ERROR',['Quy tắc hết hạn hoặc không còn hợp lệ. Hãy kiểm tra lại.'])
                return
            if command!='assist' or len(fields)!=6:
                return
            try:
                overlay_facts(*fields[2:])
            except ValueError:
                return
            self.seen={k:v for k,v in self.seen.items() if v>now}
            if ident in self.seen or len(self.seen)>=1024:
                return
            self.seen[ident]=now+600
            self._cancel()
            model=self.selected if not self.pinned and self.selected in self.rows and self.ready() else ''
            turn=Turn(ident,tuple(fields[2:]),model,now+115)
            self.turn=turn
            if threaded:
                self._start_pending()
                return
            turn.started=True
        self._work(turn)

    def dispatch(self,raw):
        if raw.startswith((b'assist\t',b'accept\t',b'cancel\t')):
            return self.overlay_packet(raw)
        if len(raw)>399 or not raw or any(ch<32 and ch!=9 for ch in raw):raise ValueError('packet')
        fields=raw.decode('ascii').split('\t')
        if len(fields)<2 or fields[1]!='openai':raise ValueError('provider')
        cmd=fields[0]
        if cmd=='refresh' and len(fields)==2:
            self.publish('loading','Đang tải danh sách GPT…')
            rows=models(self.client('openai').models())
            if not rows:raise ProviderError('model')
            self.rows=rows
            if self.selected not in rows:
                # Never switch a paid selection invisibly. Choose a known baseline only on first setup.
                first=not self.pinned and not self.selected
                self.selected=next((v for v in ('gpt-4.1-mini','gpt-5-mini','gpt-4o-mini') if v in rows),'') if first else ''
            self.save();self.publish('idle','Đã cập nhật danh sách GPT');return
        if cmd=='select' and len(fields)==3:
            value=fields[2]
            if value!='-' and (not allowed_model(value) or value not in self.rows):raise ValueError('model')
            self.pinned=value=='-';self.selected='' if self.pinned else value
            self.save();self.publish('idle','Đã lưu lựa chọn');return
        if cmd!='diagnose' or len(fields)!=6:raise ValueError('request')
        model,app,status,summary=fields[2:]
        if app not in APPS or status not in ('ok','warn','error','unknown'):raise ValueError('context')
        parse_facts(summary)
        if model!='-' and (model!=self.selected or model not in self.rows or not allowed_model(model)):raise ValueError('model')
        if not self.ready():model='-'
        self.publish('busy','Đang đọc chỉ số…')
        tag,answer=self.engine.diagnose(app,status,summary,'openai',model)
        self.publish('done',tag,answer)
    def handle(self,data):
        try:self.dispatch(data)
        except ProviderError as ex:self.publish('error',ERR.get(ex.code,'Không lấy được phản hồi GPT.'))
        except Exception:self.publish('error','Chưa xử lý được. Kiểm tra lựa chọn và thử lại.')
    def worker(self,data):
        try:self.handle(data)
        finally:self.gate.release()
    def receive(self,sock):
        buf,meta,flags,_=sock.recvmsg(400,socket.CMSG_SPACE(struct.calcsize('3i')))
        if not buf or len(buf)>399 or flags&(socket.MSG_TRUNC|socket.MSG_CTRUNC):return
        identities=[struct.unpack('3i',v)[1] for lev,t,v in meta if lev==socket.SOL_SOCKET and t==socket.SCM_CREDENTIALS and len(v)==struct.calcsize('3i')]
        if identities!=[0]:return
        if buf.startswith((b'assist\t',b'accept\t',b'cancel\t')):
            try:self.overlay_packet(buf,threaded=True)
            except (OSError,ValueError):pass
            return
        if not self.gate.acquire(False):return
        threading.Thread(target=self.worker,args=(buf,),daemon=True).start()
    def serve(self):
        target=self.run/'control.sock'
        if target.exists():
            if not stat.S_ISSOCK(target.lstat().st_mode):raise PermissionError()
            target.unlink()
        with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
            sock.bind(str(target));target.chmod(0o600)
            while True:self.receive(sock)
def review(root,op,prefix,approve=False):
    root=Path(root);engine=Engine(root)
    if not re.fullmatch(r'[a-f0-9]{8,32}',prefix):raise ValueError('code')
    hits=[x for x in root.glob(prefix+'*.json') if re.fullmatch(r'[a-f0-9]{32}',x.stem) and not x.is_symlink()]
    if len(hits)!=1 or hits[0].stat().st_size>8192:raise ValueError('case')
    ident=hits[0].stem
    data=json.loads(hits[0].read_text())
    lib=engine.lib
    if op=='review':return dict(lib.review(ident),facts=data['facts'])
    if not approve or prefix!=ident:raise PermissionError('approval')
    if op=='approve':return lib.approve(ident,data['facts'],authorized=True)
    if op=='rollback':return lib.rollback(ident,authorized=True)
    if op in ('pass','fail'):return lib.verify(ident,op=='pass',authorized=True)
    raise ValueError('action')
def main():
    os.umask(0o077)
    p=argparse.ArgumentParser()
    p.add_argument('op',choices=['serve','review','approve','pass','fail','rollback'])
    p.add_argument('id',nargs='?')
    p.add_argument('--confirm',action='store_true')
    a=p.parse_args()
    import pwd
    if os.getuid()!=pwd.getpwnam('pi3ai').pw_uid or os.geteuid()==0:raise PermissionError()
    if a.op=='serve':Service().serve()
    else:print(json.dumps(review(ROOT,a.op,a.id or '',a.confirm),ensure_ascii=False,indent=2))
if __name__=='__main__':
    try:main()
    except Exception:sys.exit('Không thể xử lý. Kiểm tra tài khoản dịch vụ, mã, quyền và trạng thái.')
