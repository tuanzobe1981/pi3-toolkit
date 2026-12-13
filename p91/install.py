#!/usr/bin/python3
"""Pinned in-place upgrade of the known Trixie armhf Pi from 08.3 to 09.1.

Run only from the externally verified release. No import or execution of
staged helpers and no writes to network, boot, AI credentials or user files.
"""
import argparse
import fcntl
import grp
import hashlib
import json
import os
from pathlib import Path
import platform
import pwd
import re
import signal
import ssl
import stat
import struct
import subprocess
import sys
import tempfile
import time

SOURCE = Path(__file__).resolve().parent
ROOT = 0
APP = Path('/opt/pi3ui/pi-ui')
CORE = Path('/opt/pi3ai/core.py')
PROGRAM = Path('/opt/pi-connect/current')
ETC = Path('/etc/pi-connect')
NET = Path('/var/lib/pi-connect-net')
DATA = Path('/var/lib/pi-connect')
BACKUPS = Path('/var/backups/pi3ui')
UI, AI, LIGHT = 'pi3ui.service', 'pi3ai.service', 'pi3ui-backlight.service'
UNIT = UI
SERVICE = 'pi-connect.service'
UNIT_FILE = Path('/etc/systemd/system') / SERVICE
SYSTEMCTL = '/usr/bin/systemctl'
JOURNALCTL = '/usr/bin/journalctl'
OPENSSL = '/usr/bin/openssl'
NATIVE = 'pi3ui/bin/pi-ui-native'
CONTEXT = 'pi3ui/ai/core.py'
V083 = '428ecba8b40e6d136a6d56099d8c5f5fefe73be86a3be7dad86e59bc3a9ec787'
OLD_CORE = 'a049efe0e7cccb669da96e18ee4096509f0c9bbfdd0553d26279c14e96f3d232'
NEW_CORE = '5fba4c118c2903e65a9f6136a78835a5c30b777cff8860d8b53244b72f5cefd9'
CAL = '4f8b7311732b5d4c5278a9a973fb416ad35c9089701197b8ffaa112ce957a34c'
AI_PINS = {
    'service.py': '8629e3a8ddfe5995a25994e3fc408ab9c043af9aefa8e3c3105bab1c8b2c96d1',
    'provider.py': '6fba84257320ba834b26b7597975792d33dedce5dab7aee3916ea3a9d0835bef',
    'skills.py': '727f94b20e5b42b6bb3fe8a630355e9887615f0af6cdd174ea3916fb2c77d10e',
    AI: 'e2e6c257cb4779906fd286115c4d4a9d0a806307ef4f7bebfa727fb9cc24c57a',
}
HASH = re.compile('[a-f0-9]{64}')
FILES = {'server.py', 'observe.py', 'pi3ui/apps/storage.py', 'pi3ui/field/cable.py',
         'pi3ui/field/camera.py', 'pi3ui/ai/provider.py'}
MODULES = '__init__ aoa api assistant broker fieldnet files hardware paper serial state tft video'
FILES.update('connect/' + name + '.py' for name in MODULES.split())
GUARDED = ('NetworkManager.service', 'erp-ssh-linux-tunnel.service', 'pi3net.service',
           'pi3ui-wifi.service', 'pi3field.service', 'pi3media.service')
# Original target and systemd checks retained inline from pi3ui/tools/update-pi04.py.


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
        require(stat.S_ISDIR(s.st_mode) and s.st_uid == ROOT and not s.st_mode & 0o022,
                'Unsafe system directory ' + str(d))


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
    fd, tmp = tempfile.mkstemp(prefix='.pi09-', dir=path.parent)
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


def active(s):
    return s.get('ActiveState') == 'active' and s.get('SubState') == 'running' and bool(
        re.fullmatch(r'[a-f0-9]{32}', s.get('InvocationID', '')) and
        re.fullmatch(r'[1-9][0-9]*', s.get('MainPID', '')))


def executable(s):
    try:
        return APP.samefile('/proc/' + s['MainPID'] + '/exe')
    except OSError:
        return False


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


