#!/usr/bin/env python3
"""Pi 3B+ local print support. Run from the verified V06 folder on the Pi.

python3 -I -B tools/print-drivers.py plan
sudo -n python3 -I -B tools/print-drivers.py apply
python3 -I -B tools/print-drivers.py verify

Use existing signed trixie indexes and distro python3-apt. No apt update,
repository edits, queue creation, sharing, printing, driver downloads from
manufacturers, boot changes or manual service changes. Debian installation
scripts may start new services. Keep CUPS on localhost + its UNIX socket,
ipp-usb on loopback, no cups-browsed. Never rewrite existing preferences.
The V06 pi3field.service supplies SupplementaryGroups=audio lp at runtime.
lpinfo counts driver entries, not physical devices or distinct printer models.
"""
import argparse
from contextlib import closing
import grp
import hashlib
import os
from pathlib import Path
import re
import struct
import subprocess
import sys

CORE = 'cups-client cups cups-filters cups-ipp-utils ipp-usb avahi-utils avahi-daemon'.split()
DRIVERS = ['printer-driver-' + n for n in
           'gutenprint hpcups postscript-hp brlaser fujixerox splix escpr foo2zjs'.split()]
PPDS = ['foomatic-db-compressed-ppds', 'openprinting-ppds']
VENDORS = {'Raspbian', 'Raspberry Pi Foundation', 'Raspberry Pi', 'Raspberry Pi Ltd', 'Debian'}
BLOCK = ('cups-browsed', 'system-config-printer-udev', 'linux-image', 'linux-headers', 'raspberrypi-bootloader',
         'raspi-firmware', 'raspberrypi-kernel', 'rpi-eeprom', 'initramfs-', 'grub-',
         'openssh-', 'network-manager', 'systemd-boot', 'shim-signed')
ENV = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C',
       'DEBIAN_FRONTEND': 'noninteractive', 'NEEDRESTART_MODE': 'l'}


