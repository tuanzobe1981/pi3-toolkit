"""Opt-in snapshot viewer for a single preconfigured, on-link IPv4 camera."""
import asyncio
import base64
from dataclasses import dataclass, field
import grp
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import ssl
import stat
import time
from urllib.parse import urlsplit
from urllib.request import (HTTPDigestAuthHandler, HTTPPasswordMgrWithDefaultRealm,
                            Request, parse_http_list, parse_keqv_list)

CONFIG = Path('/etc/pi3field/cameras.json')
ROUTES = Path('/proc/net/route')
LOCAL = Path('/proc/net/fib_trie')
FFMPEG = '/usr/bin/ffmpeg'
LIMIT = 4 * 1024 * 1024
PIXELS = 4096 * 3072
SIZE = 320 * 180 * 2
PRIVATE = tuple(ipaddress.IPv4Network(s) for s in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))
NO_CONFIG = ['Camera IP', 'Chưa cấu hình camera', '/etc/pi3field/cameras.json',
             'Thêm địa chỉ ảnh JPEG của camera', 'trong mạng nội bộ rồi mở lại.']


class CameraError(Exception):
    """Only fixed, local messages may be sent to the screen."""


@dataclass(frozen=True, repr=False)
class Profile:
    name: str
    host: str
    port: int
    tls: bool
    target: str
    auth: str
    username: str = field(repr=False)
    password: str = field(repr=False)

    @property
    def authority(self):
        return self.host if self.port == (443 if self.tls else 80) else f'{self.host}:{self.port}'

    @property
    def url(self):
        return ('https://' if self.tls else 'http://') + self.authority + self.target


def _profile(row):
    if (not isinstance(row,dict) or set(row) - {'name','url','auth','username','password'}
            or not all(isinstance(v,str) for v in row.values())):
        raise ValueError
    name = row.get('name','').strip()
    url = row.get('url','')
    if (not re.fullmatch(r'[\w .()-]{1,16}', name) or not url.isascii()
            or not re.fullmatch(r'https?://[0-9.]+(?::[1-9][0-9]{0,4})?/[a-zA-Z0-9._/~+-]{1,384}'
                                r'(?:\?(?:channel|subtype|stream|id|resolution)=[0-9xX]{1,12}'
                                r'(?:&(?:channel|subtype|stream|id|resolution)=[0-9xX]{1,12})*)?', url)
            or len(url) > 512):
        raise ValueError
    parts = urlsplit(url)
    if any(x in ('..','.') for x in parts.path.split('/')) or parts.path.startswith('//'):
        raise ValueError
    addr = ipaddress.IPv4Address(parts.hostname)
    if not any(addr in n for n in PRIVATE):
        raise ValueError
    tls = parts.scheme == 'https'
    mode = row.get('auth','none')
    user, pwd = row.get('username',''), row.get('password','')
    if mode == 'none':
        if user or pwd:
            raise ValueError
    elif mode in ('digest','basic'):
        if (mode == 'basic' and not tls) or not re.fullmatch(r'[a-zA-Z0-9_.@-]{1,64}', user):
            raise ValueError
        if not re.fullmatch(r'[ -~]{1,256}', pwd):
            raise ValueError
    else:
        raise ValueError
    return Profile(name,str(addr),parts.port or (443 if tls else 80),tls,
                   parts.path + ('?' + parts.query if parts.query else ''),mode,user,pwd)


