#!/usr/bin/env python3
"""Verified V08.3 → V08.4 UI-only replacement. Build and test the native binary first."""
import argparse
import fcntl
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

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('pi06', Path(__file__).with_name('update-pi06.py'))
v6 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v6)
v4, require, Refused = v6.v4, v6.require, v6.Refused

# The only permitted predecessor is the verified native binary on this Pi.
V083 = '428ecba8b40e6d136a6d56099d8c5f5fefe73be86a3be7dad86e59bc3a9ec787'
OLD_TAG = b'PI3UI-V083-AI'
TAG = b'PI3UI-V084-AI'
BOOT_CFG = Path('/boot/firmware/config.txt')
BOOT_HASH = 'faf57c651995b86e1dced4ec8bcca7a16eebe6d74d17c61774cc9d6e55b05b3b'
BOOT_ID = Path('/proc/sys/kernel/random/boot_id')
NET = 'pi3net.service'
NET_DIR = Path('/opt/pi3net')
# Pinned from the deployed Pi3-LAN-08.3.zip. Read only program files,
# never private addresses, route state or interface configuration.
NET_PINS = {
    'lan.py': '478c13994c16441eb0a54a6f98c9247a32101c04d593971a746fa309b847decf',
    'network_check.py': '986a2727ba36dbc8fa148e705b5004b9fac878bd9761783900b522bb61f5d880',
    'pi3net.service': '4aabddfa874917eeac1a49a4f1745f0947124b6536e75e70ed64731db57ab80e',
}
AI = 'pi3ai.service'
AI_DIR = Path('/opt/pi3ai')
# Read only the installed program and service definition. No AI user data or keys.
AI_PINS = {
    'core.py': 'a049efe0e7cccb669da96e18ee4096509f0c9bbfdd0553d26279c14e96f3d232',
    'provider.py': '6fba84257320ba834b26b7597975792d33dedce5dab7aee3916ea3a9d0835bef',
    'service.py': '8629e3a8ddfe5995a25994e3fc408ab9c043af9aefa8e3c3105bab1c8b2c96d1',
    'skills.py': '727f94b20e5b42b6bb3fe8a630355e9887615f0af6cdd174ea3916fb2c77d10e',
    AI: 'e2e6c257cb4779906fd286115c4d4a9d0a806307ef4f7bebfa727fb9cc24c57a',
}
HELPERS = (v6.LIGHT, v6.ALBUM, *v6.FIELD_FILES, *v6.MEDIA_FILES)
REQUIRED = {*HELPERS, 'main.cpp', 'home.h', 'assets.S', 'build.sh',
            'mouse.h', 'mouse-evdev.h', 'ip-announcements.h', 'net-status.h',
            'nature.h', 'nature-gallery.h', 'assets/nature.raw', 'assets/qt-glow.raw',
            'ai-menu.h','ai-fields.h','ai-overlay.h','ai-context.h','ai/service.py','ai/core.py','ai/skills.py','ai/provider.py','ai/pi3ai.service',
            'assets/default-wall.raw', 'ip-scanner.h', 'ip-inventory.h', 'device-link.h', 'direct-watch.h', 'usb-plug.h', 'usb-info.h', 'usb-page.h', 'touch.h', 'press.h', 'menus.h', 'screens.h',
            'tools/update-pi04.py', 'tools/update-pi06.py', 'tools/update-pi08.py'}


def check_binary(data, new):
    v4.armhf(data)
    if not new:
        require(v4.digest(data) == V083, 'Installed binary differs from approved V08.3 pin')
    expected, other = (TAG, OLD_TAG) if new else (OLD_TAG, TAG)
    # Match the self-test C string, excluding longer versions and mixed generations.
    offset = data.find(expected + b'\x00')
    require(offset > 0 and not re.match(rb'[A-Za-z0-9_-]', data[offset-1:offset]) and
            other + b'\x00' not in data and b'first home frame sent' in data,
            'Wrong UI generation')


def stage(pin, manifest_pin):
    # The operator pins the archive before extraction and the native build separately.
    manifest = v4.read(v4.STAGE / 'SHA256SUMS', staged=True)
    require(v4.digest(manifest) == manifest_pin, 'Unexpected manifest')
    files = {}
    for line in manifest.decode().splitlines():
        sha, sep, key = line.partition('  ')
        require(sep and v4.HASH.fullmatch(sha) and key not in files and
                all(part not in ('', '.', '..') for part in key.split('/')),
                'Invalid manifest path or digest')
        require(v4.digest(v4.read(v4.STAGE / key, staged=True)) == sha,
                'Package mismatch ' + key)
        files[key] = sha
    require(REQUIRED <= files.keys(), 'Incomplete release')
    native = v4.read(v4.STAGED, staged=True, executable=True)
    require(v4.digest(native) == pin, 'Unexpected native binary')
    check_binary(native, True)
    return native, {k: files[k] for k in HELPERS}


