"""Private photo preview and a separate persistent, cropped wallpaper."""
from dataclasses import dataclass
import hashlib
import heapq
from io import BytesIO
import os
from pathlib import Path
import re
import secrets
import stat
import threading
import time

import numpy as np
from PIL import Image, ImageOps
from files import directory, ident, version, visible, Refused

W, H = 480, 320
BACKGROUND = (7, 16, 28)
MAX_COUNT = 100
MAX_FILE = 24 * 1024 * 1024
MAX_PIXELS = 24000000
FORMATS = {'.jpg':'JPEG','.jpeg':'JPEG','.png':'PNG','.webp':'WEBP'}
FOLDERS = {'common':'Chung','pictures':'Hình ảnh'}
WALL = 'wallpaper.rgb565'


class Changed(Exception):
    pass


class Invalid(Exception):
    pass


@dataclass(frozen=True)
class Photo:
    folder: str
    parent: tuple
    name: str
    signature: tuple


def _files(root,dev):
    for folder in FOLDERS:
        try:
            with directory(root/folder) as fd:
                parent = ident(os.fstat(fd))
                if parent[0] != dev:
                    continue
                with os.scandir(fd) as listing:
                    for item in listing:
                        if not visible(item.name) or Path(item.name).suffix.lower() not in FORMATS:
                            continue
                        try:
                            sig = version(item.stat(follow_symlinks=False))
                        except (OSError,Refused):
                            continue
                        if sig[0] == dev:
                            yield Photo(folder,parent,item.name,sig)
        except (OSError,Refused):
            continue


def _select(root,dev):
    return heapq.nsmallest(MAX_COUNT,_files(root,dev),
                           key=lambda item:(-item.signature[3],item.folder,item.name))


def _source(root,photo):
    size = photo.signature[2]
    if not 0 < size <= MAX_FILE:
        raise Invalid
    with directory(root/photo.folder) as folder:
        if ident(os.fstat(folder)) != photo.parent:
            raise Changed
        fd = os.open(photo.name,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=folder)
        with os.fdopen(fd,'rb') as f:
            if version(os.fstat(fd)) != photo.signature:
                raise Changed
            encoded = f.read(size+1)
            if len(encoded) != size or version(os.fstat(fd)) != photo.signature:
                raise Changed
    return encoded


def _current(root,photo):
    with directory(root/photo.folder) as fd:
        now = version(os.stat(photo.name,follow_symlinks=False,dir_fd=fd))
        if ident(os.fstat(fd)) != photo.parent or now != photo.signature:
            raise Changed


def _pack(frame):
    rgb = np.asarray(frame,dtype=np.uint16)
    packed = (rgb[:,:,0] >> 3 << 11) | (rgb[:,:,1] >> 2 << 5) | (rgb[:,:,2] >> 3)
    return packed.astype('<u2',copy=False).tobytes()


def _guard_webp(b):
    # libwebp can allocate the canvas when Pillow opens the first frame.
    if len(b)<25 or b[:4]!=b'RIFF' or b[8:12]!=b'WEBP' or int.from_bytes(b[4:8],'little')+8!=len(b):
        raise Invalid
    tag = b[12:16]
    if tag==b'VP8X' and len(b)>=30:
        if b[20] & 2:
            raise Invalid
        w,h = (int.from_bytes(b[i:i+3],'little')+1 for i in (24,27))
    elif tag==b'VP8 ' and len(b)>=30 and b[23:26]==b'\x9d\x01\x2a':
        w,h = (int.from_bytes(b[i:i+2],'little') & 0x3fff for i in (26,28))
    elif tag==b'VP8L' and b[20]==47:
        bits = int.from_bytes(b[21:25],'little')
        w,h = (bits & 0x3fff)+1,((bits >> 14)&0x3fff)+1
    else:
        raise Invalid
    if not 1 <= w*h <= MAX_PIXELS:
        raise Invalid


