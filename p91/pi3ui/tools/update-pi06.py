#!/usr/bin/env python3
"""Verified V05 to V06 transaction. Never writes boot, credentials, audio drivers or user files."""
import argparse
import fcntl
import grp
import importlib.util
import json
import os
from pathlib import Path
import pwd
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('pi04', Path(__file__).with_name('update-pi04.py'))
v4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v4)
require, Refused = v4.require, v4.Refused
V05 = '7d955c337ab424425999c1715e4a32da0480470600ba958499b590f3e30418cf'
# Exact V05 release, externally pinned in the field's confirmed deployment.
LIGHT = 'field/pi3ui-backlight.service'
LIGHT_APP = 'field/backlight.py'
LIGHT_DROPIN = '8134dfed9f41be18869123aaa7616dd886a3050c90d5e438c45e7f9fffe3a18b'
OLD = {
    LIGHT: '8b4f752543d54f19414a098a3a6d9c1a805eb15fb31dc2928359276dd3e2fbb7',
    'voice/audio.py': '0b311f4f4e4b614c78fc0cda9391d6d4965e801340bb3c859cdd674e4d86c81a',
    'voice/dsp.py': 'f3b9ce8802b8145ae37881ef62742fba18804c89c662c11eb433ad92bbee1ec9',
    'voice/service.py': '4178bddf57ac1691538633904b5f5d2d16bb8ccb1d6c3d50865277f7a7c28003',
    'voice/xiaozhi.py': 'c8c27fbc978ad2ee250d45f0bbd39844187b1f3e49c38e42e21fd5c5a4c34aa7',
    'voice/pi3voice.service': '277e2bfc2b5f7f70994a9800fe7d1d994fbb7e52294e07876d56945af9e38040',
    'media/pi3media.service': 'cf555ece375a66c06a524b0e8b5486e971292e76b9484989f93fb35097f02310',
    'media/files.py': '66e200f702095883a6698b0f68373e7dc4b08033974359cdd1cee5a6cbfda772',
    'media/upload.py': '89458692927393c8ba98a240a1a26b3769b149d66628ab39f80f8b0894e5ab80',
    'media/catalog.py': '69f45f4ce050b484885d34d084cb7bedd0addfb9b89c628b4a195271b71243b1',
    'media/daemon.py': '2bf328c44068c4456209a4d0dd64b535bbdb278876257d1693635e74dadd1ad0',
    'media/player.py': 'd6c57a0a1b877c809fa841dfce4f9774d8b743005dc86fa76028c5b7ef187ddf',
    'media/video.py': 'daada651ad8e199d14333cb27580e8392eebeb89a485171d6085c60b7e47cc4b',
}
PI = 'pi-ui'
CFG = 'pi3media.env'
VOICE = 'pi3voice.service'
FIELD = 'pi3field.service'
FIELD_FILES = ('field/attendance.py','field/printer_scan.py','field/ipp_printer.py','field/usb_printer.py',
               'field/service.py', 'field/network_check.py', 'field/camera.py',
               'field/computer.py', 'field/jack.py', 'field/cable.py', LIGHT_APP, 'field/' + FIELD)
ALBUM = 'media/album.py'
RETIRED = ('media/player.py', 'media/video.py', 'media/catalog.py')
MEDIA_FILES = ('media/daemon.py', 'media/files.py', 'media/upload.py', 'media/pi3media.service')
VOICE_FILES = tuple(k for k in OLD if k.startswith('voice/'))
V05_KEYS = (PI, CFG, *OLD)
V06_KEYS = (PI, CFG, LIGHT, ALBUM, *FIELD_FILES, *MEDIA_FILES)
ALSA = Path('/proc/asound')
OLD_OUTPUT = b'hw:CARD=MAX98357A,DEV=0'
NEW_OUTPUT = b'plughw:CARD=Headphones,DEV=0'
PREFS = Path('/var/lib/pi3ui/preferences')


def path(key):
    if key == PI:
        return v4.APP
    if key == CFG:
        return v4.SETTINGS.parent / 'pi3media'
    if key.endswith('.service'):
        return v4.SERVICE.parent / Path(key).name
    return v4.APP.parent / key


def link(unit):
    return v4.WANTED.parent / unit


def runtime(unit):
    return v4.RUNTIME.parent / unit.removesuffix('.service')