def _load():
    try:
        fd = os.open(CONFIG,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return []
    with os.fdopen(fd,'rb') as f:
        s = os.fstat(fd)
        if (not stat.S_ISREG(s.st_mode) or stat.S_IMODE(s.st_mode) != 0o640 or s.st_nlink != 1 or
                s.st_uid != 0 or s.st_gid != grp.getgrnam('pi3field').gr_gid or s.st_size > 32768):
            raise ValueError
        data = f.read(32769)
        if len(data) != s.st_size:
            raise ValueError
    obj = json.loads(data.decode('utf-8'))
    if (not isinstance(obj,dict) or set(obj) != {'cameras'} or
            not isinstance(obj['cameras'],list) or len(obj['cameras']) > 24):
        raise ValueError
    return [_profile(row) for row in obj['cameras']]


def _select(index):
    try:
        cameras = _load()
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        raise CameraError('Kiểm tra cấu hình và quyền đọc') from None
    if not cameras:
        return 0,None,'Camera IP'
    index = min(max(0,index),len(cameras)-1)
    c = cameras[index]
    return index,c,f'Camera {index+1}/{len(cameras)} · {c.name}'


def describe(index: int):
    """Zero-based, clamped selection. Never open a socket while browsing."""
    try:
        index, c, title = _select(index)
    except CameraError as ex:
        return 0,'error',['Camera IP',str(ex),'/etc/pi3field/cameras.json','root:pi3field · 0640']
    if c is None:
        return 0,'warn',NO_CONFIG[:]
    return index,'ok',[title,c.authority + (' · HTTPS' if c.tls else ' · HTTP'),
                       'Ảnh JPEG · Tối đa 4 ảnh/giây','Chỉ xem trong mạng nội bộ',
                       'Không thu âm hay lưu ảnh','Chạm Xem để bắt đầu']


def _direct(host, ethernet=False, source=None):
    """Require a directly connected Ethernet/Wi-Fi route. Exclude this Pi."""
    address = ipaddress.IPv4Address(host)
    if not any(address in n for n in PRIVATE):
        return False
    try:
        table = ROUTES.read_text().splitlines()[1:]
        local = LOCAL.read_text()
    except OSError:
        return False
    owned = re.findall(r'(\d+\.\d+\.\d+\.\d+)\s*\n\s*/32 host LOCAL',local)
    if not owned or host in owned:
        return False
    matches = []
    for line in table:
        cells = line.split()
        if len(cells)<8:
            continue
        try:
            dst, mask = (socket.inet_ntoa(bytes.fromhex(cells[i])[::-1]) for i in (1,7))
            net = ipaddress.IPv4Network(f'{dst}/{mask}',strict=False)
            flags,metric = int(cells[3],16),int(cells[6])
        except (OSError,ValueError):
            continue
        if ethernet and cells[0] != 'eth0':
            continue
        if address in net and flags & 1:
            direct = bool(re.fullmatch(r'(?:eth|en|wl)[a-z0-9_.-]+',cells[0])
                and cells[2] == '00000000' and not flags & 0x202
                and 0 < net.prefixlen <= 30
                and address not in (net.network_address,net.broadcast_address)
                and (source is None or source in owned and ipaddress.IPv4Address(source) in net))
            matches.append((-net.prefixlen,metric,direct))
    return bool(matches and min(matches)[2])


class _Digest(HTTPDigestAuthHandler):
    def get_algorithm_impls(self, algorithm):
        if algorithm != 'SHA-256':
            return super().get_algorithm_impls(algorithm)
        def digest(value):
            return hashlib.sha256(value.encode('ascii')).hexdigest()
        return digest,lambda a,b:digest(a + ':' + b)


class _Client:
    def __init__(self,c,ethernet=False):
        self.camera = c
        self.ethernet = ethernet
        self.context = None
        if c.tls:
            self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            self.context.load_default_certs()
        self.auth = None
        self.challenge = None

    def _authorization(self):
        c = self.camera
        if c.auth == 'basic':
            return 'Basic ' + base64.b64encode((c.username+':'+c.password).encode()).decode()
        if self.challenge is None:
            return ''
        value = self.auth.get_authorization(Request(c.url),self.challenge)
        if not value:
            raise CameraError('Kiểm tra quyền xem camera')
        return 'Digest ' + value

    def _challenge(self,header):
        c = self.camera
        if c.auth != 'digest' or self.challenge is not None or not header.lower().startswith('digest '):
            raise CameraError('Kiểm tra quyền xem camera')
        try:
            fields = parse_keqv_list(parse_http_list(header[7:]))
        except ValueError:
            raise CameraError('Xác thực camera chưa hỗ trợ') from None
        challenge = {k:v for k,v in fields.items() if k in ('realm','nonce','opaque','qop','algorithm')}
        if (not challenge.get('realm') or not challenge.get('nonce') or
                challenge.get('algorithm','MD5') not in ('SHA-256','MD5') or
                any(not re.fullmatch(r'[ -~]{1,512}',v) or '"' in v or '\\' in v for v in challenge.values())):
            raise CameraError('Xác thực camera chưa hỗ trợ')
        mgr = HTTPPasswordMgrWithDefaultRealm()
        mgr.add_password(None,c.url,c.username,c.password)
        self.auth = _Digest(mgr)
        self.challenge = challenge

    async def _connect(self):
        c = self.camera
        if not self.ethernet:
            return await asyncio.open_connection(c.host,c.port,limit=16384,ssl=self.context,
                                                  server_hostname=c.host if c.tls else None)
        # The brand workflow must never fall back to a parallel Wi-Fi subnet.
        wire = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            try:
                wire.setsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,b'eth0\0')
                if wire.getsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,16).rstrip(b'\0') != b'eth0':
                    raise OSError
            except OSError:
                raise CameraError('Không thể chọn cổng eth0') from None
            wire.setblocking(False)
            await asyncio.get_running_loop().sock_connect(wire,(c.host,c.port))
            if not _direct(c.host,True,wire.getsockname()[0]):
                raise CameraError('Kiểm tra IP cùng lớp mạng eth0')
            return await asyncio.open_connection(sock=wire,limit=16384)
        except BaseException:
            wire.close()
            raise

    async def _request(self):
        c = self.camera
        auth = self._authorization()
        req = (f'GET {c.target} HTTP/1.1\r\nHost: {c.authority}\r\nAccept: image/jpeg\r\n'
               'Cache-Control: no-cache, no-store\r\nPragma: no-cache\r\nConnection: close\r\n')
        if auth:
            req += 'Authorization: ' + auth + '\r\n'
        reader,writer = await self._connect()
        try:
            if writer.get_extra_info('peername')[0] != c.host:
                raise CameraError('Sai địa chỉ camera')
            writer.write((req+'\r\n').encode('ascii'))
            await writer.drain()
            packet = await reader.readuntil(b'\r\n\r\n')
            lines = packet[:-4].decode('latin1').split('\r\n')
            match = re.fullmatch(r'HTTP/1\.[01] ([0-9]{3})(?: .*)?',lines[0])
            if not match:
                raise CameraError('Phản hồi camera không hợp lệ')
            status = int(match[1])
            headers = {}
            for row in lines[1:]:
                key,sep,value = row.partition(':')
                key = key.lower()
                if not sep or not re.fullmatch(r'[a-z0-9_-]+',key):
                    raise CameraError('Phản hồi camera không hợp lệ')
                if key in headers and key in ('content-length','transfer-encoding','content-type'):
                    raise CameraError('Phản hồi camera không hợp lệ')
                headers.setdefault(key,value.strip())
            if status == 401:
                self._challenge(headers.get('www-authenticate',''))
                return None
            if 300 <= status < 400:
                raise CameraError('Chọn URL trực tiếp của ảnh JPEG')
            if status == 403:
                raise CameraError('Không có quyền xem camera')
            if status != 200 or headers.get('content-type','').split(';')[0].strip().lower()!='image/jpeg':
                raise CameraError('Địa chỉ cần trả về ảnh JPEG')
            if self.ethernet and self.challenge is None:
                raise CameraError('Camera chưa xác thực Digest')
            return await _body(reader,headers)
        finally:
            writer.close()

    async def jpeg(self):
        async with asyncio.timeout(3.):
            for _ in range(2):
                if not _direct(self.camera.host,self.ethernet):
                    raise CameraError('Kiểm tra IP cùng lớp mạng eth0' if self.ethernet else
                                      'Camera cần ở cùng mạng LAN')
                data = await self._request()
                if data is not None:
                    return data
        raise CameraError('Kiểm tra quyền xem camera')