def read(path, mode=None, stage=False):
    require(path.resolve(strict=True) == path, 'Linked path refused: ' + path.name)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        st = os.fstat(fd)
        owners = {ROOT, int(os.environ.get('SUDO_UID', 0))} if stage else {ROOT}
        require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_uid in owners
                and not st.st_mode & 0o6022 and st.st_size <= 64*1024**2,
                'Unsafe file: ' + path.name)
        if mode is not None:
            require(stat.S_IMODE(st.st_mode) == mode, 'Wrong permissions: ' + path.name)
        data = f.read(st.st_size+1)
        require(len(data) == st.st_size, 'File changed: ' + path.name)
        return data


def stage(manifest, ui):
    listing = read(SOURCE / 'SHA256SUMS', stage=True)
    require(digest(listing) == manifest, 'Invalid source manifest pin')
    seen, package = set(), {}
    wanted = FILES | {CONTEXT, SERVICE}
    for line in listing.decode('utf-8').splitlines():
        pin, sep, key = line.partition('  ')
        require(sep and HASH.fullmatch(pin) and key not in seen
                and key not in ('SHA256SUMS', NATIVE) and key.isprintable() and '\\' not in key
                and all(p not in ('', '.', '..') for p in key.split('/')), 'Invalid manifest')
        seen.add(key)
        raw = read(SOURCE / key, stage=True)
        require(digest(raw) == pin, 'Modified release file: ' + key)
        if key in wanted:
            require(raw, 'Empty release component')
            if key.endswith('.py'):
                compile(raw, key, 'exec')
            package[key] = raw
    require(set(package) == wanted and {'install.py','pi3ui/SHA256SUMS'} <= seen,
            'Incomplete release')
    native = read(SOURCE / NATIVE, stage=True)
    require(digest(native) == ui, 'Unexpected native UI SHA-256')
    armhf(native)
    offset = native.find(b'PI3UI-V091-CONNECT\0')
    require(offset > 0 and not re.match(rb'[A-Za-z0-9_-]',native[offset-1:offset])
            and b'first home frame sent' in native and b'PI3UI-V090-CONNECT\0' not in native
            and b'PI3UI-V083-AI\0' not in native and b'PI3UI-V084-AI\0' not in native,
            'Unexpected native UI version')
    require(digest(package[CONTEXT]) == NEW_CORE, 'Unexpected AI revision')
    package[NATIVE] = native
    return package


def operation(*args):
    run(SYSTEMCTL, *args, timeout=50)


def ready(unit):
    s = state(unit)
    require(active(s) and s.get('NRestarts') == '0' and s.get('NeedDaemonReload') == 'no'
            and s.get('FragmentPath') == str(UNIT_FILE.parent / unit),
            'Service not healthy or unexpected definition: ' + unit)
    if unit == UI:
        require(executable(s), 'Unexpected running UI')
    if unit == SERVICE:
        require(not s.get('DropInPaths') and s.get('UnitFileState') == 'enabled',
                'Unexpected Pi Connect definition')
    return s['InvocationID']


def protected():
    result = {}
    for unit in GUARDED:
        s = state(unit)
        require(s.get('ActiveState') == 'active' and s.get('InvocationID'),
                'Required service inactive: ' + unit)
        result[unit] = s['InvocationID'], s.get('NRestarts'), s.get('UnitFileState')
    result['settings'] = digest(read(Path('/etc/default/pi3ui')))
    require(result['settings'] == CAL, 'TFT calibration differs from 08.3')
    result['preferences'] = digest(read(Path('/var/lib/pi3ui/preferences')))
    return result


def preflight():
    account()
    # Only the compiled UI and AI context are replaced. All other services
    # remain in their current invocation, including the maintenance tunnel.
    before = protected()
    for name in (UI, AI, LIGHT):
        before[name] = ready(name)
    for name, pin in AI_PINS.items():
        path = (UNIT_FILE.parent if name == AI else CORE.parent)/name
        require(digest(read(path)) == pin, 'Unexpected AI component: ' + name)
    require(not state(AI).get('DropInPaths'), 'Unexpected AI unit override')
    dropin = UNIT_FILE.parent/'pi3ui.service.d/10-tft-backlight.conf'
    require(str(dropin) in state(UI).get('DropInPaths','').split()
            and digest(read(dropin)) == '8134dfed9f41be18869123aaa7616dd886a3050c90d5e438c45e7f9fffe3a18b',
            'Unexpected TFT backlight dependency')
    require(Path('/run/pi3ui-boot-ready').is_file(), 'Wait for the boot sequence')
    for p in ('/run/pi3media/photo','/run/pi3media/pc','/run/pi3ui-wifi/request',
              '/run/pi3ui-wifi/qr.pbm'):
        require(not os.path.lexists(p), 'Finish the existing session before upgrading')
    return before


