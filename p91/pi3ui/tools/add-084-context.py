#!/usr/bin/env python3
"""Optional AI context update. Invoke from the verified 08.4 release while its UI is running."""
import argparse
import fcntl
import importlib.util
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import time

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('pi08', Path(__file__).with_name('update-pi08.py'))
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)
v, w, require, Refused = ui.v4, ui.v6, ui.require, ui.Refused

PREVIOUS = 'a049efe0e7cccb669da96e18ee4096509f0c9bbfdd0553d26279c14e96f3d232'
CURRENT = '5fba4c118c2903e65a9f6136a78835a5c30b777cff8860d8b53244b72f5cefd9'
PENDING = (PREVIOUS + ' ' + CURRENT + '\n').encode()


def release(manifest_pin):
    # Only program files, never AI state, private preferences or token files.
    manifest = v.read(v.STAGE / 'SHA256SUMS', staged=True)
    require(v.digest(manifest) == manifest_pin, 'Unexpected release manifest')
    entries = {}
    for line in manifest.decode().splitlines():
        digest, sep, key = line.partition('  ')
        require(sep and v.HASH.fullmatch(digest) and key not in entries and
                all(piece not in ('', '.', '..') for piece in key.split('/')), 'Invalid manifest')
        entries[key] = digest
    for key in ('tools/add-084-context.py', 'tools/update-pi08.py',
                'tools/update-pi06.py', 'tools/update-pi04.py'):
        data = v.read(v.STAGE / key, staged=True)
        require(v.digest(data) == entries.get(key), 'Unexpected program digest ' + key)
    core = v.read(v.STAGE / 'ai/core.py', staged=True)
    require(v.digest(core) == entries.get('ai/core.py') == CURRENT, 'Unexpected staged AI context')
    compile(core, 'core.py', 'exec')
    return core


def live_ui(pin):
    binary = ui.installed()
    require(v.digest(binary) == pin, 'Unexpected UI hash')
    ui.check_binary(binary, True)
    return ui.running_ui()  # Confirms /proc/MainPID/exe is the installed inode.


def read_core(path, mode):
    data = v.read(path)
    require(stat.S_IMODE(path.lstat().st_mode) == mode, 'Unexpected file mode ' + path.name)
    return data


def pinned_ai():
    for name, pin in ui.AI_PINS.items():
        if name != 'core.py':
            root = v.SERVICE.parent if name == ui.AI else ui.AI_DIR
            require(v.digest(v.read(root / name)) == pin, 'AI component changed ' + name)
    state = w.definition(ui.AI)
    require(state.get('UnitFileState') == 'enabled', 'AI service must be enabled')
    return state


def restart(previous_id):
    w.ctl('restart', ui.AI)
    stable = None
    for _ in range(30):
        time.sleep(0.5)
        try:
            observed = ui.ai_snapshot()
        except (OSError, Refused):
            require(stable is None, 'AI became unavailable')
            continue
        require(observed[0] != previous_id and observed[2] == '0', 'Unexpected AI process')
        if stable is None:
            stable, consecutive = observed, 1
        else:
            require(observed == stable, 'AI service restarted unexpectedly')
            consecutive += 1
            if consecutive >= 7:
                return observed
    raise Refused('Timed out waiting for the AI socket')


def update(action, pin, manifest_pin):
    require(action in ('plan', 'apply', 'rollback'), 'Invalid action')
    new = release(manifest_pin)
    identity = live_ui(pin)
    path = ui.AI_DIR / 'core.py'
    backup = v.BACKUPS / 'pi3ai-core-v083.py.bak'
    marker = v.BACKUPS / 'pi3ai-core-v084.pending'
    state = pinned_ai()
    current = read_core(path, 0o644)
    require(v.digest(current) in (PREVIOUS, CURRENT), 'Unexpected installed AI digest')
    pending = os.path.lexists(marker)
    if pending:
        require(read_core(marker, 0o600) == PENDING, 'Unexpected transaction marker')
    old = current
    if os.path.lexists(backup):
        old = read_core(backup, 0o600)
    require(v.digest(old) == PREVIOUS, 'Missing or altered AI backup')
    # A failed restart or interrupted write must still permit explicit rollback.
    if v.active(state):
        before = ui.ai_snapshot()
        require(before[0] == state.get('InvocationID'), 'AI service changed')
    else:
        require((action == 'rollback' or pending) and
                state.get('ActiveState') in ('inactive', 'failed'), 'Expected healthy AI service')
        before = None
    wanted = old if action == 'rollback' else new
    if current == wanted and not pending and before:
        print('ALREADY AI', v.digest(wanted), 'No changes made')
        return
    if action == 'plan':
        print('PLAN OK AI V08.4', CURRENT, 'No changes made')
        return
    if not os.path.lexists(backup):
        v.atomic(backup, old, 0o600)
    require(read_core(backup, 0o600) == old, 'AI backup verification failed')
    print('Verified AI backup', backup, flush=True)
    require(live_ui(pin) == identity and read_core(path, 0o644) == current and
            (not before or ui.ai_snapshot() == before), 'Baseline changed')
    if not pending:
        v.atomic(marker, PENDING, 0o600)

    def install(data, previous):
        if read_core(path, 0o644) != data:
            v.atomic(path, data, 0o644)
        require(read_core(path, 0o644) == data, 'AI write verification failed')
        process = restart(previous)
        require(live_ui(pin) == identity and read_core(path, 0o644) == data and
                ui.ai_snapshot() == process, 'Final AI verification failed')
        marker.unlink(missing_ok=True)
        v.sync_dir(v.BACKUPS)

    try:
        install(wanted, state.get('InvocationID'))
    except (Exception, KeyboardInterrupt) as error:
        # Never overwrite an unrecognised change. If restoring the old core was
        # itself the requested operation, keep that verified fallback in place.
        try:
            require(read_core(path, 0o644) in (current, wanted), 'AI file changed during update')
            install(old, pinned_ai().get('InvocationID'))
        except (Exception, KeyboardInterrupt) as recovery:
            raise Refused('AI recovery needs verification. Keep backup ' + str(backup)) from recovery
        raise Refused('Restored AI V08.3 after verification failure') from error
    print('RESTORED AI V08.3' if action == 'rollback' else 'UPDATED AI V08.4', v.digest(wanted))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', choices=('plan', 'apply', 'rollback'))
    cli.add_argument('--sha256', dest='pin', required=True)
    cli.add_argument('--manifest-sha256', dest='manifest_pin', required=True)
    args = cli.parse_args()
    v.check_pi()
    for folder in (v.APP.parent, v.BACKUPS, v.SERVICE.parent, ui.AI_DIR):
        v.directory(folder)
    fd = os.open(v.APP.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        update(**vars(args))
    finally:
        os.close(fd)


if __name__ == '__main__':
    try:
        main()
    except (Refused, OSError, subprocess.SubprocessError, KeyError, ValueError, SyntaxError) as error:
        sys.exit('REFUSED: ' + str(error))