def ctl(*args):
    v4.run(v4.SYSTEMCTL, *args, timeout=45)


def loaded(unit):
    try:
        return v4.run(v4.SYSTEMCTL, 'show', '--property=LoadState', '--value', unit)
    except subprocess.CalledProcessError as exc:
        return (exc.stdout or b'').decode().strip()


def definition(unit):
    props = v4.state(unit)
    require(props.get('FragmentPath') == str(v4.SERVICE.parent / unit) and
            not props.get('DropInPaths') and props.get('LoadState') == 'loaded' and
            props.get('NeedDaemonReload') == 'no', 'Unexpected service definition ' + unit)
    return props


def change_route(source):
    lines = source.splitlines(keepends=True)
    indexes = [i for i, line in enumerate(lines) if re.match(rb'\s*PI3MEDIA_ALSA\s*=', line)]
    require(len(indexes) == 1, 'Expected exactly one PI3MEDIA_ALSA')
    line = lines[indexes[0]]
    require(line.strip() == b'PI3MEDIA_ALSA=' + OLD_OUTPUT, 'Unexpected audio output')
    lines[indexes[0]] = line.replace(OLD_OUTPUT, NEW_OUTPUT)
    return b''.join(lines)


def headphones():
    cards = []
    for p in ALSA.glob('card[0-9]*'):
        if not re.fullmatch('card[0-9]+', p.name) or not (p / 'id').is_file():
            continue
        if (p / 'id').read_text().strip() != 'Headphones':
            continue
        info = (p / 'pcm0p/info').read_text(errors='replace')
        require(not (p / 'usbid').exists() and not (p / 'stream0').exists() and
                re.search(r'^stream:\s*PLAYBACK\s*$', info, re.M) and
                re.search(r'^device:\s*0\s*$', info, re.M) and
                not re.search('HDMI|USB|loopback|dummy', info, re.I), 'Unexpected playback hardware')
        cards.append(p)
    require(len(cards) == 1, 'Pi Headphones playback PCM 0 required, no fallback')


def initial():
    old = {k:v4.read(path(k)) for k in V05_KEYS}
    require(v4.digest(old[PI]) == V05 and all(v4.digest(old[k]) == sha for k, sha in OLD.items()),
            'Installed V05 code does not match the approved release')
    change_route(old[CFG])
    return old


def stage(pin, manifest_pin, old):
    native = v4.read(v4.STAGED, staged=True, executable=True)
    v4.armhf(native)
    require(pin == v4.digest(native) and pin != V05, 'Unexpected native executable')
    manifest = v4.read(v4.STAGE / 'SHA256SUMS', staged=True)
    require(v4.digest(manifest) == manifest_pin, 'Unexpected manifest')
    lines = manifest.decode().splitlines()
    result = {PI:native, CFG:change_route(old[CFG])}
    for key in (LIGHT, ALBUM, *FIELD_FILES, *MEDIA_FILES):
        data = v4.read(v4.STAGE / key, staged=True)
        require([x for x in lines if x.endswith('  ' + key)] == [v4.digest(data) + '  ' + key],
                'Invalid staged file ' + key)
        if key.endswith('.py'):
            compile(data, key, 'exec')
        elif key == LIGHT:
            for prop in ('PartOf=pi3ui.service', 'User=admin', 'Group=gpio',
                         'RuntimeDirectory=pi3light', 'RuntimeDirectoryMode=0700',
                         'ExecStart=/usr/bin/python3 -I -B /opt/pi3ui/field/backlight.py'):
                require(prop in data.decode().splitlines(), 'Unexpected backlight unit')
        else:
            user, main = (('pi3field', 'field/service.py') if key == 'field/' + FIELD else
                          ('pi3media', 'media/daemon.py'))
            for prop in ('User='+user, 'Group='+user, 'RuntimeDirectoryMode=0700',
                         'RuntimeDirectory='+user, 'ExecStart=/usr/bin/python3 -I -B /opt/pi3ui/'+main):
                require(prop in data.decode().splitlines(), 'Unexpected service property '+key)
        result[key] = data
    return result


def private_first(folder, name, uid):
    # uid is not root. Validate the opened inode before reading only the header.
    v4.private(folder, uid)
    fd = os.open(folder / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb', buffering=0) as f:
        st = os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_uid == uid and
                stat.S_IMODE(st.st_mode) == 0o600 and 0 < st.st_size < 16384,
                'Unexpected state file permissions')
        row = f.readline(180)
        require(row.endswith(b'\n'), 'Invalid runtime header')
        return row.split()


