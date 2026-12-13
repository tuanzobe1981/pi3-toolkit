"""Local file operations for the Pi touchscreen. Linux, single private filesystem."""
import contextlib
import ctypes
import errno
import heapq
import os
from pathlib import Path
import re
import secrets
import stat
import threading
import time
import unicodedata

FOLDERS=('common','music','videos','pictures','documents')
CHUNK=256*1024
RESERVE=2*(1<<30)
DIRECTORY=os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY|os.O_CLOEXEC
STALE='Tệp đã thay đổi. Hãy chọn lại.'
BAD='Tên hoặc thao tác không hợp lệ'
LOW='Không đủ chỗ. Cần giữ 2 GiB trống.'
RENAME_NOREPLACE=1
_rename=ctypes.CDLL(None,use_errno=True).renameat2
_rename.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
_rename.restype=ctypes.c_int


class Refused(Exception):
    pass


def move(src,name,dst,target):
    if _rename(src,os.fsencode(name),dst,os.fsencode(target),RENAME_NOREPLACE):
        error=ctypes.get_errno()
        raise OSError(error,os.strerror(error))


def visible(name):
    return (bool(name) and not name.startswith('.') and name.isprintable() and
            name.strip()==name and not any(c in name for c in ('/',chr(92),':')) and
            len(name.encode('utf8'))<=240)


def ident(s):
    return s.st_dev,s.st_ino


def version(s):
    if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1:
        raise Refused(STALE)
    return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns


def available(fd):
    fs=os.statvfs(fd)
    return max(0,fs.f_bavail*fs.f_frsize-RESERVE-1024*1024)


@contextlib.contextmanager
def directory(path):
    # Open each component without following symlinks, including parents.
    path=Path(path)
    if not path.is_absolute() or '..' in path.parts:raise Refused(BAD)
    fd=os.open('/',DIRECTORY)
    try:
        for part in path.parts[1:]:
            child=os.open(part,DIRECTORY,dir_fd=fd)
            os.close(fd)
            fd=child
        s=os.fstat(fd)
        if s.st_uid!=os.geteuid() or s.st_mode&0o022:raise Refused(BAD)
        yield fd
    finally:
        os.close(fd)


