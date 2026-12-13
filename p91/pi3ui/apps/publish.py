"""Single explicit read-only SMB lease. Executed by the TFT, never at boot."""
import contextlib
import ctypes
import fcntl
import ipaddress
import os
import pwd
import re
import resource
import shutil
import secrets
import select
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time

COMMON = '/var/lib/pi3media/common'
ACCOUNT = 'pi3media'
SYSTEM = ('/usr/sbin/smbd', '/usr/bin/smbpasswd', '/usr/bin/testparm')
PREFIX = '/opt/pi3ui/share-v084'
BIN = SYSTEM
PRIVATE = tuple(map(ipaddress.IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))
ENV = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C', 'HOME': '/'}
LEASE = 600
stopping = False


class Refuse(Exception):
    """Only locally written messages are suitable for the public error packet."""


def stop(*_):
    global stopping
    stopping = True


def closed(ipc, delay=0):
    # No remote command channel. Readability, EOF and errors all revoke the lease.
    if stopping:
        return True
    poll = select.poll()
    poll.register(ipc, select.POLLIN | select.POLLHUP | select.POLLERR)
    return bool(poll.poll(int(delay * 1000))) or stopping


def message(lines, error=False):
    assert 1 <= len(lines) <= 5 and all(0 < len(line) <= 43 and line.isprintable() for line in lines)
    rows = ['H 0 -1 0 0 %d' % error]
    rows.extend('text\t\t' + line for line in lines)
    rows.append('button\tstopshare\tDừng chia sẻ')
    return '\n'.join(rows).encode('utf8')


def require_tools():
    global BIN
    if os.geteuid() or not hasattr(os, 'unshare') or not hasattr(os, 'CLONE_NEWNS'):
        raise Refuse('Pi thiếu quyền cô lập thư mục.')
    BIN = SYSTEM
    ENV.pop('LD_LIBRARY_PATH', None)
    if not all(os.access(path, os.X_OK) for path in SYSTEM):
        lib = PREFIX + '/usr/lib/arm-linux-gnueabihf'
        for sub in ('/opt', '/opt/pi3ui', PREFIX, PREFIX + '/usr', PREFIX + '/usr/bin',
                    PREFIX + '/usr/sbin', PREFIX + '/usr/lib', lib, lib + '/samba'):
            try:
                sb = os.stat(sub, follow_symlinks=False)
            except OSError:
                raise Refuse('Cần cài đủ bộ Samba trên Pi.') from None
            if not stat.S_ISDIR(sb.st_mode) or sb.st_uid or sb.st_mode & 0o022:
                raise Refuse('Không xác minh được bộ Samba.')
        BIN = tuple(PREFIX + path for path in SYSTEM)
        ENV['LD_LIBRARY_PATH'] = lib + ':' + lib + '/samba'
    for path in BIN:
        if not os.access(path, os.X_OK):
            raise Refuse('Cần cài đủ bộ Samba trên Pi.')
        sb = os.stat(path, follow_symlinks=False)
        if not stat.S_ISREG(sb.st_mode) or sb.st_uid or sb.st_mode & 0o022:
            raise Refuse('Không xác minh được bộ Samba.')
    try:
        user = pwd.getpwnam(ACCOUNT)
    except KeyError:
        raise Refuse('Chưa có tài khoản pi3media.') from None
    if user.pw_uid == 0 or user.pw_gid == 0:
        raise Refuse('Không thể dùng tài khoản quản trị.')
    return user


def allowed(ip, mask):
    addr = ipaddress.IPv4Interface(ip + '/' + mask)
    net = addr.network
    return (net.prefixlen <= 30 and addr.ip not in (net.network_address, net.broadcast_address)
            and any(net.subnet_of(block) for block in PRIVATE))


