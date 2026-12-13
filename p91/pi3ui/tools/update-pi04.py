#!/usr/bin/env python3
"""Common validation and systemd routines imported by update-pi06.py."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import pwd
import grp
import re
import signal
import stat
import struct
import subprocess
import sys
import tempfile
import time

APP = Path('/opt/pi3ui/pi-ui')
SETTINGS = Path('/etc/default/pi3ui')
STAGED = Path(__file__).resolve().parents[1] / 'bin/pi-ui-native'
BACKUPS = Path('/var/backups/pi3ui')
V03 = '695ab2da1145d5aef2851173aa6e669e4e3b9e5c7eb9bf54360cbe8808ae1489'
CAL = '4f8b7311732b5d4c5278a9a973fb416ad35c9089701197b8ffaa112ce957a34c'
OWNER = 0
UNIT = 'pi3ui.service'
SYSTEMCTL = '/usr/bin/systemctl'
JOURNALCTL = '/usr/bin/journalctl'


class Refused(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Refused(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(*args, timeout=10):
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, timeout=timeout, check=True, cwd='/',
                            env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C'})
    return result.stdout.decode('utf-8', 'replace').strip()


def check_pi():
    require(os.geteuid() == 0, 'Use existing administrator rights on the target Pi')
    mid = Path('/etc/machine-id').read_text().strip().lower()
    require(digest(('pi3ui:' + mid).encode())[:16] == '55f0c641ababe2b3', 'Wrong Pi identity')
    model = Path('/proc/device-tree/model').read_text().rstrip('\0\n ')
    require(model == 'Raspberry Pi 3 Model B Plus Rev 1.3', 'Unexpected board')
    require(platform.machine() in ('armv7l', 'armv8l', 'aarch64') and
            struct.calcsize('P') == 4 and sys.byteorder == 'little' and
            run('/usr/bin/dpkg', '--print-architecture') == 'armhf', 'Expected armhf userland')


def directory(path):
    require(path.is_absolute() and path.resolve(strict=True) == path, 'Unexpected directory link')
    for d in [path, *path.parents]:
        s = d.lstat()
        require(stat.S_ISDIR(s.st_mode) and s.st_uid == 0 and not s.st_mode & 0o022,
                'Unsafe system directory ' + str(d))


def read(path, staged=False, executable=False):
    require(path.resolve(strict=True) == path, 'Refusing a file link')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and
                0 < info.st_size <= 32 * 1024 * 1024, 'Invalid file ' + path.name)
        if staged:
            require(info.st_uid in (OWNER, int(os.getenv('SUDO_UID', '0'))) and
                    (not executable or info.st_mode & 0o100) and not info.st_mode & 0o6022, 'Check staged file owner/mode')
        else:
            require(info.st_uid == OWNER and not info.st_mode & 0o022, 'Unsafe system file ' + path.name)
        data = stream.read(info.st_size + 1)
        require(len(data) == info.st_size, 'File changed while reading')
        return data


def armhf(data):
    require(len(data) >= 52 and data[:7] == b'\x7fELF\x01\x01\x01' and
            int.from_bytes(data[16:18], 'little') in (2, 3) and data[18:20] == b'\x28\x00' and
            int.from_bytes(data[36:40], 'little') & 0xff000600 == 0x05000400,
            'Expected a native ARM hard-float EABI5 executable')


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path, data, mode):
    fd, tmp = tempfile.mkstemp(prefix='.pi04-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        require(read(Path(tmp)) == data, 'Temporary file verification failed')
        os.replace(tmp, path)
        sync_dir(path.parent)
    finally:
        Path(tmp).unlink(missing_ok=True)


def state(unit):
    props = 'ActiveState,SubState,MainPID,InvocationID,NRestarts,LoadState,UnitFileState,FragmentPath,DropInPaths,NeedDaemonReload'
    raw = run(SYSTEMCTL, 'show', '--no-pager', '--property=' + props, unit)
    return dict(line.split('=', 1) for line in raw.splitlines() if '=' in line)


MEDIA = 'pi3media.service'
MEDIA_DIR = APP.parent / 'media'
SERVICE = Path('/etc/systemd/system') / MEDIA
WANTED = SERVICE.parent / 'multi-user.target.wants' / MEDIA
RUNTIME = Path('/run/pi3media')
DATA = Path('/var/lib/pi3media')
STAGE = STAGED.parents[1]

MARKER = Path('/run/pi3ui-boot-ready')
WIFI = Path('/run/pi3ui-wifi')
WIFI_NAME = 'pi3ui-wifi.service'
WIFI_DEF = SERVICE.parent / WIFI_NAME
WIFI_DIR = APP.parent / 'wifi'
WIFI_UNIT_SHA = 'c2ba686a56a2e6fd67f6ee3a919122d2e427b058c26bfd45b4d9af7c275cac9a'
PORTAL_SHA = 'ac2e6535629925511c5df036de0ca5531985c60996db130a48eab530dc938811'
OLD_WIFI = {
    'nm_backend.py': 'e14c249821bbedcbdbaf48fa4af348cf21d462d9e7e16de443e6a16bedfa441c',
    'wifi.py': 'c498cd95d46ad50b090b7b00e21a645c883e05811594b40817ffbe5479405f5f',
}
LIGHT = 'pi3ui-backlight.service'
GUARDED = ('NetworkManager.service', 'erp-ssh-linux-tunnel.service',
           'pi3ui-ready.service', 'pi3ui-weather.timer')
HASH = re.compile('[0-9a-f]{64}')


def check_cal():
    require(digest(read(SETTINGS)) == CAL, 'Calibrated UI configuration differs from baseline')


def active(s):
    return s.get('ActiveState') == 'active' and s.get('SubState') == 'running' and bool(
        re.fullmatch(r'[a-f0-9]{32}', s.get('InvocationID', '')) and
        re.fullmatch(r'[1-9][0-9]*', s.get('MainPID', '')))


def executable(s):
    try:
        return APP.samefile('/proc/' + s['MainPID'] + '/exe')
    except OSError:
        return False


def wifi_status():
    if not os.path.lexists(WIFI):
        return b''
    directory(WIFI)
    require(not WIFI.stat().st_mode & 0o077, 'Unexpected Wi-Fi runtime permissions')
    require(not any(os.path.lexists(WIFI / x) for x in ('request', 'qr.pbm')),
            'Wi-Fi setup request or QR session pending')
    try:
        status = read(WIFI / 'status').split(b'\n', 1)[0]
    except FileNotFoundError:
        return b''
    require(status not in (b'ap', b'starting', b'joining', b'scanning'),
            'Wi-Fi setup in progress')
    return status


def account():
    try:
        user = pwd.getpwnam('pi3media')
        group = grp.getgrnam('pi3media')
        grp.getgrnam('audio')
    except KeyError as exc:
        raise Refused('Missing pi3media system account/group or audio group') from exc
    require(user.pw_uid > 0 and user.pw_gid == group.gr_gid != 0 and
            user.pw_shell in ('/usr/sbin/nologin', '/sbin/nologin', '/bin/false', '/usr/bin/false'),
            'Expected a dedicated non-login pi3media account')
    return user.pw_uid


def private(path, uid):
    if os.path.lexists(path):
        s = path.lstat()
        require(stat.S_ISDIR(s.st_mode) and s.st_uid == uid and not s.st_mode & 0o077,
                'Unsafe private path ' + str(path))


def hashes(values):
    return {k: digest(v) for k, v in values.items()}


def restart_ui(was):
    run(SYSTEMCTL, 'restart', UNIT, timeout=35)
    start = time.monotonic()
    identity = sent = None
    while time.monotonic() - start < 30:
        s = state(UNIT)
        require(s.get('NRestarts') == '0', 'UI restarted unexpectedly')
        # Type=simple can expose the launcher before execve. Wait only for the
        # first successful handoff, then require the same process throughout.
        if identity is None and (not active(s) or s.get('InvocationID') == was or not executable(s)):
            require(time.monotonic() - start < 6, 'UI process did not reach the installed executable')
            time.sleep(.15)
            continue
        pair = (s.get('InvocationID'), s.get('MainPID'))
        if identity is None:
            identity = pair
        require(pair == identity and active(s) and executable(s), 'UI process changed during verification')
        log = run(JOURNALCTL, '--quiet', '--no-pager', '-b', '-o', 'cat',
                  '_SYSTEMD_UNIT=' + UNIT, '_SYSTEMD_INVOCATION_ID=' + identity[0])
        require(not any(row.startswith('TFT:') for row in log.splitlines()), 'TFT error reported')
        if sent is None and 'first home frame sent' in log:
            sent = time.monotonic()
        if sent is not None and time.monotonic() - sent >= 6:
            return identity[0]
        time.sleep(.5)
    raise Refused('No stable home frame in new UI invocation')


def media_ready(uid):
    private(RUNTIME, uid)
    for name, kind in (('control.sock', stat.S_ISSOCK), ('state', stat.S_ISREG)):
        try:
            s = (RUNTIME / name).lstat()
        except FileNotFoundError:
            return False
        require(kind(s.st_mode) and stat.S_IMODE(s.st_mode) == 0o600 and s.st_uid == uid,
                'Unexpected media socket or state permissions')
        if name == 'state' and s.st_size <= 0:
            return False
    return True


def check_unit(s):
    require(s.get('FragmentPath') == str(SERVICE) and not s.get('DropInPaths') and
            s.get('LoadState') == 'loaded' and s.get('NeedDaemonReload') == 'no',
            'Unexpected media service definition')


def wait_media(uid, previous=None):
    end = time.monotonic() + 24
    while time.monotonic() < end:
        s = state(MEDIA)
        check_unit(s)
        require(s.get('NRestarts') == '0' and s.get('UnitFileState') == 'enabled',
                'Media service restarted or not enabled')
        if active(s) and media_ready(uid):
            require(previous is None or previous == s['InvocationID'], 'Media invocation changed')
            return s['InvocationID']
        time.sleep(.5)
    raise Refused('No ready media socket/state')


