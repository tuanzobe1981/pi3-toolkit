"""Pull one authenticated on-link JPEG source. No scan, proxy, decoder or transcoder."""
import asyncio
import contextlib
import io
import json
import os
import secrets
import ssl
import stat
import tempfile
import threading
import time
from dataclasses import replace
from pathlib import Path

from pi3ui.field import camera as cam
from .files import atomic
from .state import Error, digest, need

# These are requests only. Firmware may ignore a secondary channel/size or
# reject it. Report dimensions read from the actual returned JPEG.
_SUB = ('/ISAPI/Streaming/channels/102/picture',
        '/cgi-bin/snapshot.cgi?channel=1&subtype=1',
        '/axis-cgi/jpg/image.cgi?resolution=640x480')
_FPS = 4
_IDLE = 30
_AGAIN = 'Camera gián đoạn. Hãy thử lại sau vài giây.'
_LOCKED = 'Không mở được kho camera. Kiểm tra quyền và khóa trên Pi.'
_CLOSED = 'Phiên camera đã đóng. Hãy mở lại.'


class _Local(cam._Client):
    async def _connect(self):
        reader, writer = await super()._connect()
        try:
            # Check actual route source before transmitting the HTTP request.
            source = writer.get_extra_info('sockname')[0]
            need(cam._direct(self.camera.host, source=source),
                 'Camera cần nối trực tiếp với mạng LAN của Pi.', 409)
            return reader, writer
        except BaseException:
            writer.close()
            raise


def _dimensions(frame):
    try:
        from PIL.JpegImagePlugin import JpegImageFile
    except ImportError:
        raise Error('Thiếu python3-pil trên Pi.', 503) from None
    try:
        if not (4 <= len(frame) <= cam.LIMIT and frame.startswith(b'\xff\xd8\xff')
                and frame.endswith(b'\xff\xd9')):
            raise ValueError
        # Parse metadata only. Do not allocate the unpacked image on the Pi.
        with JpegImageFile(io.BytesIO(frame)) as image:
            w, h = image.size
            if w > 0 and h > 0 and w*h <= cam.PIXELS:
                return w, h
    except Exception:
        pass
    raise Error('Ảnh JPEG hỏng hoặc quá lớn. Thử chọn luồng phụ.', 422)


def _private_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as src:
        st = os.fstat(fd)
        need(stat.S_ISREG(st.st_mode) and st.st_uid == os.geteuid()
             and not st.st_mode & 0o077 and st.st_nlink == 1 and st.st_size <= 16384,
             _LOCKED, 503)
        return src.read(16385)


def _publish(path, value):
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(value)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
        folder = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)


class _Vault:
    """One authenticated encrypted file per phone, restricted to the service uid."""
    def __init__(self, home):
        self.home = Path(home) / 'camera'

    def path(self, uid):
        return self.home / (digest(uid) + '.bin')

    def _cipher(self, create=False):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        self.home.mkdir(mode=0o700, exist_ok=True)
        st = self.home.lstat()
        need(stat.S_ISDIR(st.st_mode) and st.st_uid == os.geteuid()
             and not st.st_mode & 0o077, _LOCKED, 503)
        key = self.home / 'key'
        if create and not key.exists() and not any(self.home.glob('*.bin')):
            _publish(key, secrets.token_bytes(32))
        raw = _private_file(key)
        need(len(raw) == 32, _LOCKED, 503)
        return AESGCM(raw)

    def read(self, uid):
        try:
            path = self.path(uid)
            if not path.exists():
                return []
            box = self._cipher()
            blob = _private_file(path)
            return json.loads(box.decrypt(blob[:12], blob[12:], path.name.encode()))
        except Exception:
            raise Error(_LOCKED, 503) from None

    def store(self, uid, entry):
        rows = self.read(uid)
        for row in rows:
            if (row['brand'],row['ip'],row['user']) == (entry['brand'],entry['ip'],entry['user']):
                row.update(entry)
                break
        else:
            need(len(rows) < 8, 'Đã lưu 8 camera. Hãy xóa hồ sơ cũ.', 409)
            rows.append(dict(entry, id=secrets.token_hex(8)))
        self.write(uid, rows)

    def write(self, uid, rows):
        path = self.path(uid)
        try:
            if not rows:
                path.unlink(missing_ok=True)
                return
            box = self._cipher(create=True)
            nonce = secrets.token_bytes(12)
            data = box.encrypt(nonce, json.dumps(rows).encode(), path.name.encode())
            _publish(path, nonce + data)
        except Exception:
            raise Error(_LOCKED, 503) from None


class _Feed:
    def __init__(self, uid, profile):
        self.uid = uid
        self.client = _Local(profile)
        self.frame = None
        self.size = None
        self.age = 0
        self.expires = time.monotonic() + _IDLE
        self.errors = self.retry = 0
        self.busy = False