def media_idle(uid):
    state = private_first(v4.RUNTIME, 'state', uid)
    files = private_first(v4.RUNTIME, 'files', uid)
    require(len(state) == 13 and state[0] == b'P4' and state[1].isdigit() and
            abs(int(state[1]) - time.monotonic()*1000) < 3000 and state[6] == state[11] == b'0' and
            len(files) == 6 and files[0] == b'FM1' and files[4] == b'0' and
            all(not os.path.lexists(v4.RUNTIME / k) for k in ('video', 'receive.pbm')),
            'Media, upload or file operation active, or stale state')


def service_idle(unit, uid):
    row = private_first(runtime(unit), 'state', uid)
    expected = [b'idle', b'0'] if unit == VOICE else [b'idle', b'idle', b'0']
    require(len(row) >= 2 and row[0] == (b'A5' if unit == VOICE else b'F6') and
            row[1].isdigit() and row[2:] == expected, 'Close the active session before updating')


def light_directory():
    return v4.RUNTIME.parent / 'pi3light'


def light_baseline():
    dropin = v4.SERVICE.parent / 'pi3ui.service.d' / '10-tft-backlight.conf'
    v4.directory(dropin.parent)
    require(v4.digest(v4.read(dropin)) == LIGHT_DROPIN and
            str(dropin) in v4.state(v4.UNIT).get('DropInPaths', '').split(),
            'Check BindsTo and After links from pi3ui to backlight')
    require(not os.path.lexists(light_directory()), 'Unexpected existing backlight IPC')
    current = definition(v4.LIGHT)
    require(v4.active(current), 'Original backlight not running')
    # Verify imports without opening gpiochip0 or taking over the lit display.
    try:
        v4.run('/usr/bin/python3', '-I', '-B', '-c',
               'from gpiod import request_lines, LineSettings; from gpiod.line import Direction, Value; '
               'LineSettings(direction=Direction.OUTPUT,output_value=Value.ACTIVE)')
    except subprocess.SubprocessError as exc:
        raise Refused('Backlight needs the gpiod v2 Python API on this Pi') from exc
    return current['InvocationID']


def light_ready(previous):
    # The old instance must be gone. An active unit on its own is not enough.
    current = definition(v4.LIGHT)
    require(v4.active(current) and current['InvocationID'] != previous and
            current.get('NRestarts') == '0', 'New backlight not stable')
    uid = pwd.getpwnam('admin').pw_uid
    root = light_directory()
    v4.private(root, uid)
    st = (root / 'control.sock').lstat()
    require(stat.S_ISSOCK(st.st_mode) and st.st_uid == uid and stat.S_IMODE(st.st_mode) == 0o600,
            'Unexpected backlight control socket')


def guard():
    v4.check_cal()
    require(v4.MARKER.is_file() and v4.state(v4.LIGHT).get('ActiveState') == 'active',
            'Boot or backlight not ready')
    v4.wifi_status()
    result = {PREFS: v4.digest(v4.read(PREFS))}
    for name in (*v4.GUARDED, v4.WIFI_NAME):
        s = v4.state(name)
        require(s.get('ActiveState') == 'active', 'Required service inactive ' + name)
        result[name] = (s.get('InvocationID'), s.get('UnitFileState'))
    return result


def preflight():
    headphones()
    require(not os.path.lexists(path(ALBUM)), 'Unexpected existing album module')
    for p in (path('field'), path('field/'+FIELD), link(FIELD), runtime(FIELD)):
        require(not os.path.lexists(p), 'Unexpected existing field component ' + str(p))
    require(loaded(FIELD) == 'not-found', 'Unexpected field service')
    field = pwd.getpwnam('pi3field')
    require(field.pw_uid > 0 and field.pw_gid == grp.getgrnam('pi3field').gr_gid != 0 and
            field.pw_shell in ('/bin/false', '/usr/bin/false', '/usr/sbin/nologin', '/sbin/nologin') and
            grp.getgrnam('audio').gr_gid in os.getgrouplist(field.pw_name, field.pw_gid),
            'Prepare pi3field non-login account and audio group')
    v4.directory(path('voice'))
    require({p.name for p in path('voice').iterdir()} ==
            {Path(k).name for k in VOICE_FILES if k.endswith('.py')}, 'Unexpected contents of voice directory')
    voice = definition(VOICE)
    if v4.active(voice):
        require(link(VOICE).is_symlink() and link(VOICE).readlink() == path('voice/'+VOICE)
                and voice.get('UnitFileState') == 'enabled', 'Check V05 voice service')
        service_idle(VOICE, pwd.getpwnam('pi3voice').pw_uid)
    else:
        # Previous rollback intentionally leaves the retired service disabled.
        require(voice.get('ActiveState') == 'inactive' and voice.get('UnitFileState') == 'disabled'
                and not os.path.lexists(link(VOICE)), 'Check disabled V05 voice service')
    media = v4.account()
    media_id = v4.wait_media(media)
    media_idle(media)
    require(path(CFG).stat().st_gid == v4.OWNER, 'Expected root group for /etc/default/pi3media')
    return field.pw_uid, media, media_id, voice.get('InvocationID'), light_baseline()


