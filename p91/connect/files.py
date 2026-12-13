"""Data-plane reusing the TFT Store. Paths are relative to approved mounts only."""
import contextlib, errno, hashlib, os, secrets, shutil, stat, struct, threading, unicodedata, zipfile
from pathlib import Path
from pi3ui.apps import storage as s
from .state import Error,need

COMMON=Path('/var/lib/pi3media/common')
PRIVATE_RCLONE='/opt/pi3ui/share-v084/usr/bin/rclone'

class CapacityError(s.StoreError):
    """Destination/work space unavailable. Preserve the UI's storage exception contract."""

def is_full(exc):
    return isinstance(exc,OSError) and exc.errno in (errno.ENOSPC,errno.EDQUOT,errno.EFBIG)

# Count simultaneous in-flight reservations on the same volume. Keep the
# check conservative until publication/cleanup, but never serialize I/O.
_space_lock=threading.Lock()
_reserved={}

@contextlib.contextmanager
def reserve(disk,side,fd,total):
    dev=os.fstat(fd).st_dev
    with _space_lock:
        booked=_reserved.get(dev,0)
        disk._space(fd,side,booked+total)
        _reserved[dev]=booked+total
    try:
        yield
    finally:
        with _space_lock:
            remaining=_reserved.get(dev,0)-total
            if remaining:_reserved[dev]=remaining
            else:_reserved.pop(dev,None)

def parts(path,required=False):
    need(isinstance(path,str))
    return s._st_parts(tuple(path.split('/')) if path else (),required)

def roots():
    values={'pi':(str(COMMON),None)}
    for mid,path,fs,src,sub in s._st_mounts():
        if not (path.startswith(('/media/', '/mnt/')) or path in ('/srv/pi3-drive','/srv/pi3-nfs')):continue
        if not os.access(path,os.R_OK|os.X_OK):continue
        if sub=='/' and path.startswith(('/media/','/mnt/')) and s._st_usb(src) and fs in ('vfat','exfat','ntfs','ntfs3','fuseblk','ext2','ext3','ext4','xfs','btrfs','udf'):
            values['usb'+str(mid)]=(path,mid)
        if path=='/srv/pi3-drive' and fs=='fuse.rclone':values['drive']=(path,mid)
        if path=='/srv/pi3-nfs' and fs in ('nfs','nfs4'):values['nfs']=(path,mid)
    return values

class Disk(s.Store):
    def __init__(self,remote=None):
        super().__init__()
        # The installer can add the private SMB client after service startup.
        if self.RCLONE=='/usr/bin/rclone' and os.path.isfile(PRIVATE_RCLONE) and os.access(PRIVATE_RCLONE,os.X_OK):
            self.RCLONE=PRIVATE_RCLONE
        self.pinned=roots();self.task=None;self.offset=0;self.tracking=False
        if remote:
            self.protocol,self._prefix,self._env=remote
    def _mount(self,side):
        # The TFT Store's server-to-server staging file uses its own Pi alias.
        if side=='Pi' and getattr(self,'_stage',False):side='pi'
        r=self.pinned.get(side)
        need(r and r==roots().get(side),'Ổ đĩa đã thay đổi. Hãy chọn lại.',409)
        return r
    def _remote(self,side):
        if side=='Net':need(self.protocol=='SMB' and self._prefix.startswith('pistore:'),'Hãy kết nối máy chủ trước.')
        return side=='Net'
    def _to_remote(self,side,parts,version,srcfd,target):
        self._stage=True
        try:return super()._to_remote(side,parts,version,srcfd,target)
        finally:self._stage=False
    def _run(self,args,**kwargs):
        # Re-check the directly attached route before each process receives
        # SMB credentials, including after the phone or the uplink changed.
        if self.protocol=='SMB' and self._env.get('RCLONE_CONFIG_PISTORE_TYPE')=='smb' and kwargs.get('secret') is None:
            from pi3ui.field.camera import _direct
            need(_direct(self._env['RCLONE_CONFIG_PISTORE_HOST']),'Đường kết nối tới NAS đã thay đổi.')
        return super()._run(args,**kwargs)
    def _live(self):
        super()._live()
        if self.task:self.task.check()
    def _space(self,fd,side,size):
        try:
            return super()._space(fd,'Pi' if side=='pi' else side,size)
        except s.StoreError as exc:
            # Storage._space checks f_bavail against the full transfer plus
            # the existing 2 GiB reserve on Pi. No exceptions for test paths.
            raise CapacityError(str(exc)) from None
    def _digest(self,side,parts,version,source_fd,destination_fd=None):
        if not self.task or not self.tracking:
            return super()._digest(side,parts,version,source_fd,destination_fd)
        self.tracking=False
        self._live();sha=hashlib.sha256();n=0
        def block(data):
            nonlocal n
            self._live()
            n+=len(data);need(n<=version[0],'Tệp nguồn vừa đổi.');sha.update(data)
            if destination_fd is not None:
                v=memoryview(data)
                while v:
                    self._live();num=os.write(destination_fd,v);need(num>0,'Ghi bị gián đoạn.');v=v[num:]
            self.task.progress(self.offset+n,self.task.total)
        if source_fd is None:
            self._run(['cat','--count',str(version[0]+1),'--max-depth','1','--',self._path(parts)],
                      timeout=3600,limit=version[0],output=block)
        else:
            os.lseek(source_fd,0,0)
            while data:=os.read(source_fd,128*1024):block(data)
            need(s._st_version(os.fstat(source_fd))==version,'Tệp nguồn thay đổi.')
        need(n==version[0],'Tệp nguồn thay đổi.')
        self._confirm(side,parts,version)
        return sha.digest()

