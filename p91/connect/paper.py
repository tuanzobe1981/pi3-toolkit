"""Local CUPS and a single USB SANE device. Jobs run as the media account."""
import contextlib
import os
from pathlib import Path
import re
import secrets
import selectors
import stat
import subprocess
import tempfile
import threading
import time

from . import files as fs
from .state import Error,need

CUPS='/run/cups/cups.sock'
LP='/usr/bin/lp'
CANCEL='/usr/bin/cancel'
LIST='/usr/bin/lpstat'
SCAN='/usr/bin/scanimage'
CONFIG=Path('/etc/pi-connect/scanner')
ENV={'LC_ALL':'C','PATH':'/usr/bin:/bin','HOME':'/nonexistent','CUPS_SERVER':CUPS}
QUEUE=r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}'
JOB=QUEUE+r'-[1-9][0-9]{0,9}'
INPUT_LIMIT=128*1024*1024
SCAN_LIMIT=48*1024*1024
_owners={}
_lock=threading.RLock()

def _cups(argv,fd=None):
    need(Path(CUPS).is_socket(),'Chưa có máy chủ CUPS cục bộ.',503)
    try:
        p=subprocess.run(argv,stdin=fd if fd is not None else subprocess.DEVNULL,stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL,cwd='/',env=ENV,timeout=45 if fd is not None else 6,
                         check=True,encoding='ascii',errors='replace')
    except subprocess.TimeoutExpired:raise Error('CUPS chậm. Kiểm tra hàng đợi trước khi gửi lại.',503) from None
    except (OSError,subprocess.SubprocessError):raise Error('Lệnh CUPS chưa thành công. Kiểm tra máy in và quyền in.',503) from None
    need(len(p.stdout)<1024*1024,'Hàng đợi quá dài.')
    return p.stdout

def _printers():
    result={}
    for line in _cups([LIST,'-p']).splitlines():
        m=re.match('^printer ('+QUEUE+r') (.*)$',line)
        if not m:continue
        state=m[2]
        result[m[1]]=(
            'Đã dừng' if 'disabled' in state else 'Đang in' if 'printing' in state else
            'Hàng đợi rảnh' if 'idle' in state else 'Có hàng đợi CUPS')
    return result

def _jobs(uid):
    if not uid:return []
    running=set()
    for line in _cups([LIST,'-W','not-completed','-o']).splitlines():
        m=re.match('^('+JOB+r')\s+',line)
        if m:running.add(m[1])
    with _lock:
        for key,(owner,until) in list(_owners.items()):
            if time.monotonic()>until or key not in running:_owners.pop(key,None)
        return [{'id':k,'state':'Trong hàng đợi CUPS'} for k,(owner,_) in _owners.items() if owner==uid][:64]