def backup_path(folder, key):
    return folder / key.replace('/', '-')


def read_backup(folder):
    require(folder.parent == v4.BACKUPS and re.fullmatch(r'v06-[a-zA-Z0-9_-]+', folder.name),
            'Invalid V06 backup path')
    v4.directory(folder)
    require(stat.S_IMODE(folder.stat().st_mode) == 0o700, 'Backup must be private')
    old = {k:v4.read(backup_path(folder, k)) for k in V05_KEYS}
    info = json.loads(v4.read(folder / 'manifest.json'))
    require(isinstance(info, dict) and info.get('before') == v4.hashes(old) and
            v4.digest(old[PI]) == V05 and all(v4.digest(old[k]) == sha for k, sha in OLD.items()),
            'Backup does not match V05')
    after = info.get('after')
    require(isinstance(after, dict) and set(after) == set(V06_KEYS) and
            all(isinstance(s, str) and v4.HASH.fullmatch(s) for s in after.values()) and
            after[PI] != V05 and after[CFG] == v4.digest(change_route(old[CFG])), 'Unexpected V06 manifest')
    require(info.get('mode') in (0o600, 0o640, 0o644), 'Invalid configuration mode')
    return old, after, info['mode']


def backup(old, target):
    mode = stat.S_IMODE(path(CFG).stat().st_mode)
    require(mode in (0o600, 0o640, 0o644), 'Check config mode')
    folder = Path(tempfile.mkdtemp(prefix='v06-', dir=v4.BACKUPS))
    for k, value in old.items():
        v4.atomic(backup_path(folder, k), value, 0o600)
    info = {'before':v4.hashes(old), 'after':v4.hashes(target), 'mode':mode}
    v4.atomic(folder/'manifest.json', (json.dumps(info)+'\n').encode(), 0o600)
    v4.sync_dir(v4.BACKUPS)
    require(read_backup(folder) == (old, info['after'], mode), 'Backup verification failed')
    return folder, mode


def field_ready(uid, expected=None):
    end = time.monotonic()+20
    while time.monotonic() < end:
        s = definition(FIELD)
        require(s.get('NRestarts') == '0' and s.get('UnitFileState') == 'enabled', 'Field service restart')
        if v4.active(s):
            try:
                folder = runtime(FIELD)
                v4.private(folder, uid)
                st = (folder / 'control.sock').lstat()
                require(stat.S_ISSOCK(st.st_mode) and st.st_uid == uid and stat.S_IMODE(st.st_mode) == 0o600,
                        'Field IPC permissions')
                service_idle(FIELD, uid)
                require(expected is None or s['InvocationID'] == expected, 'Field service changed')
                return s['InvocationID']
            except FileNotFoundError:
                pass
        time.sleep(.2)
    raise Refused('Field service unavailable')


def unlink_enable(unit):
    p = link(unit)
    if os.path.lexists(p):
        require(p.is_symlink() and p.readlink() == v4.SERVICE.parent / unit,
                'Changed enablement link ' + unit)
        p.unlink()
        v4.sync_dir(p.parent)


def remove_exact(key, expected):
    p = path(key)
    if os.path.lexists(p):
        require(v4.digest(v4.read(p)) == expected, 'Changed file ' + key)
        p.unlink()
        v4.sync_dir(p.parent)


def remove_dir(folder):
    if folder.exists():
        folder.rmdir()
        v4.sync_dir(folder.parent)