def _fold(name):
    return unicodedata.normalize('NFC',name).casefold()

def _bounded_zip(raw,size):
    # Refuse multi-disk and ZIP64 directories before zipfile allocates memory.
    raw.seek(max(0,size-65558));tail=raw.read(65558)
    i=tail.rfind(b'PK\x05\x06')
    need(i>=0 and i+22<=len(tail),'Thiếu danh mục ZIP.')
    disk,base,local,number,nbytes,offset,comment=struct.unpack_from('<HHHHIIH',tail,i+4)
    need(disk==base==0 and local==number and 0<number<=256 and 46<=nbytes<=2**20 and
         i+22+comment==len(tail) and offset+nbytes==size-22-comment and
         i>=20 and tail[i-20:i-16]!=b'PK\x06\x07','Danh mục ZIP không được hỗ trợ.')
    return number

def _zip_members(z,count):
    members=z.infolist()
    need(len(members)==count and all(not x.is_dir() and x.orig_filename==x.filename and
         not x.flag_bits&1 and stat.S_IFMT(x.external_attr>>16) in (0,stat.S_IFREG) and
         x.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) for x in members),
         'Chỉ hỗ trợ ZIP thường, tối đa 256 tệp ở cấp gốc.')
    names={_fold(s._st_name(x.filename)) for x in members}
    need(len(names)==count,'Trùng tên tệp trong ZIP.')
    total=sum(x.file_size for x in members)
    need(total<2**31,'Dữ liệu giải nén vượt giới hạn.')
    return members,total