def owned(path, owner, mode, create=False, group=None):
    if not os.path.lexists(path):
        if not create:
            return
        path.mkdir(mode=mode)
        path.chmod(mode)
        if owner != ROOT:
            os.chown(path, owner, group)
        sync_dir(path.parent)
    st = path.lstat()
    require(stat.S_ISDIR(st.st_mode) and st.st_uid == owner
            and stat.S_IMODE(st.st_mode) == mode and (group is None or st.st_gid == group),
            'Unexpected directory owner/mode: ' + str(path))


def layout(create=False):
    user = pwd.getpwnam('pi3media')
    owned(ETC, ROOT, 0o755, create)
    owned(NET, ROOT, 0o700, create)
    owned(DATA, user.pw_uid, 0o700, create, user.pw_gid)
    owned(PROGRAM.parent, ROOT, 0o755, create)


def identity(create=False):
    crt, key = ETC/'server.crt', ETC/'server.key'
    if not os.path.lexists(crt) and not os.path.lexists(key):
        if not create:
            return
        with tempfile.TemporaryDirectory(dir=ETC) as temp:
            cert, private = Path(temp)/'crt', Path(temp)/'key'
            run(OPENSSL, 'req', '-new', '-x509', '-nodes', '-newkey', 'ec',
                '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-sha256', '-days', '3650',
                '-subj', '/CN=pi-connect.local', '-addext',
                'subjectAltName=DNS:pi-connect.local,DNS:localhost,IP:127.0.0.1',
                '-addext', 'basicConstraints=critical,CA:FALSE',
                '-addext', 'extendedKeyUsage=serverAuth',
                '-keyout', str(private), '-out', str(cert), timeout=35)
            atomic(key, read(private), 0o600)
            try:
                atomic(crt, read(cert), 0o644)
            except BaseException:
                if not os.path.lexists(crt):
                    key.unlink()
                raise
    # Never regenerate or overwrite a previously paired TLS identity.
    read(crt, 0o644)
    read(key, 0o600)
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(crt, key, password=b'')
    run(OPENSSL, 'x509', '-in', str(crt), '-noout', '-checkend', '86400')


def target(key):
    if key == SERVICE:
        return UNIT_FILE
    require(key in FILES, 'Unknown installed program')
    return PROGRAM / key


def preexisting():
    for p in (PROGRAM, UNIT_FILE, UNIT_FILE.parent/(SERVICE+'.d'),
              UNIT_FILE.parent/'multi-user.target.wants'/SERVICE):
        require(not os.path.lexists(p), 'Existing Pi Connect installation: ' + str(p))
    try:
        loaded = run(SYSTEMCTL,'show','--property=LoadState','--value',SERVICE)
    except subprocess.CalledProcessError as exc:
        loaded = exc.stdout.decode().strip()
    require(loaded == 'not-found', 'Existing Pi Connect service')


def hashes(package):
    return {name: digest(raw) for name, raw in package.items()}


def recover(folder):
    require(folder.parent == BACKUPS and re.fullmatch(r'v091-[a-zA-Z0-9_-]+', folder.name),
            'Invalid backup path')
    directory(folder)
    require(stat.S_IMODE(folder.stat().st_mode) == 0o700, 'Backup must be private')
    old_ui, old_ai = read(folder/'pi-ui',0o600), read(folder/'core.py',0o600)
    after = json.loads(read(folder/'manifest.json',0o600))
    require(digest(old_ui) == V083 and digest(old_ai) == OLD_CORE and
            isinstance(after, dict) and set(after) == FILES | {NATIVE,CONTEXT,SERVICE}
            and all(isinstance(x,str) and HASH.fullmatch(x) for x in after.values())
            and after[CONTEXT] == NEW_CORE, 'Backup verification failed')
    return old_ui, old_ai, after


