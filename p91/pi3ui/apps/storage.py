"""Pi file manager backend. A single foreground transfer, no privileged helpers."""
import contextlib
import ctypes
import errno
import functools
import hashlib
import ipaddress
import json
import os
import re
import secrets
import select
import stat
import subprocess
import tempfile
import threading
import time
import unicodedata
from urllib.parse import quote as _store_quote


class StoreError(Exception):
    """Safe to display. No credentials, paths, remote messages or stderr."""


_ST_BAD = 'Tên tệp hoặc đường dẫn không hợp lệ.'
_ST_STALE = 'Tệp đã thay đổi. Hãy chọn lại.'
_ST_EXISTS = 'Đã có tên này. Hãy chọn tên khác.'
_ST_CANCEL = 'Đã dừng thao tác.'
_ST_VERIFY = 'Không xác minh được bản sao. Giữ tệp gốc.'
_ST_DENIED = 'Không đủ quyền đọc hoặc ghi.'
_ST_LIMIT = 'Thư mục quá lớn. Hãy chọn thư mục nhỏ hơn.'
_ST_DIR = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
_ST_READ = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
_ST_CHUNK = 128 * 1024
_ST_LIST = 2 * 1024 * 1024
_ST_PORTS = {'SMB': 445, 'FTP': 21, 'FTPS': 21, 'SFTP': 22, 'WEBDAV': 443}


def _st_name(name):
    if (not isinstance(name, str) or not name or name[0] == '.' or name[-1] == '.'
            or name.strip() != name or not name.isprintable()
            or any(c in name for c in '/\\:*?"<>|／＼') or len(name.encode()) > 240):
        raise StoreError(_ST_BAD)
    return name


def _st_parts(parts, require_file=False):
    if (not isinstance(parts, (tuple, list)) or len(parts) > 48
            or (require_file and not parts)):
        raise StoreError(_ST_BAD)
    result = tuple(_st_name(p) for p in parts)
    if len('/'.join(result).encode()) > 3072:
        raise StoreError(_ST_BAD)
    return result


def _st_version(s):
    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
        raise StoreError(_ST_STALE)
    return s.st_size, s.st_dev, s.st_ino, s.st_mtime_ns, s.st_ctime_ns


def _st_operation(fn):
    @functools.wraps(fn)
    def call(self, *args, **kwargs):
        if not self._lock.acquire(False):
            raise StoreError('Đang có thao tác khác.')
        try:
            self._abort.clear()
            return fn(self, *args, **kwargs)
        except FileExistsError:
            raise StoreError(_ST_EXISTS) from None
        except PermissionError:
            raise StoreError(_ST_DENIED) from None
        except OSError as e:
            if e.errno in (errno.ENOSPC, errno.EDQUOT):
                raise StoreError('Không đủ dung lượng trống.') from None
            raise StoreError('Không truy cập được tệp hoặc ổ đĩa.') from None
        except (TypeError, ValueError, OverflowError, RecursionError):
            raise StoreError('Dữ liệu hoặc tham số không hợp lệ.') from None
        finally:
            self._lock.release()
    return call


def _st_mount_id(fd):
    with open('/proc/self/fdinfo/' + str(fd), encoding='ascii') as info:
        for line in info:
            if line.startswith('mnt_id:'):
                return int(line.split()[1])
    raise StoreError('Không xác minh được điểm gắn ổ đĩa.')


def _st_mounts():
    def decode(value):
        return re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1], 8)), value)
    with open('/proc/self/mountinfo', encoding='utf8', errors='surrogateescape') as info:
        for line in info:
            left, sep, right = line.partition(' - ')
            fields, kind = left.split(), right.split()
            if sep and len(fields) >= 6 and len(kind) >= 3 and fields[0].isdigit():
                yield int(fields[0]), decode(fields[4]), kind[0], decode(kind[1]), fields[3]


