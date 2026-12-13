#!/usr/bin/env python3
"""Verified V06 → V07 UI-only replacement. Build and test the native binary first."""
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

# Native binary recorded on this Pi in BUILD-KIEM-THU-06.md.
V06 = '1d71f3c8879e8f6185ec97eade0318fc8fd7225811f1ad3a16605cfd953e814f'
TAG = b'PI3UI-V07-QT'
HELPERS = (v6.LIGHT, v6.ALBUM, *v6.FIELD_FILES, *v6.MEDIA_FILES)
REQUIRED = {*HELPERS, 'main.cpp', 'home.h', 'assets.S', 'build.sh',
            'nature.h', 'nature-gallery.h', 'assets/nature.raw', 'assets/qt-glow.raw',
            'assets/default-wall.raw', 'ip-scanner.h', 'ip-inventory.h', 'device-link.h', 'direct-watch.h', 'usb-plug.h', 'usb-info.h', 'usb-page.h', 'touch.h', 'press.h', 'menus.h', 'screens.h',
            'tools/update-pi04.py', 'tools/update-pi06.py', 'tools/update-pi07.py'}


def check_binary(data, new):
    v4.armhf(data)
    require(new or v4.digest(data) == V06, 'Installed binary differs from approved V06 pin')
    # These log strings must survive native optimization, unlike inline IPC path copies.
    require((TAG in data) == new and b'first home frame sent' in data, 'Wrong UI generation')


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
        require(v4.digest(v4.read(v6.path(k))) == helpers[k], 'Unexpected V06 component ' + k)


def guard(helpers):
    # V06 retired the weather timer. Never start, stop or require it here.
    check_helpers(helpers)
    v4.check_cal()
    require(v4.MARKER.is_file(), 'Boot is not ready')
    v4.wifi_status()
    result = {'preferences': v4.digest(v4.read(v6.PREFS))}
    for unit in (*v4.GUARDED, v4.WIFI_NAME):
        if unit == 'pi3ui-weather.timer':
            continue
        status = v4.state(unit)
        require(status.get('ActiveState') == 'active', 'Required service inactive ' + unit)
        result[unit] = (status.get('InvocationID'), status.get('UnitFileState'))
    media = v4.account()
    result[v4.MEDIA] = v4.wait_media(media)
    v6.media_idle(media)
    require(not any(os.path.lexists(v4.RUNTIME / f) for f in ('photo', 'pc')),
            'Close the gallery or PC report before updating')
    result[v6.FIELD] = v6.field_ready(pwd.getpwnam('pi3field').pw_uid)
    return result


def read_backup(folder):
    require(folder.parent == v4.BACKUPS and re.fullmatch(r'v07-[a-zA-Z0-9_-]+', folder.name),
            'Invalid V07 backup path')
    v4.directory(folder)
    require(stat.S_IMODE(folder.stat().st_mode) == 0o700, 'Backup must be private')
    old = v4.read(folder / 'pi-ui')
    check_binary(old, False)
    meta = json.loads(v4.read(folder / 'manifest.json'))
    require(isinstance(meta, dict) and meta.get('before') == v4.digest(old) and
            isinstance(meta.get('after'), str) and v4.HASH.fullmatch(meta['after']) and
            meta['before'] != meta['after'] and 'helpers' in meta, 'Invalid V07 backup')
    return old, meta['after'], meta['helpers']


def backup(old, pin, helpers):
    folder = Path(tempfile.mkdtemp(prefix='v07-', dir=v4.BACKUPS))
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
    if not automatic:
        guard(helpers)
    was = ui_definition()
    current = installed()
    require(current == old or v4.digest(current) == pin, 'UI changed since this transaction')
    if current == old and v4.active(was) and v4.executable(was) and v4.active(v4.state(v4.LIGHT)):
        print('ALREADY V06', v4.digest(old))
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
    print('RESTORED V06', v4.digest(old))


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
        print('ALREADY V07', pin, 'No changes made')
        return
    check_binary(old, False)
    if action == 'plan':
        print('PLAN OK V06 -> V07', pin, 'No changes made')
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
        raise Refused('V06 restored after failed verification: ' + str(exc)) from exc
    print('UPDATED V07', pin, 'UI', uiid, 'stable home >= 6 s | field and media unchanged')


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