def interface():
    # Read kernel properties only. Prefer a running cable over Wi-Fi.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        names = [name for _, name in socket.if_nameindex()
                 if re.fullmatch(r'(?:eth[0-9]+|en[a-z0-9]+|wlan[0-9]+|wl[a-z0-9]+)', name)]
        for name in sorted(names, key=lambda s: (s.startswith('w'), s)):
            if not os.path.exists('/sys/class/net/' + name + '/device'):
                continue
            req = struct.pack('256s', name.encode('ascii'))
            try:
                flags = struct.unpack_from('H', fcntl.ioctl(sock, 0x8913, req), 16)[0]
                if flags & 0x43 != 0x43 or flags & 0x18:  # UP, BROADCAST, RUNNING
                    continue
                ip, mask = (socket.inet_ntoa(fcntl.ioctl(sock, op, req)[20:24])
                            for op in (0x8915, 0x891b))
                if allowed(ip, mask):
                    return name, ip, mask
            except (OSError, ValueError):
                continue
    raise Refuse('Cần LAN hoặc Wi-Fi có IPv4 riêng.')


def mounts():
    def decode(value):
        return re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1], 8)), value)
    with open('/proc/self/mountinfo', encoding='utf8', errors='surrogateescape') as f:
        for line in f:
            left, sep, right = line.partition(' - ')
            a, b = left.split(), right.split()
            if not sep or len(a) < 6 or len(b) < 3:
                raise Refuse('Không đọc được bảng ổ đĩa.')
            yield int(a[0]), decode(a[4]), a[3], b[0], decode(b[1])


def usb(source):
    if not re.fullmatch(r'/dev/sd[a-z]+[0-9]*', source):
        return False
    try:
        s = os.stat(source, follow_symlinks=False)
    except OSError:
        return False
    location = '/sys/dev/block/%d:%d' % (os.major(s.st_rdev), os.minor(s.st_rdev))
    return stat.S_ISBLK(s.st_mode) and bool(re.search(r'/usb[0-9]+/', os.path.realpath(location)))


def choose(side, records):
    if side == 'pi':
        return COMMON, None
    if side != 'usb':
        raise Refuse('Nguồn chia sẻ không hợp lệ.')
    detected = [(path, mid) for mid, path, root, fs, source in records
                if root == '/' and (path in ('/media', '/mnt') or path.startswith(('/media/', '/mnt/')))
                and fs in ('vfat', 'exfat', 'ntfs', 'ntfs3', 'fuseblk', 'ext2', 'ext3', 'ext4',
                           'xfs', 'btrfs', 'udf', 'iso9660') and usb(source)]
    if len(detected) != 1:
        raise Refuse('Hãy gắn đúng một phân vùng USB.')
    return detected[0]


def mount_id(fd):
    with open('/proc/self/fdinfo/%d' % fd, encoding='ascii') as info:
        for line in info:
            if line.startswith('mnt_id:'):
                return int(line.split()[1])
    raise Refuse('Không xác minh được ổ đĩa.')


@contextlib.contextmanager
def opened(path, mid, user):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open('/', flags)
    try:
        for component in path[1:].split('/'):
            if component in ('', '.', '..'):
                raise Refuse('Thư mục không hợp lệ.')
            private = mid is None and component == 'common'
            prior = mount_id(fd) if private else None
            child = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = child
            if private and mount_id(fd) != prior:
                raise Refuse('Thư mục Chung đã bị gắn đè.')
        sb = os.fstat(fd)
        if mid is not None and mount_id(fd) != mid:
            raise Refuse('Ổ USB đã thay đổi.')
        if mid is None and sb.st_uid not in (0, user.pw_uid):
            raise Refuse('Thư mục Chung không hợp lệ.')
        rights = sb.st_mode >> (6 if sb.st_uid == user.pw_uid else 3 if sb.st_gid == user.pw_gid else 0)
        if rights & 5 != 5:
            raise Refuse('pi3media thiếu quyền đọc nguồn.')
        yield fd
    finally:
        os.close(fd)