class Refused(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Refused(reason)


def run(*argv, timeout=45):
    try:
        result = subprocess.run(argv, env=ENV, cwd='/', stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=timeout, encoding='utf8', errors='replace')
        return result.stdout.strip() if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def target():
    require(os.geteuid() == 0, 'apply needs sudo on the pinned Pi')
    mid = Path('/etc/machine-id').read_text().strip().lower()
    require(hashlib.sha256(('pi3ui:' + mid).encode()).hexdigest()[:16] == '55f0c641ababe2b3',
            'Wrong Pi identity')
    require(Path('/proc/device-tree/model').read_text().rstrip('\0\n ') ==
            'Raspberry Pi 3 Model B Plus Rev 1.3', 'Wrong board')
    require(struct.calcsize('P') == 4 and sys.byteorder == 'little'
            and run('dpkg', '--print-architecture') == 'armhf', 'Expected armhf')
    osinfo = dict(x.split('=', 1) for x in Path('/etc/os-release').read_text().splitlines() if '=' in x)
    require(osinfo.get('VERSION_CODENAME', '').strip('"') == 'trixie'
            and osinfo.get('ID', '').strip('"') in ('raspbian', 'debian'), 'Expected trixie')


def local_only(cups, ipp):
    for row in cups.splitlines():
        parts = row.partition('#')[0].lower().split()
        if not parts:
            continue
        key, value = parts[0], ' '.join(parts[1:])
        require(key not in ('port', 'include'), 'Check CUPS Port/Include manually')
        if key in ('listen', 'ssllisten'):
            require(value.startswith('/') or re.fullmatch(r'(?:localhost|127\.0\.0\.1|\[::1\]):\d+', value),
                    'CUPS needs local listeners only')
        if key in ('browsing', 'defaultshared'):
            require(value in ('off', 'false', 'no', '0'), 'CUPS sharing enabled')
    for row in ipp.splitlines():
        key, _, val = row.partition('#')[0].partition(';')[0].lower().partition('=')
        if key.strip() == 'interface':
            require(val.strip() == 'loopback', 'ipp-usb must stay on loopback')


def guard():
    def read(path):
        return path.read_text() if path.exists() else ''
    local_only(read(Path('/etc/cups/cupsd.conf')), read(Path('/etc/ipp-usb/ipp-usb.conf')))
    root = Path('/etc/apt')
    for path in [root / 'sources.list', *(root / 'sources.list.d').glob('*.list'),
                 *(root / 'sources.list.d').glob('*.sources')]:
        require(not re.search(r'(?im)^[^#\n]*\b(?:trusted|allow-insecure)\s*[:=]\s*(yes|true|1)\b',
                              read(path)), 'Forced trust in APT sources')
    require(run('dpkg', '--audit') == '', 'Pending dpkg work. Resolve separately.')


def select(cache):
    missing, unavailable = [], []
    names = CORE + DRIVERS
    if not any(cache.get(x) and cache[x].is_installed for x in PPDS + ['foomatic-db']):
        names += [next((x for x in PPDS if cache.get(x) and cache[x].candidate), PPDS[0])]
    for name in names:
        pkg = cache.get(name)
        if pkg and pkg.is_installed:
            continue
        (missing if pkg and pkg.candidate else unavailable).append(name)
    print('Missing, available:', ' '.join(missing) or '-')
    print('Unavailable:', ' '.join(unavailable) or '-')
    require(not set(CORE).intersection(unavailable), 'Unavailable core package')
    return missing


def validate(pkg):
    name = pkg.name
    require(pkg.marked_install and not pkg.is_installed and not pkg.marked_delete and
            not name.startswith(BLOCK), 'Blocked change: ' + name)
    v = pkg.candidate
    require(v and v.architecture in ('armhf', 'all'), 'Foreign architecture: ' + name)
    require(v.origins and all(o.trusted and o.origin in VENDORS for o in v.origins),
            'Untrusted or non-distro origin: ' + name)
    # apt.package.Origin does not expose codename on all trixie builds.
    files = v._cand.file_list
    require(files and all(f.codename in ('trixie', 'trixie-updates', 'trixie-security')
                          for f, _ in files), 'Non-trixie package: ' + name)
    return name, v.version


def prepare(cache, apply):
    require(not cache.broken_count and not cache.dpkg_journal_dirty, 'APT needs repair')
    missing = select(cache)
    if not missing:
        return
    result = run('apt-get', '-s', '--no-install-recommends', '--no-remove', '--no-upgrade',
                 'install', *missing, timeout=120)
    require(result is not None, 'APT dependency conflict. Review apt-get -s --no-install-recommends '
                                '--no-remove --no-upgrade install ' + ' '.join(missing))
    dry = {}
    for line in result.splitlines():
        require(not line.startswith(('Remv ', 'Purg ')), 'APT proposed removal')
        if line.startswith('Inst '):
            match = re.match(r'^Inst ([^: ]+)(?::armhf)? \(([^ )]+)', line)
            require(match, 'Upgrade, downgrade or foreign package: ' + line.split()[1])
            dry[match[1]] = match[2]
    for name in missing:
        cache[name].mark_install(auto_fix=True, auto_inst=True, from_user=True)
    require(not cache.broken_count, 'Dependency conflict')
    changes = dict(validate(pkg) for pkg in cache.get_changes())
    require(changes == dry and set(missing) <= changes.keys(), 'APT simulation differs from approved plan')
    print('New packages:', len(changes), 'download bytes:', cache.required_download,
          'disk bytes:', cache.required_space)
    for key in sorted(changes):
        print('+', key, changes[key])
    if apply:
        require(cache.commit(allow_unauthenticated=False), 'APT install failed. Verify dpkg status.')


def transaction(apply):
    if apply:
        target()
    guard()
    try:
        import apt
        import apt_pkg
    except ImportError:
        raise Refused('Need distro python3-apt under /usr/bin/python3')
    for key in ('APT::Install-Recommends', 'APT::Install-Suggests',
                'APT::Get::AllowUnauthenticated', 'Acquire::AllowInsecureRepositories'):
        apt_pkg.config.set(key, 'false')
    with closing(apt.Cache(memonly=True)) as cache:
        prepare(cache, apply)


def counts(raw):
    ids, canon = set(), set()
    for line in raw.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2:
            ids.add(parts[0])
            if re.search(r'(?i)\bcanon\b', parts[1]):
                canon.add(parts[0])
    return len(ids), len(canon)


def verify():
    installed = set()
    for name in CORE + DRIVERS + PPDS + ['foomatic-db', 'cups-browsed']:
        state = run('dpkg-query', '-W', '-f=${db:Status-Status} ${Version}', name)
        if state and state.startswith('installed '):
            installed.add(name)
        print(name, state or 'absent')
    for name in ('cups', 'ipp-usb', 'avahi-daemon', 'cups-browsed'):
        print(name + '.service', run('systemctl', 'is-active', name + '.service') or 'not active/unknown')
    groups = run('systemctl', 'show', 'pi3field.service', '-p', 'SupplementaryGroups', '--value') or ''
    try:
        lp = str(grp.getgrnam('lp').gr_gid)
        group_ok = bool({'lp', lp}.intersection(groups.split()))
    except KeyError:
        group_ok = False
    print('pi3field.service group lp:', 'configured' if group_ok else 'check V06 unit')
    raw = run('lpinfo', '-h', '127.0.0.1:631', '-m', timeout=90)
    total, canon = counts(raw or '')
    print('Local CUPS driver IDs:', total, 'Canon:', canon, '(driver entries, not physical models)'
          if raw is not None else '(unavailable, check CUPS and lpinfo)')
    require(set(CORE) <= installed, 'Missing core packages')
    require(total, 'No local CUPS driver entries')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('action', choices=('plan', 'apply', 'verify'))
    action = p.parse_args().action
    os.environ.clear()
    os.environ.update(ENV)
    try:
        if action != 'verify':
            transaction(action == 'apply')
        if action != 'plan':
            verify()
    except Refused as exc:
        print('STOP:', exc, file=sys.stderr)
        return 1
    except Exception as exc:
        print('STOP:', type(exc).__name__, 'check local APT/dpkg and permissions.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