def _st_usb(source):
    if not re.fullmatch(r'/dev/sd[a-z]+[0-9]*', source):
        return False
    try:
        s = os.stat(source, follow_symlinks=False)
    except OSError:
        return False
    if not stat.S_ISBLK(s.st_mode):
        return False
    path = '/sys/dev/block/%d:%d' % (os.major(s.st_rdev), os.minor(s.st_rdev))
    return bool(re.search(r'/usb[0-9]+/', os.path.realpath(path)))


def _st_publish(src, before, dst, after):
    # Fail closed if this filesystem cannot guarantee atomic no-replace.
    libc = ctypes.CDLL(None, use_errno=True)
    if not hasattr(libc, 'renameat2'):
        raise StoreError('Ổ đĩa không hỗ trợ đổi tên an toàn.')
    if libc.renameat2(src, os.fsencode(before), dst, os.fsencode(after), 1):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


class Store:
    PI = '/var/lib/pi3media/common'
    NFS = '/srv/pi3-nfs'
    KNOWN_HOSTS = '/etc/pi3ui/known_hosts'
    RCLONE = '/opt/pi3ui/share-v084/usr/bin/rclone' if os.path.isfile('/opt/pi3ui/share-v084/usr/bin/rclone') else '/usr/bin/rclone'
    RESERVE = 2 * 1024**3

    def __init__(self):
        self._lock = threading.Lock()
        self._abort = threading.Event()
        self._pins = {}
        self._seen = {}
        self.protocol = ''
        self._env = {}
        self._prefix = ''

    def cancel(self):
        self._abort.set()

    def _live(self):
        if self._abort.is_set():
            raise StoreError(_ST_CANCEL)

    def disconnect(self):
        self.cancel()
        with self._lock:
            self.protocol = ''
            self._env.clear()
            self._prefix = ''
            self._pins.pop('Net', None)
            self._seen.pop('Net', None)

    def _mount(self, side):
        if side == 'Pi':
            return self.PI, None
        if side == 'Net' and self.protocol != 'NFS':
            raise StoreError('Hãy kết nối máy chủ trước.')
        if side not in ('USB', 'Net'):
            raise StoreError(_ST_BAD)
        found = []
        for mid, path, fs, source, sub in _st_mounts():
            if side == 'Net' and path == self.NFS and fs in ('nfs', 'nfs4'):
                found.append((path, mid))
            elif (side == 'USB' and sub == '/' and
                  (path in ('/mnt', '/media') or path.startswith(('/mnt/', '/media/'))) and
                  fs in ('vfat', 'exfat', 'ntfs', 'ntfs3', 'fuseblk', 'ext2', 'ext3',
                         'ext4', 'xfs', 'btrfs', 'udf', 'iso9660') and _st_usb(source)):
                found.append((path, mid))
        pin = self._pins.get(side)
        if pin:
            if pin in found:
                return pin
            self._pins.pop(side, None)
            raise StoreError('Ổ đĩa đã thay đổi. Hãy chọn lại.')
        for path, mid in sorted(found):
            if os.access(path, os.R_OK | os.X_OK):
                self._pins[side] = (path, mid)
                return path, mid
        if side == 'USB':
            raise StoreError('Chưa có USB đã gắn và đọc được trong /media hoặc /mnt.')
        raise StoreError('Chưa gắn NFS tại /srv/pi3-nfs.')

    @contextlib.contextmanager
    def _directory(self, side, parts):
        root, mid = self._mount(side)
        fd = os.open('/', _ST_DIR)
        try:
            for name in root.strip('/').split('/'):
                child = os.open(name, _ST_DIR, dir_fd=fd)
                os.close(fd)
                fd = child
            actual = _st_mount_id(fd)
            if mid is not None and actual != mid:
                raise StoreError('Điểm gắn ổ đĩa đã thay đổi.')
            for name in parts:
                child = os.open(name, _ST_DIR, dir_fd=fd)
                os.close(fd)
                fd = child
                if _st_mount_id(fd) != actual:
                    raise StoreError('Không mở điểm gắn lồng nhau.')
            yield fd, root
        finally:
            os.close(fd)

    @_st_operation
    def root(self, side):
        with self._directory(side, ()) as (_, path):
            return path

    @_st_operation
    def connect(self, protocol, host='', username='', password='', port=0, base=''):
        self._env.clear()
        self._prefix = self.protocol = ''
        self._pins.pop('Net', None)
        self._seen.pop('Net', None)
        if not isinstance(protocol, str):
            raise StoreError('Giao thức không hợp lệ.')
        proto = protocol.upper()
        if proto == 'NFS':
            self.protocol = proto
            try:
                with self._directory('Net', ()):
                    return
            except Exception:
                self.protocol = ''
                raise
        if proto not in _ST_PORTS or not isinstance(host, str) or not 0 < len(host) <= 253:
            raise StoreError('Giao thức hoặc địa chỉ không hợp lệ.')
        if not all(isinstance(v, str) and v.isprintable() and len(v.encode()) <= 1024
                   for v in (username, password, base)):
            raise StoreError('Thông tin kết nối không hợp lệ.')
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            if (re.fullmatch(r'[0-9.]+', host) or not all(
                    re.fullmatch(r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?', p)
                    for p in host.split('.'))):
                raise StoreError('Tên máy không hợp lệ.') from None
        else:
            if ip.is_multicast or ip.is_unspecified or ip.is_link_local or '%' in host:
                raise StoreError('Địa chỉ không hợp lệ.')
        port = str(_ST_PORTS[proto] if port in ('', 0, '0', None) else port)
        if not re.fullmatch(r'[0-9]{1,5}', port) or not 1 <= int(port) <= 65535:
            raise StoreError('Cổng không hợp lệ.')
        path = base.strip('/')
        if path:
            _st_parts(path.split('/'))
        fields = {'TYPE': 'ftp' if proto == 'FTPS' else proto.lower(),
                  'HOST': host, 'PORT': port, 'USER': username}
        if proto == 'SFTP':
            try:
                info = os.stat(self.KNOWN_HOSTS, follow_symlinks=False)
                ok = (stat.S_ISREG(info.st_mode) and info.st_size and not info.st_mode & 0o022
                      and info.st_uid == 0 and os.access(self.KNOWN_HOSTS, os.R_OK))
            except OSError:
                ok = False
            if not ok:
                raise StoreError('SFTP cần khóa máy chủ đã xác minh trong /etc/pi3ui/known_hosts.')
            fields.update(KNOWN_HOSTS_FILE=self.KNOWN_HOSTS, SHELL_TYPE='none',
                          SKIP_LINKS='true', DISABLE_HASHCHECK='true', KEY_USE_AGENT='false',
                          ASK_PASSWORD='false')
        elif proto == 'WEBDAV':
            hostport = ('[' + host + ']' if ':' in host else host) + ':' + port
            fields = {'TYPE': 'webdav', 'VENDOR': 'other', 'USER': username,
                      'URL': 'https://' + hostport + '/' + (_store_quote(path) + '/' if path else '')}
            path = ''
        elif proto in ('FTP', 'FTPS'):
            fields.update(EXPLICIT_TLS='true' if proto == 'FTPS' else 'false',
                          TLS='false', NO_CHECK_CERTIFICATE='false', ASK_PASSWORD='false')
        elif proto == 'SMB' and '\\' in username:
            fields['DOMAIN'], fields['USER'] = username.split('\\', 1)
        if password:
            result = self._run(['obscure', '-'], secret=password.encode() + b'\n',
                               timeout=8, limit=4096)
            encoded = result.strip().decode('ascii')
            if not re.fullmatch(r'[A-Za-z0-9_-]+', encoded):
                raise StoreError('Không mã hóa được thông tin kết nối.')
            fields['PASS'] = encoded
        self._env = {'RCLONE_CONFIG_PISTORE_' + k: v for k, v in fields.items()}
        self._prefix = 'pistore:' + ('/' if path and base.startswith('/') and
                                     proto in ('SFTP', 'FTP', 'FTPS') else '') + (path + '/' if path else '')
        self.protocol = proto

    def _run(self, args, *, timeout=35, limit=_ST_LIST, secret=None, output=None, fds=()):
        self._live()
        cmd = [self.RCLONE, '--config', '/dev/null', '--ask-password=false', '--stats=0',
               '--log-level=ERROR', '--retries=1', '--low-level-retries=1', '--contimeout=7s',
               '--timeout=20s', '--transfers=1', '--checkers=1', *args]
        env = {'PATH': '/usr/bin:/bin', 'HOME': '/nonexistent', 'LC_ALL': 'C.UTF-8'}
        if secret is None:
            env.update(self._env)
        try:
            proc = subprocess.Popen(cmd, env=env, shell=False, close_fds=True, pass_fds=fds,
                                    stdin=subprocess.PIPE if secret is not None else subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        except FileNotFoundError:
            raise StoreError('Thiếu /usr/bin/rclone trên Pi.') from None
        deadline = time.monotonic() + timeout
        result, total = bytearray(), 0

        def check():
            self._live()
            if time.monotonic() >= deadline:
                raise StoreError('Hết thời gian chờ máy chủ.')
        try:
            if secret is not None:
                if proc.stdin.write(secret) != len(secret):
                    raise StoreError('Không gửi được thông tin kết nối.')
                proc.stdin.close()
            while True:
                check()
                if not select.select([proc.stdout], [], [], 0.1)[0]:
                    continue
                chunk = os.read(proc.stdout.fileno(), _ST_CHUNK)
                if not chunk:
                    break
                total += len(chunk)
                if total > limit:
                    raise StoreError(_ST_VERIFY if output else _ST_LIMIT)
                if output:
                    output(chunk)
                else:
                    result.extend(chunk)
            while proc.poll() is None:
                check()
                time.sleep(0.01)
            check()
            if proc.returncode:
                raise StoreError('Máy chủ từ chối hoặc mất kết nối. Kiểm tra tài khoản và quyền.')
            return bytes(result)
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            proc.stdout.close()
            if proc.stdin:
                proc.stdin.close()

    def _remote(self, side):
        if side == 'Net' and not self.protocol:
            raise StoreError('Hãy kết nối máy chủ trước.')
        return side == 'Net' and self.protocol != 'NFS'

    def _path(self, parts):
        # Always a fixed rclone remote. No filename can supply a flag or backend.
        return self._prefix + '/'.join(_st_parts(parts))

    def _records(self, side, parts):
        records = {}

        def add(name, folder, version):
            self._live()
            try:
                _st_name(name)
            except StoreError:
                return
            if name in records:
                raise StoreError('Máy chủ trả về tên tệp trùng nhau.')
            if len(records) >= 10000:
                raise StoreError(_ST_LIMIT)
            records[name] = (folder, version)

        if self._remote(side):
            data = json.loads(self._run(['lsjson', '--no-mimetype', '--max-depth', '1',
                                         '--', self._path(parts)]))
            if not isinstance(data, list):
                raise StoreError('Danh sách máy chủ không hợp lệ.')
            for row in data:
                if not isinstance(row, dict):
                    raise StoreError('Danh sách máy chủ không hợp lệ.')
                name, folder, size = row.get('Name'), row.get('IsDir'), row.get('Size')
                if type(folder) is not bool or row.get('Path') != name:
                    raise StoreError('Phản hồi máy chủ không hợp lệ.')
                if folder:
                    add(name, True, (0,))
                elif type(size) is int and 0 <= size < 2**63 - 1:
                    add(name, False, (size, row.get('ModTime'), row.get('ID')))
        else:
            with self._directory(side, parts) as (fd, _), os.scandir(fd) as entries:
                for item in entries:
                    self._live()
                    try:
                        s = item.stat(follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    if stat.S_ISDIR(s.st_mode):
                        add(item.name, True, (0,))
                    elif stat.S_ISREG(s.st_mode) and s.st_nlink == 1:
                        add(item.name, False, _st_version(s))
        return records

    @_st_operation
    def listing(self, side, parts=()):
        parts = _st_parts(parts)
        records = self._records(side, parts)
        # Preserve the observed versions across the confirmation dialog and
        # a switch to another destination. Bound memory for large directories.
        history = self._seen.setdefault(side, {})
        history.pop(parts, None)
        while len(history) >= 3:
            history.pop(next(iter(history)))
        history[parts] = records
        rows = [(name, folder, version[0]) for name, (folder, version) in records.items()]
        return sorted(rows, key=lambda v: (not v[1], v[0].casefold(), v[0]))

    def _selected(self, side, parts):
        current = self._info(side, parts)
        records = self._seen.get(side, {}).get(parts[:-1])
        if records is not None and parts[-1] in records and records[parts[-1]] != (False, current):
            raise StoreError(_ST_STALE)
        return current

    def _info(self, side, parts):
        if self._remote(side):
            item = self._records(side, parts[:-1]).get(parts[-1])
            if not item or item[0]:
                raise StoreError(_ST_STALE)
            return item[1]
        with self._directory(side, parts[:-1]) as (fd, _):
            return _st_version(os.stat(parts[-1], dir_fd=fd, follow_symlinks=False))

    def _confirm(self, side, parts, version):
        self._live()
        if self._info(side, parts) != version:
            raise StoreError(_ST_STALE)

    def _unused(self, side, parts):
        if self._remote(side) and self.protocol == 'SMB' and self._prefix == 'pistore:' and len(parts) < 2:
            raise StoreError('Hãy chọn thư mục chia sẻ SMB trước.')
        def key(name):
            return unicodedata.normalize('NFC', name).casefold()
        target = key(parts[-1])
        if any(key(name) == target for name in self._records(side, parts[:-1])):
            raise StoreError(_ST_EXISTS)

    @contextlib.contextmanager
    def _file(self, side, parts, version):
        if self._remote(side):
            yield None
            return
        with self._directory(side, parts[:-1]) as (parent, _):
            fd = os.open(parts[-1], _ST_READ, dir_fd=parent)
            try:
                if (_st_version(os.fstat(fd)) != version or
                        _st_mount_id(fd) != _st_mount_id(parent)):
                    raise StoreError(_ST_STALE)
                yield fd
            finally:
                os.close(fd)

    def _digest(self, side, parts, version, source_fd, destination_fd=None):
        self._live()
        sha, count = hashlib.sha256(), 0

        def consume(chunk):
            nonlocal count
            self._live()
            count += len(chunk)
            if count > version[0]:
                raise StoreError(_ST_VERIFY)
            sha.update(chunk)
            if destination_fd is not None:
                view = memoryview(chunk)
                while view:
                    self._live()
                    written = os.write(destination_fd, view)
                    if written <= 0:
                        raise StoreError(_ST_VERIFY)
                    view = view[written:]

        if source_fd is None:
            self._run(['cat', '--count', str(version[0] + 1), '--max-depth', '1',
                       '--', self._path(parts)], timeout=3600, limit=version[0], output=consume)
        else:
            os.lseek(source_fd, 0, os.SEEK_SET)
            while True:
                chunk = os.read(source_fd, _ST_CHUNK)
                if not chunk:
                    break
                consume(chunk)
            if _st_version(os.fstat(source_fd)) != version:
                raise StoreError(_ST_STALE)
        if count != version[0]:
            raise StoreError(_ST_VERIFY)
        self._confirm(side, parts, version)
        return sha.digest()

    def _space(self, fd, side, size):
        fs = os.fstatvfs(fd)
        if fs.f_bavail * fs.f_frsize < size + (self.RESERVE if side == 'Pi' else 0):
            raise StoreError('Không đủ chỗ. Pi cần giữ 2 GiB trống.' if side == 'Pi'
                             else 'Ổ đĩa đích không đủ chỗ.')

    def _to_local(self, side, parts, version, srcfd, dest, target):
        with self._directory(dest, target[:-1]) as (parent, _):
            self._space(parent, dest, version[0])
            temp = '.pi-transfer-' + secrets.token_hex(16)
            fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW |
                         os.O_RDWR | os.O_CLOEXEC, 0o600, dir_fd=parent)
            published = False
            try:
                digest = self._digest(side, parts, version, srcfd, fd)
                os.fsync(fd)
                v = _st_version(os.fstat(fd))
                if v[0] != version[0] or v != _st_version(os.stat(temp, dir_fd=parent, follow_symlinks=False)):
                    raise StoreError(_ST_VERIFY)
                self._live()
                _st_publish(parent, temp, parent, target[-1])
                published = True
                os.fsync(parent)
                if self._info(dest, target)[:3] != v[:3]:
                    raise StoreError(_ST_VERIFY)
                return digest
            finally:
                os.close(fd)
                if not published:
                    with contextlib.suppress(OSError):
                        os.unlink(temp, dir_fd=parent)

    def _to_remote(self, side, parts, version, srcfd, target):
        # Pin the local file, so the child never reopens an untrusted path.
        # For remote-to-remote operations an anonymous staging file also
        # prevents rclone from interpreting a remote directory as a transfer.
        with contextlib.ExitStack() as stack:
            stage = None
            if srcfd is None:
                parent, _ = stack.enter_context(self._directory('Pi', ()))
                self._space(parent, 'Pi', version[0])
                tmp = stack.enter_context(tempfile.TemporaryFile(dir='/proc/self/fd/' + str(parent)))
                stage = tmp.fileno()
            digest = self._digest(side, parts, version, srcfd, stage)
            fd = stage if stage is not None else srcfd
            os.lseek(fd, 0, os.SEEK_SET)
            self._unused('Net', target)
            self._run(['copyto', '--copy-links', '--no-traverse', '--ignore-existing',
                       '--immutable', '--no-update-modtime', '--', '/proc/self/fd/' + str(fd),
                       self._path(target)], fds=(fd,), timeout=3600)
            return digest

    def _remove(self, side, parts, version):
        self._confirm(side, parts, version)
        if self._remote(side):
            self._run(['deletefile', '--', self._path(parts)])
        else:
            with self._directory(side, parts[:-1]) as (fd, _):
                if _st_version(os.stat(parts[-1], dir_fd=fd, follow_symlinks=False)) != version:
                    raise StoreError(_ST_STALE)
                self._live()
                os.unlink(parts[-1], dir_fd=fd)

    def _transfer(self, side, parts, dest, target, move):
        version = self._selected(side, parts)
        self._unused(dest, target)
        with self._file(side, parts, version) as source:
            if self._remote(dest):
                expected = self._to_remote(side, parts, version, source, target)
            else:
                expected = self._to_local(side, parts, version, source, dest, target)
            # Verify via a separate open, including a fresh download for a NAS.
            result = self._info(dest, target)
            if result[0] != version[0]:
                raise StoreError(_ST_VERIFY)
            with self._file(dest, target, result) as check:
                if self._digest(dest, target, result, check) != expected:
                    raise StoreError(_ST_VERIFY)
            if move:
                # Remote timestamps can be coarse. Check the source bytes again
                # before any destructive operation, even for an SMB rename.
                if self._digest(side, parts, version, source) != expected:
                    raise StoreError(_ST_STALE)
                self._confirm(dest, target, result)
                self._remove(side, parts, version)
        return version[0]

    @_st_operation
    def copy(self, side, parts, dest_side, dest_parts, move=False):
        if type(move) is not bool:
            raise StoreError(_ST_BAD)
        parts = _st_parts(parts, True)
        target = _st_parts(_st_parts(dest_parts) + (parts[-1],), True)
        return self._transfer(side, parts, dest_side, target, move)

    @_st_operation
    def rename(self, side, parts, name):
        parts = _st_parts(parts, True)
        target = _st_parts(parts[:-1] + (_st_name(name),), True)
        if self._remote(side):
            return self._transfer(side, parts, side, target, True)
        version = self._selected(side, parts)
        self._unused(side, target)
        with self._directory(side, parts[:-1]) as (fd, _):
            if _st_version(os.stat(parts[-1], dir_fd=fd, follow_symlinks=False)) != version:
                raise StoreError(_ST_STALE)
            self._live()
            _st_publish(fd, parts[-1], fd, name)
            os.fsync(fd)
        return version[0]

    @_st_operation
    def delete(self, side, parts):
        parts = _st_parts(parts, True)
        self._remove(side, parts, self._selected(side, parts))