@contextlib.contextmanager
def pinned(fd, dest):
    # Do not clone nested mounts. Source path never enters smb.conf, even when
    # the USB volume label includes line breaks, '%' or Samba substitutions.
    before = os.stat('/proc/self/ns/mnt').st_ino
    os.unshare(os.CLONE_NEWNS)
    if os.stat('/proc/self/ns/mnt').st_ino == before:
        raise Refuse('Không cô lập được thư mục.')
    libc = ctypes.CDLL(None, use_errno=True)
    def mount(src, target, flags):
        if libc.mount(src, target, None, ctypes.c_ulong(flags), None):
            raise Refuse('Không gắn được thư mục chỉ đọc.')
    mount(None, b'/', 0x40000 | 0x4000)  # MS_PRIVATE | MS_REC
    target = os.fsencode(dest)
    mount(os.fsencode('/proc/self/fd/%d' % fd), target, 4096)  # MS_BIND
    try:
        mount(None, target, 4096 | 32 | 15)  # BIND REMOUNT RDONLY NOSUID NODEV NOEXEC
        if not os.statvfs(dest).f_flag & os.ST_RDONLY:
            raise Refuse('Chưa bảo đảm chế độ chỉ đọc.')
        yield
    finally:
        if libc.umount2(target, 2):  # MNT_DETACH, in the private namespace only
            raise Refuse('Không tháo được nguồn riêng.')


def configuration(work, ip, mask):
    if not allowed(ip, mask) or not re.fullmatch('/run/pi3-pub-[a-z0-9_]+', work):
        raise Refuse('Cấu hình chia sẻ không hợp lệ.')
    net = ipaddress.IPv4Interface(ip + '/' + mask).network
    return f"""[global]
server role = standalone server
security = user
interfaces = {ip}
bind interfaces only = yes
hosts allow = {net.network_address}/{net.netmask}
hosts deny = ALL
smb ports = 445
disable netbios = yes
server multi channel support = no
server min protocol = SMB2_02
server max protocol = SMB3
server signing = mandatory
map to guest = Never
restrict anonymous = 2
null passwords = no
unix password sync = no
pam password change = no
obey pam restrictions = no
usershare max shares = 0
load printers = no
printcap name = /dev/null
disable spoolss = yes
log level = 0
log file = /dev/null
pid directory = {work}/pid
lock directory = {work}/lock
state directory = {work}/state
cache directory = {work}/cache
private dir = {work}/private
ncalrpc dir = {work}/rpc
passdb backend = tdbsam:{work}/private/passdb.tdb
[Pi]
path = {work}/files
read only = yes
guest ok = no
valid users = {ACCOUNT}
follow symlinks = no
wide links = no
veto files = /.*/
hide unreadable = yes
max connections = 1
"""


@contextlib.contextmanager
def workspace():
    work = tempfile.mkdtemp(prefix='pi3-pub-', dir='/run')
    try:
        yield work
    finally:
        # Never descend into the export, even if the private unmount failed.
        target = work + '/files'
        if os.path.isdir(target) and not os.path.islink(target):
            try:
                os.rmdir(target)
            except OSError:
                for name in os.listdir(work):
                    if name == 'files':
                        continue
                    path = os.path.join(work, name)
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path)
                    else:
                        os.unlink(path)
                raise Refuse('Không tháo được nguồn riêng.') from None
        shutil.rmtree(work)


def setup(work, ip, mask, password):
    for d in ('pid', 'lock', 'state', 'cache', 'private', 'rpc', 'files'):
        os.mkdir(os.path.join(work, d), 0o700)
    # Allow traversal to /files, not directory listing or access to secrets.
    os.chmod(work, 0o711)
    conf = os.path.join(work, 'smb.conf')
    with open(conf, 'x', encoding='ascii') as f:
        f.write(configuration(work, ip, mask))
    opts = dict(stdout=subprocess.DEVNULL, env=ENV, timeout=3, cwd=work)
    test = subprocess.run([BIN[2], '-s', conf], stdin=subprocess.DEVNULL,
                          stderr=subprocess.PIPE, **opts)
    if test.returncode or any(bad in test.stderr.lower() for bad in
                              (b'unknown parameter', b'ignoring', b'invalid', b'error loading')):
        raise Refuse('Bản Samba chưa hỗ trợ cấu hình này.')
    # Local account in the isolated passdb only. Password is not an argument,
    # environment variable, configuration directive or diagnostic message.
    result = subprocess.run([BIN[1], '-c', conf, '-s', '-a', ACCOUNT],
                            input=(password + '\n').encode() * 2, stderr=subprocess.DEVNULL, **opts)
    if result.returncode or not os.path.isfile(work + '/private/passdb.tdb'):
        raise Refuse('Không tạo được tài khoản tạm.')
    return conf