class Files:
    def __init__(self,base,run,changed):
        self.base=Path(base).absolute()
        self.run=Path(run).absolute()
        self.changed=changed
        self.guard=threading.Lock()
        self.cancel=threading.Event()
        self.worker=None
        self.folder=self.page=self.total=0
        self.tokens={}
        self.rows=[]
        self.anchors={}
        with directory(self.run) as rd, directory(self.base) as root:
            self.runtime_id=ident(os.fstat(rd))
            self.base_id=ident(os.fstat(root))
            for name in FOLDERS:
                with contextlib.suppress(FileExistsError):
                    os.mkdir(name,0o700,dir_fd=root)
                with directory(self.base/name) as dst:
                    inode=ident(os.fstat(dst))
                    if inode[0]!=self.base_id[0] or inode in self.anchors.values() or inode==self.runtime_id:
                        raise Refused(BAD)
                    self.anchors[name]=inode
                    os.fchmod(dst,0o700)
        self._publish('',False,0)

    @property
    def busy(self):
        with self.guard:
            return self.worker is not None

    def command(self,cmd):
        with self.guard:
            if self.worker is not None or self.cancel.is_set():return False
            self.worker=threading.Thread(target=self._execute,args=(cmd,),daemon=True)
            try:self.worker.start()
            except RuntimeError:
                self.worker=None
                return False
            return True

    def close(self):
        with self.guard:
            self.cancel.set()
            worker=self.worker
        if worker is not None and worker is not threading.current_thread():
            worker.join(timeout=2)

    def _live(self):
        if self.cancel.is_set():raise Refused('Đã dừng thao tác')

    @contextlib.contextmanager
    def _dir(self,index):
        name=FOLDERS[index]
        with directory(self.base) as root, directory(self.base/name) as fd:
            if (ident(os.fstat(root))!=self.base_id or ident(os.fstat(fd))!=self.anchors[name]
                    or ident(os.stat(name,dir_fd=root,follow_symlinks=False))!=self.anchors[name]):
                raise Refused(STALE)
            yield fd

    def _publish(self,message,busy,percent):
        header=f'FM1 {self.folder} {self.page} {self.total} {int(busy)} {percent}'
        note=message.encode('utf8')[:90].decode('utf8','ignore')
        data=('\n'.join([header,note,*self.rows])+'\n').encode('utf8')
        with directory(self.run) as rd:
            if ident(os.fstat(rd))!=self.runtime_id:raise Refused(STALE)
            name='.fm-'+secrets.token_hex(16)
            fd=os.open(name,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600,dir_fd=rd)
            try:
                with os.fdopen(fd,'wb') as f:
                    os.fchmod(f.fileno(),0o600)
                    f.write(data)
                os.replace(name,'files',src_dir_fd=rd,dst_dir_fd=rd)
            finally:
                with contextlib.suppress(FileNotFoundError):os.unlink(name,dir_fd=rd)

    def _scan(self):
        self.rows=[]
        self.tokens={}
        self.total=0
        with self._dir(self.folder) as fd:
            def entries():
                with os.scandir(fd) as items:
                    for f in items:
                        self._live()
                        if not visible(f.name):continue
                        try:v=version(f.stat(follow_symlinks=False))
                        except (Refused,FileNotFoundError):continue
                        self.total+=1
                        yield f.name.casefold(),f.name,v
            page=heapq.nsmallest((self.page+1)*3,entries())
        self.page=min(self.page,max(0,(self.total-1)//3))
        for _,name,v in page[self.page*3:self.page*3+3]:
            token=secrets.token_hex(8)
            self.tokens[token]=(name,v)
            self.rows.append(f'{token} {v[2]} {name}')

    def _check(self,src,fd,name,v):
        self._live()
        if version(os.fstat(fd))!=v or version(os.stat(name,dir_fd=src,follow_symlinks=False))!=v:
            raise Refused(STALE)

    def _copy(self,src,fd,name,v,dest):
        with self._dir(dest) as dst:
            try:os.stat(name,dir_fd=dst,follow_symlinks=False)
            except FileNotFoundError:pass
            else:raise FileExistsError()
            if v[2]>available(dst):raise Refused(LOW)
            temp='.copy-'+secrets.token_hex(16)
            out=os.open(temp,os.O_WRONLY|os.O_NOFOLLOW|os.O_CREAT|os.O_EXCL,0o600,dir_fd=dst)
            published=False
            try:
                transferred=0
                last=time.monotonic()
                with os.fdopen(out,'wb') as stream:
                    os.fchmod(stream.fileno(),0o600)
                    while transferred<v[2]:
                        self._live()
                        chunk=os.read(fd,min(CHUNK,v[2]-transferred))
                        if not chunk:raise Refused(STALE)
                        if len(chunk)>available(dst):raise Refused(LOW)
                        stream.write(chunk)
                        transferred+=len(chunk)
                        now=time.monotonic()
                        if now-last>=.2:
                            self._publish('Đang sao chép…',True,min(99,transferred*100//v[2]))
                            last=now
                    stream.flush()
                    os.fsync(stream.fileno())
                    staged=version(os.fstat(stream.fileno()))
                with self._dir(self.folder),self._dir(dest):
                    self._check(src,fd,name,v)
                    if version(os.stat(temp,dir_fd=dst,follow_symlinks=False))!=staged:
                        raise Refused(STALE)
                    move(dst,temp,dst,name)
                    published=True
                    os.fsync(dst)
            finally:
                if not published:
                    with contextlib.suppress(FileNotFoundError):os.unlink(temp,dir_fd=dst)

    def _change(self,op,token,arg):
        if token not in self.tokens:raise Refused(STALE)
        name,v=self.tokens[token]
        dest=self.folder
        target=name
        if op in ('copy','move'):
            dest=int(arg)
            if dest==self.folder:raise Refused('Hãy chọn thư mục khác')
        elif op=='rename':
            stem=unicodedata.normalize('NFC',arg)
            target=stem+Path(name).suffix
            if not visible(stem) or not visible(target):raise Refused(BAD)
            if target==name:raise Refused('Tên mới trùng tên cũ')
        elif op=='delete':
            # UI sends this only after confirmation. Quarantine and recheck
            # the actual inode before removing a single entry.
            target='.remove-'+secrets.token_hex(16)
        with self._dir(self.folder) as src,self._dir(dest) as dst:
            if version(os.stat(name,dir_fd=src,follow_symlinks=False))!=v:raise Refused(STALE)
            fd=os.open(name,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW,dir_fd=src)
            try:
                self._check(src,fd,name,v)
                if op=='copy':
                    self._copy(src,fd,name,v,dest)
                    return
                move(src,name,dst,target)
                try:
                    # A rename changes ctime, but not the inode, size or mtime.
                    if (version(os.stat(target,dir_fd=dst,follow_symlinks=False))[:-1]!=v[:-1]
                            or version(os.fstat(fd))[:-1]!=v[:-1]):
                        raise Refused(STALE)
                    if op=='delete':
                        self._live()
                        os.unlink(target,dir_fd=dst)
                except Exception:
                    move(dst,target,src,name)
                    raise
                os.fsync(src)
                if dest!=self.folder:os.fsync(dst)
            finally:os.close(fd)

    def _request(self,cmd):
        match=re.fullmatch(r'fs list ([0-4]) ([0-9]{1,8})',cmd)
        if match:
            self.folder,self.page=map(int,match.groups())
            return ''
        match=re.fullmatch(r'fs (move|copy) ([0-9a-f]{16}) ([0-4])',cmd)
        if not match:match=re.fullmatch(r'fs (rename) ([0-9a-f]{16}) (.{1,240})',cmd)
        if match:op,token,arg=match.groups()
        else:
            match=re.fullmatch(r'fs delete ([0-9a-f]{16})',cmd)
            if not match:raise Refused(BAD)
            op,token,arg='delete',match.group(1),''
        self._change(op,token,arg)
        with contextlib.suppress(Exception):self.changed()
        return {'copy':'Đã sao chép','move':'Đã di chuyển','rename':'Đã đổi tên','delete':'Đã xóa'}[op]

    def _execute(self,cmd):
        message='';progress=0
        try:
            try:
                self._live()
                self._publish('Đang sao chép…' if cmd.startswith('fs copy ') else 'Đang xử lý…',True,0)
                message=self._request(cmd)
                if message:progress=100
            except Refused as err:message=str(err)
            except FileExistsError:message='Tên tệp đã tồn tại'
            except FileNotFoundError:message=STALE
            except OSError as err:message=LOW if err.errno==errno.ENOSPC else 'Không thể thao tác trên thẻ'
            except Exception:message='Không thể xử lý yêu cầu'
            try:self._scan()
            except Exception:
                self.tokens={};self.rows=[];self.total=self.page=0
                if not message:message='Không đọc được thư mục'
        finally:
            try:self._publish(message,False,progress)
            except (OSError,Refused):pass
            with self.guard:self.worker=None