def installed():
    data = v4.read(v4.APP)
    require(stat.S_IMODE(v4.APP.stat().st_mode) == 0o755, 'Expected UI mode 0755')
    return data


def ui_definition():
    props = v4.state(v4.UNIT)
    dropin = v4.SERVICE.parent / 'pi3ui.service.d' / '10-tft-backlight.conf'
    v4.directory(dropin.parent)
    require(props.get('LoadState') == 'loaded' and props.get('NeedDaemonReload') == 'no' and
            props.get('FragmentPath') == str(v4.SERVICE.parent / v4.UNIT) and
            str(dropin) in props.get('DropInPaths', '').split() and
            v4.digest(v4.read(dropin)) == v6.LIGHT_DROPIN,
            'Check installed UI service and backlight dependency')
    return props


def running_ui():
    props = ui_definition()
    require(v4.active(props) and v4.executable(props), 'Expected installed UI running')
    return props['InvocationID']


def check_helpers(helpers):
    require(isinstance(helpers, dict) and set(helpers) == set(HELPERS), 'Invalid helper list')
    for k in HELPERS:
        require(v4.digest(v4.read(v6.path(k))) == helpers[k], 'Unexpected V08.3 component ' + k)


def ai_snapshot():
    v4.directory(AI_DIR)
    for name, digest in AI_PINS.items():
        path = (v4.SERVICE.parent if name == AI else AI_DIR) / name
        allowed = {digest}
        if name == 'core.py':
            allowed.add('5fba4c118c2903e65a9f6136a78835a5c30b777cff8860d8b53244b72f5cefd9')
        require(v4.digest(v4.read(path)) in allowed, 'Unexpected AI component ' + name)
    status = v6.definition(AI)
    require(v4.active(status) and status.get('UnitFileState') == 'enabled',
            'Expected the installed AI service running and enabled')
    uid = pwd.getpwnam('pi3ai').pw_uid
    folder = v6.runtime(AI)
    v4.private(folder, uid)
    sock = (folder / 'control.sock').lstat()
    require(stat.S_ISSOCK(sock.st_mode) and sock.st_uid == uid and
            stat.S_IMODE(sock.st_mode) == 0o600, 'Unexpected AI socket')
    return status['InvocationID'], status['MainPID'], status.get('NRestarts')


def net_snapshot():
    v4.directory(NET_DIR)
    for name, digest in NET_PINS.items():
        path = (v4.SERVICE.parent if name == NET else NET_DIR) / name
        require(v4.digest(v4.read(path)) == digest, 'Unexpected LAN component ' + name)
    status = v6.definition(NET)
    require(v4.active(status) and status.get('UnitFileState') == 'enabled',
            'Expected the installed LAN service running and enabled')
    return status['InvocationID'], status['MainPID'], status.get('NRestarts')


def guard(helpers):
    # The weather timer was retired. Never start, stop or require it here.
    check_helpers(helpers)
    v4.check_cal()
    require(v4.MARKER.is_file(), 'Boot is not ready')
    v4.wifi_status()
    require(not BOOT_CFG.is_symlink() and v4.digest(BOOT_CFG.read_bytes()) == BOOT_HASH,
            'Boot configuration changed')
    result = {'preferences': v4.digest(v4.read(v6.PREFS)), 'boot_id': BOOT_ID.read_text(),
              AI: ai_snapshot(), NET: net_snapshot()}
    for unit in (*v4.GUARDED, v4.WIFI_NAME):
        if unit == 'pi3ui-weather.timer':
            continue
        status = v4.state(unit)
        require(status.get('ActiveState') == 'active', 'Required service inactive ' + unit)
        require(re.fullmatch('[a-f0-9]{32}', status.get('InvocationID', '')), 'Missing service identity ' + unit)
        result[unit] = (status['InvocationID'], status.get('UnitFileState'), status.get('NRestarts'))
    media = v4.account()
    result[v4.MEDIA] = v4.wait_media(media)
    v6.media_idle(media)
    require(not any(os.path.lexists(v4.RUNTIME / f) for f in ('photo', 'pc')),
            'Close the gallery or PC report before updating')
    result[v6.FIELD] = v6.field_ready(pwd.getpwnam('pi3field').pw_uid)
    return result