def listeners(pid):
    # Verify kernel-owned listener inodes of this exact foreground process,
    # without connecting to anything or trusting an unrelated Samba daemon.
    base = '/proc/%d/fd' % pid
    held = set()
    for fd in os.listdir(base):
        try:
            target = os.readlink(base + '/' + fd)
        except FileNotFoundError:
            continue
        if target.startswith('socket:['):
            held.add(target[8:-1])
    found = set()
    for table in ('tcp', 'tcp6'):
        name = '/proc/net/' + table
        if table == 'tcp6' and not os.path.exists(name):
            continue
        with open(name, encoding='ascii') as f:
            next(f)
            for line in f:
                row = line.split()
                if row[3] != '0A':
                    break  # Linux lists listeners before established connections
                if row[9] in held:
                    found.add(row[1])
    return found


def die_with_parent():
    parent = os.getppid()
    libc = ctypes.CDLL(None)
    if parent == 1 or libc.prctl(1, signal.SIGTERM, 0, 0, 0) or os.getppid() != parent:
        os._exit(1)


@contextlib.contextmanager
def server(conf):
    p = subprocess.Popen([BIN[0], '--foreground', '--no-process-group', '--configfile=' + conf],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         cwd=os.path.dirname(conf), env=ENV, start_new_session=True,
                         preexec_fn=die_with_parent)
    try:
        yield p
    finally:
        # Own session: include worker processes, never target a system smbd.
        with contextlib.suppress(ProcessLookupError):
            os.killpg(p.pid, signal.SIGTERM)
        with contextlib.suppress(subprocess.TimeoutExpired):
            p.wait(timeout=.55)
        with contextlib.suppress(ProcessLookupError):
            os.killpg(p.pid, signal.SIGKILL)
        p.wait(timeout=.5)


def serve(ipc, side, conf, identity, password):
    _, ip, _ = identity
    expected = {socket.inet_aton(ip)[::-1].hex().upper() + ':01BD'}
    start = time.monotonic()
    announced = False
    with server(conf) as p:
        while not closed(ipc, .40 if announced else .075):
            now = time.monotonic()
            if now >= start + LEASE - 1.5:
                return
            if p.poll() is not None or interface() != identity:
                raise Refuse('Đã dừng do thay đổi kết nối.')
            observed = listeners(p.pid)
            if observed != expected:
                if not observed and not announced and now < start + 4:
                    continue
                raise Refuse('Samba không mở đúng địa chỉ.')
            if not announced:
                ipc.send(message(['Chỉ đọc · ' + ('USB' if side == 'usb' else 'Chung') + ' · tối đa 10 phút',
                                  r'\\' + ip + r'\Pi', 'Tài khoản: ' + ACCOUNT,
                                  'Mật khẩu: ' + password, 'Dừng trước khi rút USB.']))
                announced = True


def publish(ipc, side):
    if closed(ipc):
        return
    user = require_tools()
    source, mid = choose(side, mounts())
    route = interface()
    _, ip, mask = route
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((ip, 445))
        except OSError:
            raise Refuse('Cổng SMB đang bận hoặc bị chặn.') from None
    password = ''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789') for _ in range(18))
    with opened(source, mid, user) as fd, workspace() as work:
        conf = setup(work, ip, mask, password)
        if closed(ipc) or interface() != route:
            return
        with pinned(fd, work + '/files'):
            if not closed(ipc) and interface() == route:
                serve(ipc, side, conf, route, password)


def main(argv):
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.umask(0o077)
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, stop)
    with socket.socket(fileno=0) as ipc:
        if ipc.family != socket.AF_UNIX or ipc.type != socket.SOCK_SEQPACKET:
            return
        ipc.setblocking(False)
        try:
            if len(argv) != 1 or argv[0] not in ('pi', 'usb'):
                raise Refuse('Nguồn chia sẻ không hợp lệ.')
            publish(ipc, argv[0])
        except Exception as exc:
            if not closed(ipc):
                reason = str(exc) if isinstance(exc, Refuse) else 'Không thể bật chia sẻ an toàn.'
                with contextlib.suppress(OSError):
                    ipc.send(message([reason], True))
                    until = time.monotonic() + LEASE
                    while time.monotonic() < until and not closed(ipc, .25):
                        pass


if __name__ == '__main__':
    main(sys.argv[1:])