def backup(previous, after):
    folder = Path(tempfile.mkdtemp(prefix='v091-', dir=BACKUPS))
    atomic(folder/'pi-ui',previous[0],0o600)
    atomic(folder/'core.py',previous[1],0o600)
    atomic(folder/'manifest.json',json.dumps(after,sort_keys=True).encode(),0o600)
    sync_dir(BACKUPS)
    require(recover(folder) == (*previous,after), 'Backup read-back failed')
    print('BACKUP=' + str(folder), flush=True)
    return folder


def status_socket(path, uid):
    try:
        s = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISSOCK(s.st_mode) and s.st_uid == uid and stat.S_IMODE(s.st_mode) == 0o600


def restart_ai():
    operation('restart',AI)
    for _ in range(30):
        time.sleep(.45)
        if status_socket(Path('/run/pi3ai/control.sock'), pwd.getpwnam('pi3ai').pw_uid):
            return ready(AI)
    raise Refused('AI did not become ready')


def connect_ready():
    for _ in range(34):
        time.sleep(.45)
        current = ready(SERVICE)
        if status_socket(Path('/run/pi-connect/tft.sock'), ROOT):
            log = run(JOURNALCTL, '--quiet', '--no-pager','-b','-o','cat',
                      '_SYSTEMD_UNIT='+SERVICE, '_SYSTEMD_INVOCATION_ID='+current)
            if 'Pi Connect ready' in log:
                return current
    raise Refused('Pi Connect failed to signal readiness')


def main_files():
    return read(APP,0o755), read(CORE,0o644)


def deploy(package):
    layout(True)
    identity(True)
    owned(PROGRAM, ROOT, 0o755, True)
    for key in sorted(FILES):
        p = target(key)
        parent = PROGRAM
        for component in Path(key).parts[:-1]:
            parent /= component
            owned(parent,ROOT,0o755,True)
        require(not os.path.lexists(p), 'Unexpected program file')
        atomic(p,package[key],0o644)
    require(not os.path.lexists(UNIT_FILE),'Unit already exists')
    atomic(UNIT_FILE,package[SERVICE],0o644)
    operation('daemon-reload')
    definition = state(SERVICE)
    require(definition.get('FragmentPath') == str(UNIT_FILE)
            and not definition.get('DropInPaths') and definition.get('LoadState') == 'loaded',
            'Service definition mismatch')
    operation('enable','--now',SERVICE)
    core_id = connect_ready()
    atomic(CORE,package[CONTEXT],0o644)
    ai_id = restart_ai()
    old_id = ready(UI)
    atomic(APP,package[NATIVE],0o755)
    ui_id = restart_ui(old_id)
    ready(LIGHT)
    require(ui_id == ready(UI) and ready(AI) == ai_id and ready(SERVICE) == core_id,
            'Unexpected service restart')
    require(main_files() == (package[NATIVE],package[CONTEXT]), 'UI/AI changed')
    for key in FILES | {SERVICE}:
        require(read(target(key),0o644) == package[key], 'Program changed: ' + key)



def undo_service():
    if os.path.lexists(UNIT_FILE):
        try:
            s = state(SERVICE)
        except subprocess.CalledProcessError as exc:
            # The install may have failed before the first daemon-reload.
            require(b'LoadState=not-found' in exc.stdout.splitlines(), 'Unknown service state')
            s = {'LoadState':'not-found'}
        if s.get('LoadState') != 'not-found':
            require(s.get('FragmentPath') == str(UNIT_FILE) and not s.get('DropInPaths'),
                    'Unrecognized Pi Connect service')
            operation('stop',SERVICE)
        link = UNIT_FILE.parent/'multi-user.target.wants'/SERVICE
        if os.path.lexists(link):
            require(link.is_symlink() and link.resolve(strict=True) == UNIT_FILE,
                    'Unexpected service enable link')
            operation('disable',SERVICE)
        UNIT_FILE.unlink()
        sync_dir(UNIT_FILE.parent)
        operation('daemon-reload')
    # Never recurse over or delete an unlisted file. Keep private state and TLS
    # so the same phone identity can be used after an intentional reinstall.
    if os.path.lexists(PROGRAM):
        for name in sorted(FILES):
            target(name).unlink(missing_ok=True)
        dirs = {parent for name in FILES for parent in (PROGRAM/name).parents
                if parent.is_relative_to(PROGRAM)}
        for folder in sorted(dirs,key=lambda p:len(p.parts),reverse=True):
            if os.path.lexists(folder):
                folder.rmdir()
        sync_dir(PROGRAM.parent)