async def _body(reader,headers):
    kind = headers.get('transfer-encoding','').lower()
    size = headers.get('content-length')
    if headers.get('content-encoding','identity').lower() != 'identity':
        raise CameraError('Định dạng ảnh chưa hỗ trợ')
    if kind:
        if kind != 'chunked' or size is not None:
            raise CameraError('Phản hồi camera không hợp lệ')
        data = bytearray()
        for _ in range(8192):
            raw = (await reader.readuntil(b'\r\n'))[:-2].partition(b';')[0]
            if not re.fullmatch(rb'[a-fA-F0-9]{1,8}',raw):
                raise CameraError('Lỗi tải ảnh JPEG')
            n = int(raw,16)
            if n == 0:
                return bytes(data)
            if n + len(data) > LIMIT:
                break
            data.extend(await reader.readexactly(n))
            if await reader.readexactly(2) != b'\r\n':
                raise CameraError('Lỗi tải ảnh JPEG')
    elif size is not None:
        if re.fullmatch('[0-9]{1,8}',size) and 0 < int(size) <= LIMIT:
            return await reader.readexactly(int(size))
    else:
        data = bytearray()
        while len(data) <= LIMIT:
            chunk = await reader.read(32768)
            if not chunk:
                return bytes(data)
            data.extend(chunk)
    raise CameraError('Ảnh vượt giới hạn 4 MiB')