def read_backup(folder):
    require(folder.parent == v4.BACKUPS and re.fullmatch(r'v084-[a-zA-Z0-9_-]+', folder.name),
            'Invalid V08.4 backup path')
    v4.directory(folder)
    require(stat.S_IMODE(folder.stat().st_mode) == 0o700, 'Backup must be private')
    old = v4.read(folder / 'pi-ui')
    check_binary(old, False)
    meta = json.loads(v4.read(folder / 'manifest.json'))
    require(isinstance(meta, dict) and meta.get('before') == v4.digest(old) and
            isinstance(meta.get('after'), str) and v4.HASH.fullmatch(meta['after']) and
            meta['before'] != meta['after'] and 'helpers' in meta, 'Invalid V08.4 backup')
    return old, meta['after'], meta['helpers']


def backup(old, pin, helpers):
    folder = Path(tempfile.mkdtemp(prefix='v084-', dir=v4.BACKUPS))
    v4.atomic(folder / 'pi-ui', old, 0o600)
    meta = dict(before=v4.digest(old), after=pin, helpers=helpers)
    v4.atomic(folder / 'manifest.json', (json.dumps(meta) + '\n').encode(), 0o600)
    v4.sync_dir(v4.BACKUPS)
    require(read_backup(folder) == (old, pin, helpers), 'Backup verification failed')
    return folder


def restore(folder, automatic=False):
    old, pin, helpers = read_backup(folder)
    v4.check_cal()
    check_helpers(helpers)
    protected = None if automatic else guard(helpers)
    was = ui_definition()
    current = installed()
    require(current == old or v4.digest(current) == pin, 'UI changed since this transaction')
    if current == old and v4.active(was) and v4.executable(was) and v4.active(v4.state(v4.LIGHT)):
        print('ALREADY V08.3', v4.digest(old))
        return
    if current != old:
        v4.atomic(v4.APP, old, 0o755)
    # A failed UI launch can leave the bound light inactive. Restart only the UI.
    for name in (v4.LIGHT, v4.UNIT):
        props = v4.state(name)
        if props.get('ActiveState') == 'failed' or props.get('NRestarts', '0') != '0':
            v6.ctl('reset-failed', name)
    uiid = v4.restart_ui(was.get('InvocationID'))
    v6.light_ready(None)
    require(installed() == old and running_ui() == uiid, 'UI restoration verification failed')
    if not automatic:
        require(guard(helpers) == protected, 'Service, boot or preferences changed during rollback')
    print('RESTORED V08.3', v4.digest(old))


def update(action, pin=None, manifest_pin=None, folder=None):
    if action == 'rollback':
        return restore(folder)
    require(action in ('plan', 'apply'), 'Wrong action')
    native, helpers = stage(pin, manifest_pin)
    old = installed()
    was = running_ui()
    protected = guard(helpers)
    v6.light_ready(None)
    light = v6.definition(v4.LIGHT)['InvocationID']
    if old == native:
        print('ALREADY V08.4', pin, 'No changes made')
        return
    check_binary(old, False)
    if action == 'plan':
        print('PLAN OK V08.3 -> V08.4', pin, 'No changes made')
        return
    folder = backup(old, pin, helpers)
    print('Verified backup', folder, flush=True)
    require(guard(helpers) == protected and running_ui() == was and
            v6.definition(v4.LIGHT).get('InvocationID') == light and installed() == old,
            'Baseline changed')
    try:
        v4.atomic(v4.APP, native, 0o755)
        uiid = v4.restart_ui(was)
        v6.light_ready(light)
        require(guard(helpers) == protected, 'Service, calibration or preferences changed')
        require(installed() == native and running_ui() == uiid, 'UI verification failed')
    except (Exception, KeyboardInterrupt) as exc:
        try:
            restore(folder, automatic=True)
        except (Exception, KeyboardInterrupt) as err:
            raise Refused(f'Update failed ({exc}). Inspect backup {folder}: {err}') from err
        raise Refused('V08.3 restored after failed verification: ' + str(exc)) from exc
    print('UPDATED V08.4', pin, 'UI', uiid, 'stable home >= 6 s | LAN, AI, field, media and boot unchanged')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest='action', required=True)
    for name in ('plan', 'apply'):
        sub = commands.add_parser(name)
        sub.add_argument('--sha256', dest='pin', required=True)
        sub.add_argument('--manifest-sha256', dest='manifest_pin', required=True)
    commands.add_parser('rollback').add_argument('--backup', dest='folder', type=Path, required=True)
    args = cli.parse_args()
    v4.check_pi()
    for d in (v4.APP.parent, v4.SETTINGS.parent, v4.BACKUPS, v4.SERVICE.parent,
              v4.RUNTIME.parent, v4.MEDIA_DIR, v6.path('field'), v6.PREFS.parent):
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
    except (Refused, OSError, subprocess.SubprocessError, ValueError, KeyError) as err:
        sys.exit('REFUSED: ' + str(err))