def rollback(folder):
    old_ui, old_ai, after = recover(folder)
    current_ui, current_ai = main_files()
    require(current_ui == old_ui or digest(current_ui) == after[NATIVE], 'UI changed after backup')
    require(current_ai == old_ai or digest(current_ai) == after[CONTEXT], 'AI changed after backup')
    if os.path.lexists(PROGRAM):
        directory(PROGRAM)
    for key in FILES | {SERVICE}:
        p = target(key)
        if os.path.lexists(p):
            directory(p.parent)
            require(digest(read(p,0o644)) == after[key], 'Installed component changed: ' + key)
    # Complete remaining independent repairs even if the service manager
    # rejects one operation. Running the same rollback again is supported.
    failures = []
    try:
        undo_service()
    except Exception as exc:
        failures.append('connection service: '+str(exc))
    for name, path, current, old, mode in ((AI,CORE,current_ai,old_ai,0o644),
                                          (UI,APP,current_ui,old_ui,0o755)):
        try:
            if current != old:
                atomic(path,old,mode)
            else:
                try:
                    ready(name)
                    if name == UI:
                        ready(LIGHT)
                    continue
                except Refused:
                    pass
            for unit in ((UI,LIGHT) if name == UI else (AI,)):
                s = state(unit)
                if s.get('ActiveState') == 'failed' or s.get('NRestarts','0') != '0':
                    operation('reset-failed',unit)
            if name == UI:
                restart_ui(state(UI).get('InvocationID'))
                ready(LIGHT)
            else:
                restart_ai()
            ready(name)
        except Exception as exc:
            failures.append(name+': '+str(exc))
    require(not failures, 'Incomplete rollback: '+' | '.join(failures))
    require(main_files() == (old_ui,old_ai), 'Restore read-back failed')
    print('RESTORED 08.3')


def upgrade(action, manifest, ui):
    require(action in ('plan','apply'), 'Wrong action')
    package = stage(manifest, ui)
    layout()
    identity()
    preexisting()
    previous = main_files()
    require(digest(previous[0]) == V083 and digest(previous[1]) == OLD_CORE,
            'Expected the pinned 08.3 UI and AI context')
    before = preflight()
    if action == 'plan':
        print('PLAN 09.1')
        return
    folder = backup(previous, hashes(package))
    require(main_files() == previous and preflight() == before, 'Baseline changed during backup')
    preexisting()
    try:
        deploy(package)
        current = protected()
        require(current == {k:v for k,v in before.items() if k not in (UI,AI,LIGHT)},
                'Unexpected service/configuration change')
    except (Exception,KeyboardInterrupt) as exc:
        try:
            rollback(folder)
        except (Exception,KeyboardInterrupt) as err:
            raise Refused(f'Failed update ({exc}). Check {folder} and retry rollback: {err}') from err
        raise Refused('08.3 restored after failed installation: ' + str(exc)) from exc
    print('VERIFIED 09.1')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ('plan','apply'):
        cmd = commands.add_parser(action)
        cmd.add_argument('--manifest', required=True)
        cmd.add_argument('--ui', required=True)
    commands.add_parser('rollback').add_argument('--backup',type=Path,required=True)
    args = parser.parse_args()
    check_pi()
    require(platform.freedesktop_os_release().get('VERSION_CODENAME') == 'trixie',
            'Expected Raspberry Pi OS Trixie')
    for path in (APP.parent,CORE.parent,BACKUPS,PROGRAM.parent.parent,
                 UNIT_FILE.parent,ETC.parent,DATA.parent,NET.parent):
        directory(path)
    os.umask(0o077)
    fd = os.open(APP.parent, os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        def terminate(*_):
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, terminate)
        if args.action == 'rollback':
            rollback(args.backup)
        else:
            upgrade(args.action,args.manifest,args.ui)
    finally:
        os.close(fd)


if __name__ == '__main__':
    try:
        main()
    except (Refused,OSError,ValueError,subprocess.SubprocessError,KeyError,SyntaxError) as exc:
        sys.exit('REFUSED: ' + str(exc))