class Video:
    def __init__(self, home):
        self.feed = None
        self.vault = _Vault(home)
        self.lock = threading.RLock()
        self.timer = None

    def profiles(self, uid):
        with self.lock:
            return [{key: row[key] for key in ('id','ip','brand','stream')}
                    for row in self.vault.read(uid)]

    def forget(self, uid, key):
        with self.lock:
            rows = self.vault.read(uid)
            need(any(x['id'] == key for x in rows), 'Không tìm thấy camera.', 404)
            self.vault.write(uid, [x for x in rows if x['id'] != key])
            self.close(uid)

    def revoke(self, uid):
        with self.lock:
            self.close(uid)
            self.vault.write(uid, [])

    def close(self, uid):
        with self.lock:
            if self.feed and self.feed.uid == uid:
                self.feed = None
                if self.timer:
                    self.timer.cancel()
                    self.timer = None

    def _expire(self):
        # Single watchdog while a stream is open. Never retain idle authorization.
        with self.lock:
            if self.feed and self.feed.expires <= time.monotonic():
                self.close(self.feed.uid)
            if self.feed and self.timer in (None, threading.current_thread()):
                self.timer = threading.Timer(max(.1, self.feed.expires-time.monotonic()), self._expire)
                self.timer.daemon = True
                self.timer.start()

    def open(self, uid, data):
        with self.lock:
            self._expire()
            need(not self.feed or (self.feed.uid == uid and not self.feed.busy),
                 'Pi đang xem camera. Hãy chờ hoặc đóng phiên cũ.', 409)
            need(isinstance(data, dict))
            saved = 'id' in data
            if saved:
                need(set(data) <= {'id','stream'})
                row = next((x for x in self.vault.read(uid) if x['id'] == data['id']), None)
                need(row, 'Không tìm thấy camera.', 404)
                data = dict(row, stream=data.get('stream', row['stream']))
            else:
                need(set(data) <= {'ip','brand','user','password','stream','remember','https'})
            stream = data.get('stream', 'main')
            https = data.get('https', False)
            remember = data.get('remember', False)
            need(stream in ('main','sub') and type(https) is bool and type(remember) is bool)
            brand = data.get('brand')
            try:
                profile = cam._session(brand, data.get('ip'), data.get('user'), data.get('password'))
            except cam.CameraError as exc:
                raise Error(str(exc)) from None
            need(cam._direct(profile.host), 'Camera cần ở cùng mạng LAN với Pi.', 409)
            if stream == 'sub':
                profile = replace(profile, target=_SUB[brand])
            if https:
                profile = replace(profile, tls=True, port=443)
            self.close(uid)
            self.feed = feed = _Feed(uid, profile)
            self._expire()
        try:
            self._pull(feed)
            with self.lock:
                need(self.feed is feed, _CLOSED, 409)
                if remember and not saved:
                    self.vault.store(uid, dict(brand=brand, ip=profile.host, user=profile.username,
                                               password=profile.password, stream=stream, https=https))
                return dict(stream=stream, brand=brand, remember=saved or remember, codec='JPEG',
                            width=feed.size[0], height=feed.size[1], maxFps=_FPS)
        except Exception:
            with self.lock:
                if self.feed is feed:
                    self.close(uid)
            raise

    def jpeg(self, uid):
        with self.lock:
            self._expire()
            feed = self.feed
            need(feed and feed.uid == uid, _CLOSED, 409)
        return self._pull(feed)

    def _pull(self, feed):
        with self.lock:
            need(self.feed is feed, _CLOSED, 409)
            now = time.monotonic()
            if feed.frame and now-feed.age < 1/_FPS:
                return feed.frame
            need(not feed.busy and now >= feed.retry, _AGAIN, 503)
            feed.busy = True
        try:
            try:
                frame = asyncio.run(feed.client.jpeg())
                need(feed.client.challenge is not None, 'Camera cần hỗ trợ đăng nhập Digest.', 422)
                size = _dimensions(frame)
            except ssl.SSLError:
                raise Error('Không xác minh được chứng chỉ camera.', 422) from None
            except (OSError, asyncio.IncompleteReadError, TimeoutError):
                # Only subsequent phone pulls retry, never background reconnects
                # after the phone has gone away. No retry on an authentication error.
                with self.lock:
                    need(self.feed is feed, _CLOSED, 409)
                    feed.errors += 1
                    if feed.errors >= 4:
                        self.close(feed.uid)
                        raise Error('Mất tín hiệu camera. Hãy kiểm tra LAN và mở lại.', 409) from None
                    feed.retry = time.monotonic() + 2**(feed.errors-1)
                raise Error(_AGAIN, 503) from None
            except cam.CameraError as exc:
                raise Error(str(exc), 422) from None
            except Error:
                raise
            except Exception:
                raise Error('Không đọc được ảnh camera. Kiểm tra luồng và quyền xem.', 422) from None
            with self.lock:
                need(self.feed is feed, _CLOSED, 409)
                feed.frame, feed.size = frame, size
                feed.age = time.monotonic()
                feed.expires = feed.age + _IDLE
                feed.errors = feed.retry = 0
                return frame
        except Error as exc:
            with self.lock:
                if self.feed is feed and exc.status != 503:
                    self.close(feed.uid)
            raise
        finally:
            with self.lock:
                feed.busy = False

    def save(self, uid, data, files):
        need(isinstance(data, dict) and set(data) <= {'label'})
        label = data.get('label', 'photo')
        need(label in ('before', 'after', 'photo'))
        with self.lock:
            self._expire()
            feed = self.feed
            need(feed and feed.uid == uid, _CLOSED, 409)
        frame = self._pull(feed)
        name = 'camera-{}-{}-{}.jpg'.format(time.strftime('%Y%m%d-%H%M%S'), label,
                                           secrets.token_hex(4))
        with atomic(files.open(uid), 'pi', (name,), len(frame)) as out:
            out.write(frame)
            with self.lock:
                need(self.feed is feed, _CLOSED, 409)
        return dict(name=name)