@contextlib.contextmanager
def atomic(disk,side,names,total=0):
    need(side!='Net','Hãy chọn Pi hoặc USB để nhận tệp trước, rồi sao chép sang NAS.')
    names=s._st_parts(names,True)
    with disk._directory(side,names[:-1]) as (fd,_), reserve(disk,side,fd,total):
        disk._unused(side,names)
        temp='.pi91-'+secrets.token_hex(12)
        f=os.open(temp,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        try:
            with os.fdopen(f,'w+b') as out:
                yield out
                out.flush();os.fsync(f)
                # External writers may have consumed free space since preflight.
                if side=='pi':disk._space(fd,side,0)
                need(s._st_version(os.fstat(f))==s._st_version(os.stat(temp,dir_fd=fd,follow_symlinks=False)),'Tệp tạm đã đổi.')
                disk._live()
                with disk._directory(side,names[:-1]) as (latest,_):
                    need(os.path.samestat(os.fstat(latest),os.fstat(fd)),'Thư mục đích đã thay đổi.')
                disk._live();s._st_publish(fd,temp,fd,names[-1]);os.fsync(fd)
        finally:
            with contextlib.suppress(FileNotFoundError):os.unlink(temp,dir_fd=fd)

class Files:
    def __init__(self,jobs,scratch=None):
        self.jobs=jobs;self.remote={};self.lock=threading.Lock()
        self.scratch=scratch
    def open(self,uid):
        return Disk(self.remote.get(uid))
    def connect(self,uid,d):
        if d.get('disconnect'):
            self.remote.pop(uid,None);return {'ok':True}
        import ipaddress
        ip=ipaddress.IPv4Address(d['host'])
        need(any(ip in ipaddress.ip_network(n) for n in ('192.168.0.0/16','172.16.0.0/12','10.0.0.0/8')),'Cần IPv4 LAN của máy chủ.')
        from pi3ui.field.camera import _direct
        need(_direct(str(ip)),'Máy chủ cần ở cùng mạng với Pi.')
        db=self.open(uid)
        db.connect('SMB',str(ip),d.get('user',''),d.get('password',''),445,d.get('folder',''))
        db.listing('Net')
        self.remote[uid]=(db.protocol,db._prefix,dict(db._env))
        return {'ok':True}
    def listing(self,uid,params):
        d=self.open(uid);side=params.get('root','pi');path=parts(params.get('path',''))
        options=[]
        for key,(p,mid) in d.pinned.items():
            try:
                space=shutil.disk_usage(p)
                options.append(dict(id=key,name={'pi':'Pi · Chung','drive':'Google Drive','nfs':'NFS'}.get(key,'USB · '+Path(p).name),free=space.free,total=space.total))
            except OSError:continue
        if uid in self.remote:options.append(dict(id='Net',name='SMB · NAS'))
        need(any(x['id']==side for x in options),'Không có ổ đĩa này.',404)
        rows=d.listing(side,path);q=params.get('q','').casefold()
        rows=[dict(name=n,dir=folder,size=size,version=hashlib.sha256(repr(d._seen[side][path][n]).encode()).hexdigest()[:20]) for n,folder,size in rows if q in n.casefold()]
        i=max(0,int(params.get('offset',0)))
        return dict(roots=options,files=rows[i:i+120],count=len(rows))
    def change(self,uid,data):
        d=self.open(uid);side=data['root'];op=data['op'];path=parts(data.get('path',''),op!='mkdir')
        need(side!='Net' or uid in self.remote,'Kết nối SMB trước.')
        if op=='mkdir':
            need(side!='Net','Tạo thư mục trên ổ cục bộ.')
            name=s._st_name(data['name'])
            with d._directory(side,path) as (fd,_):
                os.mkdir(name,0o700,dir_fd=fd)
            return {'ok':True}
        self.verify(d,side,path,data['version'])
        if op=='rename':d.rename(side,path,data['name'])
        elif op=='delete':
            need(data.get('confirm') is True,'Cần xác nhận xóa.')
            d.delete(side,path)
        else:raise Error('Không hỗ trợ thao tác này.')
        return {'ok':True}
    def verify(self,d,side,path,version):
        current=d._info(side,path)
        need(hashlib.sha256(repr((False,current)).encode()).hexdigest()[:20]==version,'Tệp đã đổi. Chọn lại.',409)
        d._seen.setdefault(side,{}).setdefault(path[:-1],{})[path[-1]]=(False,current)
        return current
    def transfer(self,uid,data):
        op=data['op'];side=data['root'];dest=data['dest'];folder=parts(data.get('folder',''))
        need(op in ('copy','move','zip','unzip') and (op!='move' or data.get('confirm') is True))
        d=self.open(uid)
        for k in (side,dest):
            need(k in d.pinned or k=='Net' and uid in self.remote,'Nguồn hoặc đích chưa sẵn sàng.')
        need(isinstance(data['items'],list) and 1<=len(data['items'])<=128,'Chọn từ 1 đến 128 tệp.')
        paths=[(parts(i['path'],True),i['version']) for i in data['items']]
        need(len(set(_fold(p[-1]) for p,v in paths))==len(paths),'Tên tệp trùng nhau.')
        def worker(h):
            d.task=h;h.cancel_fn=d.cancel
            try:
                rows=[(p,self.verify(d,side,p,v)) for p,v in paths]
                total=sum(v[0] for p,v in rows);h.progress(0,total)
                if op in ('zip','unzip'):
                    need(side!='Net' and dest!='Net','Nén và giải nén trên Pi hoặc ổ đã gắn.')
                    if op=='zip':
                        name=s._st_name(data['name'])
                        need(name.lower().endswith('.zip'))
                        with atomic(d,dest,folder+(name,),total) as out,zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=2) as z:
                            for p,v in rows:
                                count=0
                                with d._file(side,p,v) as fd, z.open(p[-1],'w',force_zip64=True) as stream:
                                    while buf:=os.read(fd,131072):
                                        count+=len(buf);need(count<=v[0],'Tệp nguồn vừa đổi.')
                                        stream.write(buf);h.progress(h.done+len(buf),total)
                                    need(count==v[0],'Tệp nguồn vừa đổi.')
                                    d._confirm(side,p,v)
                    else:
                        need(len(rows)==1,'Chọn một tệp ZIP.')
                        p,v=rows[0]
                        need(v[0]<512*1024**2,'ZIP quá lớn cho bộ giải nén trên Pi.')
                        with d._file(side,p,v) as fd,os.fdopen(os.dup(fd),'rb') as raw:
                            number=_bounded_zip(raw,v[0])
                            with zipfile.ZipFile(raw) as z:
                                members,total=_zip_members(z,number)
                                h.progress(0,total)
                                # Validate every name and free space before publishing the first member.
                                existing={_fold(n) for n in d._records(dest,folder)}
                                need(not any(_fold(x.filename) in existing for x in members),'Tệp đích đã tồn tại.')
                                with d._directory(dest,folder) as (target_fd,_):d._space(target_fd,dest,total)
                                for x in members:
                                    count=0
                                    with z.open(x) as stream,atomic(d,dest,folder+(x.filename,),x.file_size) as out:
                                        while buf:=stream.read(131072):
                                            count+=len(buf);need(count<=x.file_size,'Sai dung lượng giải nén.')
                                            out.write(buf);h.progress(h.done+len(buf),total)
                                        need(count==x.file_size,'Tệp nén thiếu dữ liệu.')
                                        d._confirm(side,p,v)
                    return 'Hoàn tất xử lý ZIP.'
                # Prevent one known collision from causing a partial multi-file move.
                existing={_fold(n) for n in d._records(dest,folder)}
                need(not any(_fold(p[-1]) in existing for p,v in rows),'Tệp đích đã tồn tại.')
                if dest!='Net':
                    with d._directory(dest,folder) as (target_fd,_):d._space(target_fd,dest,total)
                for p,v in rows:
                    d.tracking=True
                    d.copy(side,p,dest,folder,move=op=='move')
                    d.offset+=v[0];h.progress(d.offset,total)
                return 'Đã kiểm tra SHA-256 của %s tệp.'%len(rows)
            except s.StoreError as e:raise Error(str(e)) from None
            except (zipfile.BadZipFile,zipfile.LargeZipFile,NotImplementedError,UnicodeError,EOFError):
                raise Error('ZIP hỏng hoặc không được hỗ trợ. Kiểm tra các tệp đã giải nén.') from None
        return self.jobs.submit(uid,{'copy':'Sao chép','move':'Di chuyển','zip':'Nén ZIP','unzip':'Giải nén'}[op],side+' → '+dest,worker)
    def upload(self,uid,params,stream,length,live,ready=None):
        d=self.open(uid);side=params['root'];path=parts(params.get('path',''))+(s._st_name(params['name']),)
        need(type(length) is int and 0<=length<=8*1024**3,'Sai dung lượng tệp tải lên.')
        sha=hashlib.sha256();left=length
        with atomic(d,side,path,length) as out:
            # The same directory fd, reservation and staging file stay live
            # while the client transmits. Do not tell it to send any earlier.
            live()
            if ready is not None:ready()
            while left:
                live();buf=stream.read(min(left,131072));need(buf and len(buf)<=left,'Gián đoạn tải lên. Tệp chưa lưu.',409)
                out.write(buf);sha.update(buf);left-=len(buf)
            live();out.flush();out.seek(0)
            check=hashlib.sha256()
            while block:=out.read(131072):live();check.update(block)
            need(sha.digest()==check.digest(),'Kiểm tra tệp không đạt.');live()
        return dict(bytes=length,sha256=sha.hexdigest())
    @contextlib.contextmanager
    def download(self,uid,params):
        d=self.open(uid);side=params['root'];p=parts(params['path'],True)
        need(side!='Net','Hãy sao chép từ NAS về Pi hoặc USB trước.')
        version=self.verify(d,side,p,params['version']) if 'version' in params else d._info(side,p)
        with d._file(side,p,version) as fd:
            yield fd,version[0]
            d._confirm(side,p,version)