class _Decoder:
    """One local, single-threaded process per tap. Exactly one JPEG in flight."""
    def __init__(self):
        self.proc = None

    async def _open(self):
        # The multipart envelope is built locally, never supplied by the camera.
        argv = [FFMPEG,'-hide_banner','-loglevel','error','-nostdin','-nostats',
                '-protocol_whitelist','pipe','-probesize','32','-analyzeduration','1',
                '-f','mpjpeg','-c:v','mjpeg','-threads','1','-max_pixels',str(PIXELS),
                '-i','pipe:0','-filter_threads','1','-an','-sn','-dn',
                '-vf','scale=320:180:force_original_aspect_ratio=decrease:flags=fast_bilinear,'
                      'pad=320:180:(ow-iw)/2:(oh-ih)/2:black,setsar=1',
                '-c:v','rawvideo','-pix_fmt','rgb565le','-threads','1','-flush_packets','1',
                '-f','rawvideo','pipe:1']
        try:
            self.proc = await asyncio.create_subprocess_exec(*argv,stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,
                env={'PATH':'/usr/bin:/bin', 'LANG':'C'})
        except OSError:
            raise CameraError('Kiểm tra bộ giải mã FFmpeg') from None

    async def decode(self,data):
        if (not 4 <= len(data) <= LIMIT or not data.startswith(b'\xff\xd8\xff')
                or not data.rstrip(b'\r\n').endswith(b'\xff\xd9')):
            raise CameraError('Ảnh JPEG không hợp lệ')
        if self.proc is None:
            await self._open()
        try:
            async with asyncio.timeout(2.):
                self.proc.stdin.write(('--jpeg\r\nContent-Type: image/jpeg\r\n'
                                       'Content-Length: %d\r\n\r\n'%len(data)).encode())
                self.proc.stdin.write(data)
                self.proc.stdin.write(b'\r\n')
                await self.proc.stdin.drain()
                return await self.proc.stdout.readexactly(SIZE)
        except (OSError,asyncio.IncompleteReadError,TimeoutError):
            raise CameraError('Không giải mã được ảnh JPEG') from None

    async def close(self):
        proc,self.proc = self.proc,None
        if proc is not None:
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            await proc.wait()