def _decode(encoded,kind,cover=False):
    if kind=='WEBP':
        _guard_webp(encoded)
    # Check exact type, size and structure before allocating an expanded image.
    with Image.open(BytesIO(encoded),formats=[kind]) as header:
        if (header.format != kind or header.width*header.height > MAX_PIXELS
                or min(header.size) < 1 or getattr(header,'is_animated',False)):
            raise Invalid
        header.verify()
    with Image.open(BytesIO(encoded),formats=[kind]) as source:
        orientation = source.getexif().get(274,1)
        swap = orientation in (5,6,7,8)
        dims = source.size[::-1] if swap else source.size
        target = (H,W) if swap else (W,H)
        if kind == 'JPEG':
            source.draft('RGB',target)
        # Downsample before orientation and conversion to limit peak RAM.
        if cover:
            tile = ImageOps.fit(source,target,method=Image.Resampling.BILINEAR)
        else:
            scale = min(target[0]/source.width,target[1]/source.height)
            fit = tuple(max(1,round(n*scale)) for n in source.size)
            tile = source.resize(fit,Image.Resampling.BILINEAR,reducing_gap=2.)
        op = {2:Image.Transpose.FLIP_LEFT_RIGHT, 3:Image.Transpose.ROTATE_180,
              4:Image.Transpose.FLIP_TOP_BOTTOM, 5:Image.Transpose.TRANSPOSE,
              6:Image.Transpose.ROTATE_270, 7:Image.Transpose.TRANSVERSE,
              8:Image.Transpose.ROTATE_90}.get(orientation)
        if op is not None:
            tile = tile.transpose(op)
        tile = tile.convert('RGBA')
    frame = Image.new('RGB',(W,H),BACKGROUND)
    frame.paste(tile,((W-tile.width)//2,(H-tile.height)//2),tile)
    return _pack(frame),dims


def _owned(fd,name):
    try:
        item = os.stat(name,dir_fd=fd,follow_symlinks=False)
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(item.st_mode) or item.st_uid != os.geteuid() or item.st_nlink != 1:
        raise Changed
    return True


def _remove(fd,name):
    if _owned(fd,name):
        os.unlink(name,dir_fd=fd)
        if name == WALL:
            os.fsync(fd)


def _write(fd,name,data,check=None):
    if name in (WALL,'image') and len(data)!=W*H*2:
        raise Invalid
    tmp = '.album-'+secrets.token_hex(12)
    out = os.open(tmp,os.O_WRONLY|os.O_CLOEXEC|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,
                  0o600,dir_fd=fd)
    try:
        with os.fdopen(out,'wb') as f:
            f.write(data)
            if name == WALL:
                f.flush()
                os.fsync(out)
        if check:
            check()
        _owned(fd,name)
        os.replace(tmp,name,src_dir_fd=fd,dst_dir_fd=fd)
        if name == WALL:
            os.fsync(fd)
    finally:
        try:
            os.unlink(tmp,dir_fd=fd)
        except FileNotFoundError:
            pass


def _clean(text):
    raw = ''.join(c for c in text if c.isprintable()).encode('utf8')
    return raw[:88].decode('utf8','ignore')


class Album:
    def __init__(self,base:Path,run:Path):
        self.base = Path(base).absolute()
        self.run = Path(run).absolute()
        with directory(self.base) as bd, directory(self.run) as rd:
            self.base_id,self.run_id = ident(os.fstat(bd)),ident(os.fstat(rd))
            if self.base_id==self.run_id:
                raise ValueError('Separate private runtime required')
        self.index = 0
        self.count = 0
        self.shown = None
        self.lock = threading.Lock()

    def _publish(self,rd,status,note,item=None,dims=None):
        if status!='ok':
            self.shown = None
            _remove(rd,'image')
        title = f'Ảnh {self.index+1} / {self.count}' if self.count else 'Hình ảnh'
        lines = [title,item.name if item else '',f'{dims[0]} × {dims[1]}' if dims else '',
                 FOLDERS[item.folder] if item else '',note,str(self.count)]
        header = f'F6 {time.monotonic_ns()//1000000} photo {status} {self.index}\n'
        _write(rd,'photo',(header+''.join(_clean(line)+'\n' for line in lines)).encode())

    def _show(self,rd,bd,line):
        save = line.startswith('wall ')
        reset = line=='wall-reset'
        n = self.index if reset else int(line.split()[1])
        if reset:
            _remove(bd,WALL)
        items = _select(self.base,self.base_id[0])
        self.count = len(items)
        self.index = min(n,max(self.count-1,0))
        if not items:
            self._publish(rd,'warn','Đã khôi phục hình nền' if reset else 'Chưa có ảnh')
            return
        item = items[self.index]
        if save and (n!=self.index or not self.shown or self.shown[:2]!=(n,item)):
            raise Changed
        try:
            data = _source(self.base,item)
            sha = hashlib.sha256(data).digest()
            if save and self.shown[2] != sha:
                raise Changed
            kind = FORMATS[Path(item.name).suffix.lower()]
            if save:
                image,dims = self.shown[3:]
                wallpaper,_ = _decode(data,kind,True)
            else:
                image,dims = _decode(data,kind)
        except (Changed,Refused):
            raise
        except Exception:
            self._publish(rd,'error','Ảnh lỗi, quá 24 MiB hoặc 24 MP',item)
            return

        def verify():
            _current(self.base,item)
            if ident(os.fstat(bd)) != self.base_id:
                raise Changed

        _write(rd,'image',image,verify)
        note = 'Đã khôi phục hình nền' if reset else 'Xem ảnh'
        if save:
            _write(bd,WALL,wallpaper,verify)
            note = 'Đã đặt hình nền'
        self.shown = (self.index,item,sha,image,dims)
        self._publish(rd,'ok',note,item,dims)

    def command(self,line:str):
        if not isinstance(line,str) or not re.fullmatch(
                r'(?:(?:photo|wall) (?:0|[1-9][0-9]{0,2})|wall-reset|photo-close)',line):
            return
        with self.lock:
            try:
                with directory(self.run) as rd:
                    if ident(os.fstat(rd)) != self.run_id:
                        return
                    if line=='photo-close':
                        self.shown = None
                        _remove(rd,'photo')
                        _remove(rd,'image')
                        return
                    try:
                        with directory(self.base) as bd:
                            if ident(os.fstat(bd)) != self.base_id:
                                raise Changed
                            self._show(rd,bd,line)
                    except (OSError,Refused,Changed,Invalid):
                        self._publish(rd,'error','Tệp đã đổi hoặc không ghi được')
            except (OSError,Refused,Changed,Invalid):
                self.shown = None