def deploy(old, target, mode, field, media):
    if v4.active(definition(VOICE)):
        service_idle(VOICE, pwd.getpwnam('pi3voice').pw_uid)
        ctl('stop', VOICE)
    unlink_enable(VOICE)
    for k in VOICE_FILES:
        remove_exact(k, OLD[k])
    remove_dir(path('voice'))
    path('field').mkdir(mode=0o755)
    path('field').chmod(0o755)
    v4.directory(path('field'))
    for k in FIELD_FILES:
        require(not os.path.lexists(path(k)), 'Unexpected new file ' + k)
        v4.atomic(path(k), target[k], 0o644)
    link(FIELD).symlink_to(path('field/'+FIELD))
    v4.sync_dir(link(FIELD).parent)
    ctl('daemon-reload')
    require(loaded(VOICE) == 'not-found', 'Old service still installed')
    definition(FIELD)
    ctl('start', FIELD)
    field_id = field_ready(field)
    media_idle(media)
    ctl('stop', v4.MEDIA)
    require(not os.path.lexists(path(ALBUM)), 'Album file already present')
    v4.atomic(path(ALBUM), target[ALBUM], 0o644)
    for k in RETIRED:
        remove_exact(k, OLD[k])
    for k in (*MEDIA_FILES, CFG):
        require(v4.read(path(k)) == old[k], 'Baseline changed ' + k)
        if target[k] != old[k]:
            v4.atomic(path(k), target[k], mode if k == CFG else 0o644)
    ctl('daemon-reload')
    definition(v4.MEDIA)
    ctl('start', v4.MEDIA)
    media_id = v4.wait_media(media)
    require(v4.read(v4.APP) == old[PI], 'Installed UI changed')
    require(v4.read(path(LIGHT)) == old[LIGHT], 'Backlight unit changed')
    v4.atomic(v4.APP, target[PI], 0o755)
    v4.atomic(path(LIGHT), target[LIGHT], 0o644)
    # The caller immediately restarts the UI. PartOf restarts its bound light.
    ctl('daemon-reload')
    return field_id, media_id


def restore(folder):
    v4.check_cal()
    old, after, mode = read_backup(folder)
    for d in (path('voice'), path('field')):
        if os.path.lexists(d):
            v4.directory(d)
    for unit in (VOICE, FIELD):
        if os.path.lexists(link(unit)):
            require(link(unit).is_symlink() and link(unit).readlink() == v4.SERVICE.parent / unit,
                    'Unexpected unit link')
    for key in (*V05_KEYS, *FIELD_FILES, ALBUM):
        if key in VOICE_FILES or key in FIELD_FILES or key in RETIRED or key == ALBUM:
            if not os.path.lexists(path(key)):
                continue
        sha = v4.digest(v4.read(path(key)))
        require(sha in (after.get(key), v4.digest(old[key]) if key in old else None),
                'Refusing to change modified file ' + key)
    was = v4.state(v4.UNIT)
    restore_screen = (v4.read(path(LIGHT)) != old[LIGHT] or v4.read(v4.APP) != old[PI] or
                      not v4.active(was) or not v4.executable(was) or not v4.active(v4.state(v4.LIGHT)))
    media = v4.account()
    # A failure before media migration must not interrupt a newly started transfer.
    service = v4.state(v4.MEDIA)
    require(service.get('FragmentPath') == str(v4.SERVICE) and not service.get('DropInPaths'),
            'Media service changed externally')
    running = service.get('ActiveState') == 'active'
    change_media = (not running or any(not path(k).exists() for k in RETIRED) or
                    any(v4.read(path(k)) != old[k] for k in (*MEDIA_FILES, CFG)))
    if running and change_media:
        media_idle(media)
    for unit in (FIELD, VOICE):
        if loaded(unit) == 'loaded':
            s = v4.state(unit)
            # A failure just after unlink may leave a stopped, cached unit until reload.
            require(not s.get('DropInPaths') and s.get('FragmentPath') == str(v4.SERVICE.parent/unit),
                    'Changed unit on rollback ' + unit)
            if s.get('ActiveState') != 'inactive':
                definition(unit)
                ctl('stop', unit)
        unlink_enable(unit)
    if change_media:
        ctl('stop', v4.MEDIA)
    remove_exact(ALBUM, after[ALBUM])
    # Leave running UI helpers intact until the known-good unit and UI are back.
    if not path('voice').exists():
        path('voice').mkdir(mode=0o755)
        path('voice').chmod(0o755)
    for k, value in old.items():
        dest = path(k)
        if os.path.lexists(dest):
            if v4.read(dest) == value:
                continue
            require(v4.digest(v4.read(dest)) == after.get(k), 'Unexpected change ' + k)
        v4.atomic(dest, value, mode if k == CFG else 0o755 if k == PI else 0o644)
    for key in FIELD_FILES:
        if key != LIGHT_APP:
            remove_exact(key, after[key])
    ctl('daemon-reload')
    if restore_screen:
        for name in (v4.LIGHT, v4.UNIT):
            s = v4.state(name)
            if s.get('ActiveState') == 'failed' or s.get('NRestarts', '0') != '0':
                ctl('reset-failed', name)
        v4.restart_ui(was.get('InvocationID'))
    require(v4.active(definition(v4.LIGHT)), 'Failed to restore the original backlight')
    remove_exact(LIGHT_APP, after[LIGHT_APP])
    remove_dir(path('field'))
    if change_media:
        ctl('start', v4.MEDIA)
    v4.wait_media(media)
    require(initial() == old and definition(VOICE).get('ActiveState') == 'inactive' and
            definition(VOICE).get('UnitFileState') == 'disabled', 'Rollback verification failed')
    v4.check_cal()
    print('RESTORED V05 files and media. Voice service remains stopped and disabled.')