def _write(folder,frame):
    if len(frame) != SIZE:
        raise CameraError('Khung ảnh không đúng kích thước')
    tmp = folder/'frame.next'
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:
        f.write(frame)
    tmp.replace(folder/'frame')


def _clear(folder):
    for name in ('frame','frame.next'):
        (folder/name).unlink(missing_ok=True)


BRANDS = (
    ('Hikvision','192.168.1.64','/ISAPI/Streaming/channels/101/picture'),
    ('Dahua','192.168.1.108','/cgi-bin/snapshot.cgi?channel=1'),
    ('AXIS','192.168.0.90','/axis-cgi/jpg/image.cgi'),
)


def brand_description(index:int):
    index = max(0,min(len(BRANDS)-1,index))
    name,ip,_ = BRANDS[index]
    hint = 'AXIS OS 11.11 trở về trước' if index == 2 else 'IP gợi ý, có thể đã thay đổi'
    return index,'ok',[name,ip,hint,'LAN eth0 · HTTP 80 · Digest',
                       'Nhập tài khoản của camera', 'Chạm Xem để bắt đầu']


def _session(index,ip,username,password):
    if (type(index) is not int or not 0<=index<len(BRANDS) or not isinstance(ip,str)
            or not isinstance(username,str) or not isinstance(password,str)
            or not 1<=len(username)<=32 or not 1<=len(password)<=64):
        raise CameraError('Kiểm tra IP và tài khoản camera')
    name,_,path = BRANDS[index]
    try:
        if str(ipaddress.IPv4Address(ip)) != ip:
            raise ValueError
        return _profile({'name':name,'url':'http://'+ip+path,'auth':'digest',
                         'username':username,'password':password})
    except ValueError:
        raise CameraError('Kiểm tra IP và tài khoản camera') from None


async def _view(c,index,title,folder,publish,ethernet):
    decoder = _Decoder()
    try:
        client = _Client(c,ethernet)
        shown = False
        while True:
            started = time.monotonic()
            jpg = await client.jpeg()
            pixels = await decoder.decode(jpg)
            _write(folder,pixels)
            del jpg,pixels
            if not shown:
                publish('live',index,[title,'Xem qua LAN' if ethernet else 'Xem ảnh JPEG'])
                shown = True
            await asyncio.sleep(max(0., .25-(time.monotonic()-started)))
    except CameraError as exc:
        why = str(exc)
    except (TimeoutError, asyncio.IncompleteReadError):
        why = 'Camera không phản hồi đủ ảnh'
    except ssl.SSLError:
        why = 'Kiểm tra chứng chỉ camera'
    except Exception:
        why = 'Không kết nối được camera'
    finally:
        try:
            _clear(folder)
        finally:
            await decoder.close()
    publish('error',index,[title,why,'Chạm Xem để thử lại'])


async def preview(index:int,folder:Path,publish):
    """Explicitly selected saved profile on a directly connected LAN."""
    _clear(folder)
    try:
        idx,c,title = _select(index)
        if c is None:
            publish('warn',0,NO_CONFIG[:])
            return
        if index != idx:
            raise CameraError('Chọn lại camera')
    except CameraError as exc:
        publish('error',0,['Camera IP',str(exc),'Chạm Xem để thử lại'])
        return
    await _view(c,index,title,folder,publish,False)


async def preview_brand(index:int,ip:str,username:str,password:str,folder:Path,publish):
    """One manual selection and one camera. Never persist session credentials."""
    _clear(folder)
    try:
        camera = _session(index,ip,username,password)
    except CameraError as exc:
        publish('error',max(0,min(index,2)),['Camera IP',str(exc),'Chạm Xem để thử lại'])
        return
    del username,password
    await _view(camera,index,camera.name+' · '+ip,folder,publish,True)