def _scanner():
    # A root-configured device ID pins the SANE backend. Never run -L or
    # accept a network host or an arbitrary backend from a paired phone.
    if not os.access(SCAN,os.X_OK):return ''
    try:
        parent=CONFIG.parent.lstat()
        if not stat.S_ISDIR(parent.st_mode) or parent.st_uid!=0 or parent.st_mode&0o022:return ''
        with os.fdopen(os.open(CONFIG,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
            s=os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_uid or s.st_mode&0o022 or s.st_size>160:return ''
            value=f.read(161).decode('ascii').strip()
        return value if _usb_name(value) else ''
    except (OSError,UnicodeError):return ''

def _usb_name(v):
    return bool(re.fullmatch(r'(?:genesys|epson2?|epkowa|canon_dr|canon_lide70|gt68xx|plustek|hp|hp3900|hp5590|snapscan|xerox_mfp|mustek_usb):libusb:[0-9]{3}:[0-9]{3}|pixma:[A-Za-z0-9_-]{5,82}',v))

def status(uid=None):
    ready=bool(_scanner());cups=False;printers=[];jobs=[]
    try:
        printers=[dict(name=k,status=v) for k,v in _printers().items()][:64]
        cups=True
        jobs=_jobs(uid)
    except Error:pass
    return dict(printers=printers,jobs=jobs,scanner=ready,cups=cups,
                scan_message='Đã có cấu hình SANE USB. Cần quét thử.' if ready else 'Chưa cấu hình SANE USB hoặc thiếu scanimage.')

def _queue(args,fd,uid,h,verify):
    h.check()
    reply=_cups([LP,*args,'-t','Pi Connect','-H','hold'],fd)
    match=re.search(r'^request id is ('+JOB+r')\s',reply)
    need(match and match[1].rsplit('-',1)[0]==args[1],
         'Không xác nhận được mã lệnh giữ tại CUPS. Kiểm tra hàng đợi trước khi thử lại.')
    code=match[1]
    try:
        verify()
        h.check()
        with _lock:
            need(len(_owners)<256,'Quá nhiều tài liệu đang chờ.')
            _owners[code]=(uid,time.monotonic()+86400)
        _cups([LP,'-i',code,'-H','resume'])
    except Exception:
        try:_cups([CANCEL,code])
        except Error:raise Error('Cần kiểm tra lệnh '+code+' trong CUPS. Không gửi lại.') from None
        with _lock:_owners.pop(code,None)
        raise
    return 'CUPS đã nhận '+code+'. Chưa xác nhận giấy ra.'

def _printer_job(uid,d,files,h):
    name=d['printer']
    state=_printers().get(name)
    need(state and state!='Đã dừng','Chưa có hàng đợi đang bật cho máy in này.')
    opts=['-d',name,'-n',str(d.get('copies',1)),'-o','media='+d.get('paper','A4'),'-o',
          'print-color-mode='+('color' if d.get('color') else 'monochrome'),
          '-o','sides='+('two-sided-long-edge' if d.get('duplex') else 'one-sided')]
    if d['op']=='test':
        # Generated locally without accessing user documents or a remote URL.
        from PIL import Image, ImageDraw
        with tempfile.TemporaryFile() as f,Image.new('RGB',(600,840),'white') as im:
            draw=ImageDraw.Draw(im)
            draw.rectangle((15,15,585,825),outline='black',width=2)
            draw.text((55,60),'PI CONNECT   /   09.0        PRINT TEST',fill='black')
            draw.text((55,110),'Check margins, color bars and line spacing.',fill='black')
            for i,col in enumerate(('#00ffff','#ff00ff','#ffff00','#000000','#777777','#bbbbbb')):
                draw.rectangle((55+i*80,155,127+i*80,223),fill=col)
            for i in range(12):
                draw.line((55,280+i*24,539,280+i*24),fill='black',width=1+i//2)
            im.save(f,'PDF',resolution=72);f.flush();f.seek(0)
            return _queue(opts,f.fileno(),uid,h,lambda:None)
    db=files.open(uid);db.task=h
    side=d['root'];path=fs.parts(d['path'],True)
    version=files.verify(db,side,path,d['version'])
    need(0<version[0]<=INPUT_LIMIT,'Chỉ nhận PDF, JPEG hoặc PNG tối đa 128 MiB.')
    with db._file(side,path,version) as fd:
        header=os.pread(fd,12,0)
        need(header.startswith((b'%PDF-',b'\xff\xd8\xff',b'\x89PNG\r\n\x1a\n')),'Chỉ nhận PDF, JPEG hoặc PNG.')
        return _queue(opts,fd,uid,h,lambda:db._confirm(side,path,version))

def _read_scan(device,dpi,color,tmp,h):
    args=[SCAN,'--device-name',device,'--format=png','--resolution',str(dpi),'--mode','Color' if color else 'Gray']
    try:
        p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,cwd='/',
                          env={'LC_ALL':'C','PATH':'/usr/bin:/bin','HOME':'/nonexistent'})
    except OSError:raise Error('Không thể khởi động SANE.') from None
    deadline=time.monotonic()+135
    try:
        with p.stdout,selectors.DefaultSelector() as sel:
            sel.register(p.stdout,selectors.EVENT_READ)
            while True:
                h.check()
                need(time.monotonic()<deadline,'Máy quét chưa hoàn tất sau 135 giây.')
                if not sel.select(.3):continue
                data=os.read(p.stdout.fileno(),65536)
                if not data:break
                need(tmp.tell()+len(data)<=SCAN_LIMIT,'Ảnh quét vượt giới hạn 48 MiB.')
                tmp.write(data)
        need(p.wait(timeout=5)==0 and tmp.tell()>0,'Chưa nhận được ảnh. Kiểm tra kết nối, màu hoặc độ phân giải.')
    except subprocess.TimeoutExpired:raise Error('Máy quét chưa phản hồi.') from None
    finally:
        if p.poll() is None:p.kill()
        p.wait()

def _scan(uid,data,files,h):
    from PIL import Image
    device=_scanner()
    need(device,'Chưa có cấu hình máy quét USB SANE.',503)
    side=data.get('root','pi');folder=fs.parts(data.get('path',''));db=files.open(uid);db.task=h
    fmt=data.get('format','png');dpi=data.get('dpi',150)
    name='Scan-'+time.strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)+'.'+('jpg' if fmt=='jpeg' else fmt)
    # The service's private state directory lives on storage, not on /tmp's
    # small RAM disk. Budget both the input and converted file concurrently.
    with fs.atomic(db,side,folder+(name,),SCAN_LIMIT) as out, \
            tempfile.TemporaryFile(dir=files.scratch) as tmp, \
            fs.reserve(db,'pi',tmp.fileno(),SCAN_LIMIT):
        h.check()
        _read_scan(device,dpi,data.get('color',True),tmp,h)
        h.check();tmp.seek(0)
        try:
            with Image.open(tmp,formats=['PNG']) as im:
                need(im.width*im.height<=12_000_000 and im.mode in ('1','L','RGB'),'Chỉ quét tối đa 12 megapixel, 8 bit mỗi kênh.')
                im.load()
                if fmt=='png':im.save(out,'PNG',dpi=(dpi,dpi),compress_level=1)
                else:
                    with im.convert('RGB') as rgb:rgb.save(out,fmt.upper(),quality=90,dpi=(dpi,dpi),resolution=dpi)
                need(0<out.tell()<=SCAN_LIMIT,'Kích thước tệp quét không hợp lệ.')
        except (ValueError,OSError,Image.DecompressionBombError) as exc:
            if fs.is_full(exc):raise
            raise Error('Ảnh chưa hoàn chỉnh hoặc sai định dạng.') from None
        h.check()
    return 'Đã lưu '+name

def run(uid,data,files,jobs):
    need(uid and isinstance(data,dict) and data.get('confirm') is True,'Cần xác nhận trước khi thao tác.')
    op=data.get('op')
    need(op in ('print','test','cancel','scan'))
    d=dict(data);name=d.get('printer','')
    if op=='cancel':
        code=d.get('job')
        need(isinstance(code,str) and re.fullmatch(JOB,code))
        need(any(row['id']==code for row in _jobs(uid)),'Tác vụ không thuộc điện thoại này hoặc đã kết thúc.',409)
        with _lock:
            need(code in _owners and _owners[code][0]==uid,'Mã lệnh không hợp lệ.')
            _cups([CANCEL,code]);_owners.pop(code,None)
        return dict(status='cancel_requested')
    need(type(d.get('color',False)) is bool)
    side=d.get('root','pi')
    need(isinstance(side,str) and re.fullmatch(r'pi|usb[0-9]+',side),'Hãy chọn Pi hoặc USB. Dùng mục Tệp để chuyển tiếp sang NAS.')
    if op=='scan':
        need(type(d.get('dpi',150)) is int and d.get('dpi',150) in (75,150,300) and d.get('format','png') in ('jpeg','png','pdf'))
        fs.parts(d.get('path',''))
    else:
        need(isinstance(name,str) and re.fullmatch(QUEUE,name) and type(d.get('copies',1)) is int and
             1<=d.get('copies',1)<=10 and d.get('paper','A4') in ('A4','A5','Letter') and type(d.get('duplex',False)) is bool)
        if op=='print':
            need('root' in d and isinstance(d.get('version'),str) and re.fullmatch('[0-9a-f]{20}',d['version']))
            fs.parts(d.get('path'),True)
    def worker(h):
        try:
            return (_scan if op=='scan' else _printer_job)(uid,d,files,h)
        except fs.CapacityError as e:raise Error(str(e),507) from None
        except fs.s.StoreError as e:raise Error(str(e)) from None
        except OSError as e:
            if fs.is_full(e):raise Error('Hết chỗ hoặc vượt hạn mức khi xử lý tài liệu.',507) from None
            raise
    return jobs.submit(uid,{'test':'In thử','print':'In tài liệu','scan':'Quét tài liệu'}[op],
                       'SANE USB' if op=='scan' else name,worker)