def update(action, pin=None, manifest_pin=None, folder=None):
    if action == 'rollback':
        restore(folder)
        return
    require(action in ('plan', 'apply'), 'Wrong action')
    old = initial()
    was = v4.state(v4.UNIT)
    require(v4.active(was) and v4.executable(was), 'Expected installed UI running')
    target = stage(pin, manifest_pin, old)
    checks, protected = preflight(), guard()
    if action == 'plan':
        print('PLAN OK V05 -> V06', pin, 'No changes made')
        return
    folder, mode = backup(old, target)
    print('Verified backup', folder, flush=True)
    require(initial() == old and v4.state(v4.UNIT).get('InvocationID') == was['InvocationID']
            and preflight() == checks and guard() == protected, 'Baseline changed')
    field, media = checks[:2]
    try:
        mid, aid = deploy(old, target, mode, field, media)
        uiid = v4.restart_ui(was['InvocationID'])
        light_ready(checks[-1])
        field_ready(field, mid)
        v4.wait_media(media, aid)
        require(guard() == protected, 'Network, preferences or display settings changed')
        require(all(v4.read(path(k)) == value for k, value in target.items()), 'Installed file mismatch')
        require(loaded(VOICE) == 'not-found' and not os.path.lexists(link(VOICE)), 'Old voice unit found')
        require(not any(os.path.lexists(path(k)) for k in RETIRED), 'Retired player still installed')
    except (Exception, KeyboardInterrupt) as exc:
        try:
            restore(folder)
        except (Exception, KeyboardInterrupt) as err:
            raise Refused('Update failed. Inspect backup ' + str(folder) + ': ' + str(err)) from err
        raise Refused('V05 restored with voice disabled after failed verification: ' + str(exc)) from exc
    print('UPDATED V06', pin, 'UI', uiid, 'stable home >= 6 s | field IPC ready | file manager + album | Headphones selected')
    print('No audio was played or recorded. Inactive V05 identity and credentials were left private.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    for name in ('plan', 'apply'):
        sub = commands.add_parser(name)
        sub.add_argument('--sha256', dest='pin', required=True)
        sub.add_argument('--manifest-sha256', dest='manifest_pin', required=True)
    commands.add_parser('rollback').add_argument('--backup', dest='folder', type=Path, required=True)
    args = parser.parse_args()
    v4.check_pi()
    for d in (v4.APP.parent, v4.SETTINGS.parent, v4.BACKUPS, v4.SERVICE.parent,
              v4.WANTED.parent, v4.RUNTIME.parent, v4.MEDIA_DIR):
        v4.directory(d)
    fd = os.open(v4.APP.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        update(**vars(args))
    finally:
        os.close(fd)


if __name__ == '__main__':
    try:
        main()
    except (Refused, OSError, subprocess.SubprocessError, ValueError, KeyError, SyntaxError) as err:
        sys.exit('REFUSED: ' + str(err))
