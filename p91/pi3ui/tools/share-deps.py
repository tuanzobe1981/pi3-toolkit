#!/usr/bin/env python3
"""Private SMB prerequisites. No package installs, unit changes or network listeners."""
import argparse
import fcntl
import hashlib
import importlib.util
import os
from pathlib import Path
import pwd
import re
import resource
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('pi08', Path(__file__).with_name('update-pi08.py'))
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)
v, require, Refused = ui.v4, ui.require, ui.Refused
ROOT = Path('/opt/pi3ui/share-v084')
CLIENT = 'usr/bin/rclone'
SERVER = ('usr/sbin/smbd', 'usr/bin/smbpasswd', 'usr/bin/testparm')
LIB = 'usr/lib/arm-linux-gnueabihf'
ENV = {'HOME':'/nonexistent', 'LC_ALL':'C', 'PATH':'/usr/sbin:/usr/bin:/sbin:/bin'}
APT = ['/usr/bin/apt-get', '-o', 'Acquire::AllowInsecureRepositories=false',
       '-o', 'Acquire::AllowDowngradeToInsecureRepositories=false',
       '-o', 'APT::Get::AllowUnauthenticated=false', '-o', 'Acquire::Retries=0',
       '-o', 'Acquire::http::Timeout=12', '-o', 'Acquire::https::Timeout=12']
MIB = 1024 * 1024
FAIL = (OSError, ValueError, KeyError, Refused, subprocess.SubprocessError, tarfile.TarError)


def limits():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (192*MIB, 192*MIB))


def run(argv, *, cwd='/', account='nobody', timeout=12, env=None, output=subprocess.PIPE, codes=(0,)):
    who = pwd.getpwnam(account)
    require(who.pw_uid != 0, 'Unprivileged account required')
    p = subprocess.run(argv, timeout=timeout, cwd=cwd, env=env or ENV,
                       stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.DEVNULL,
                       user=who.pw_uid, group=who.pw_gid, extra_groups=[], preexec_fn=limits)
    require(p.returncode in codes, 'Utility unavailable')
    return (p.stdout or b'').decode('utf8','replace')


def usable(root, client):
    try:
        for rel in (CLIENT,) if client else SERVER:
            path = root / rel
            v.directory(path.parent)
            st = path.lstat()
            require(stat.S_ISREG(st.st_mode) and st.st_uid == v.OWNER and
                    st.st_mode & 0o6022 == 0 and st.st_mode & 1, 'Unsafe executable')
        env = dict(ENV)
        if client:
            env['RCLONE_CONFIG'] = '/dev/null'
            help_text = run([str(root / CLIENT), 'help', 'backend', 'smb'], env=env)
            return '--smb-host' in help_text and '--smb-user' in help_text
        if root != Path('/'):
            for folder in (root / LIB, root / LIB / 'samba'):
                v.directory(folder)
            env['LD_LIBRARY_PATH'] = str(root / LIB) + ':' + str(root / LIB / 'samba')
        smbd, passwd, testparm = (str(root / rel) for rel in SERVER)
        # Only version/help. Never start a service, load a share or change a password.
        first = run([smbd, '--version'], env=env).strip()
        second = run([testparm, '--version'], env=env).strip()
        run([passwd, '-h'], env=env, codes=(0, 1))
        return first.startswith('Version 4.') and first == second
    except FAIL:
        return False


def packages(client):
    # Use the device's existing package indexes. Simulation cannot change dpkg.
    wanted = ['rclone'] if client else ['samba','samba-common-bin']
    plan = run(APT + ['-s','--no-install-recommends','--no-upgrade','--no-remove',
                      'install', *wanted], account='_apt', timeout=45)
    selected = {}
    for line in plan.splitlines():
        require(not line.startswith(('Remv ', 'Purg ')), 'Unexpected removal')
        if not line.startswith('Inst '):
            continue
        m = re.fullmatch(r'Inst ([a-z0-9][a-z0-9+.-]*)(?::armhf)? \(([a-zA-Z0-9.+:~-]+) .+ \[(armhf|all)\]\)', line)
        require(m is not None, 'Unexpected plan or upgrade')
        name, version, arch = m.groups()
        if name in wanted or (not client and (name == 'samba-libs' or name.startswith('lib'))):
            require(name not in ('libc6','libc-bin') and name not in selected, 'Unexpected dependency')
            selected[name] = version
    require(set(wanted) <= selected.keys() and len(selected) <= 24, 'Missing dependency plan')
    return selected


def download(folder, package, version, checked):
    spec = package + '=' + version
    metadata = run(['/usr/bin/apt-cache', 'show', spec], account='_apt')
    hashes = set(re.findall('^SHA256: ([a-f0-9]{64})$', metadata, re.M))
    require(len(hashes)==1, 'No unique package digest')
    # No apt install, update, maintainer scripts, triggers or service management.
    run(APT + ['download', spec], cwd=folder, account='_apt', timeout=100)
    files = list(folder.glob('*.deb'))
    require(len(files)==1, 'Missing archive')
    path = files[0]
    st = path.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and 0 < st.st_size < 96*MIB,
            'Unexpected archive')
    # Hash the bytes copied to a separate root-controlled directory. Never
    # reopen the unprivileged downloader's file after verifying its digest.
    fd = os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as source, checked.open('xb') as target:
        require(os.path.samestat(st, os.fstat(fd)), 'Package changed')
        h = hashlib.sha256()
        for block in iter(lambda: source.read(MIB), b''):
            h.update(block)
            target.write(block)
            require(target.tell()<=st.st_size, 'Package grew')
        os.fchmod(target.fileno(),0o644)
    require(h.hexdigest() in hashes, 'Wrong archive digest')
    return checked


def unpack(stream, dest, client):
    # Filter the tar stream. No tar extractall, config, unit, script, special file
    # or untrusted symlink can enter the private tree.
    with tarfile.open(fileobj=stream, mode='r|') as entries:
        for member in entries:
            name = member.name.removeprefix('./')
            binary = name in ((CLIENT,) if client else SERVER)
            if not binary:
                if client or not re.fullmatch(LIB+r'/(?:[a-zA-Z0-9._+-]+/)*[a-zA-Z0-9._+-]+\.so(?:\.[a-zA-Z0-9._+-]+)?',name):
                    continue
            require(all(c not in ('','.','..') for c in name.split('/')), 'Unsafe path')
            path = dest/name
            path.parent.mkdir(parents=True,exist_ok=True)
            if member.issym() and not binary:
                # Only a SONAME alias next to its target. No absolute or parent path.
                require(re.fullmatch(r'[a-zA-Z0-9._+-]+\.so(?:\.[a-zA-Z0-9._+-]+)?',
                                     member.linkname), 'Unsafe link')
                path.symlink_to(member.linkname)
                continue
            require(member.isfile() and 52 <= member.size <= 120*MIB, 'Unexpected library')
            with entries.extractfile(member) as source, path.open('xb') as target:
                header = source.read(52)
                require(header[:7]==b'\x7fELF\x01\x01\x01' and header[18:20]==b'\x28\x00',
                        'Expected 32-bit ARM binary')
                target.write(header)
                shutil.copyfileobj(source,target,1024*1024)
                target.flush()
                os.fchmod(target.fileno(),0o755 if binary else 0o644)
                os.fsync(target.fileno())


def stage(dest, client):
    require(shutil.disk_usage(dest.parent).free > 640*MIB, 'Insufficient staging space')
    user = pwd.getpwnam('_apt')
    require(user.pw_uid != 0, 'Unexpected apt account')
    dest.mkdir(mode=0o755)
    if not client:
        (dest/LIB/'samba').mkdir(parents=True)
    for name, version in packages(client).items():
        with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
            os.chown(folder,user.pw_uid,user.pw_gid)
            path = download(Path(folder),name,version,dest.parent/(name+'.deb'))
            with tempfile.TemporaryFile(dir=dest.parent) as stream:
                # Run the decompressor unprivileged. No package script execution.
                run(['/usr/bin/dpkg-deb','--fsys-tarfile',str(path)],
                    account='_apt',output=stream,timeout=90)
                stream.seek(0)
                unpack(stream,dest,client)
            path.unlink()
    for path in dest.rglob('*'):
        if path.is_symlink():
            require(path.resolve(strict=True).parent == path.parent and path.is_file(), 'Unresolved SONAME')
    require(usable(dest, client), 'Private program check failed')


def verified(pin, manifest_pin):
    data = v.read(v.STAGE/'SHA256SUMS',staged=True)
    require(v.digest(data)==manifest_pin,'Wrong manifest digest')
    lines = data.decode().splitlines()
    for name in ('tools/share-deps.py','tools/update-pi08.py','tools/update-pi06.py',
                 'tools/update-pi04.py','apps/storage.py','apps/publish.py'):
        digest = v.digest(v.read(v.STAGE/name,staged=True))
        require(lines.count(digest+'  '+name)==1,'Unverified staged utility')
    binary = ui.installed()
    require(v.digest(binary)==pin,'Wrong installed UI digest')
    v.armhf(binary)
    offset = binary.find(b'PI3UI-V091-CONNECT\0')
    require(offset > 0 and not re.match(rb'[A-Za-z0-9_-]',binary[offset-1:offset])
            and b'PI3UI-V083-AI\0' not in binary and b'PI3UI-V084-AI\0' not in binary
            and b'PI3UI-V090-CONNECT\0' not in binary
            and b'first home frame sent' in binary,'Wrong UI generation')
    return ui.running_ui()


def inspect():
    return tuple('system' if usable(Path('/'),client) else
                 'private' if usable(ROOT,client) else 'missing' for client in (True,False))


def update(action,pin,manifest_pin):
    require(action in ('plan','apply'),'Invalid command')
    identity = verified(pin,manifest_pin)
    state = inspect()
    if action=='apply' and 'missing' in state and not os.path.lexists(ROOT):
        with tempfile.TemporaryDirectory(prefix='.share-stage-',dir=ROOT.parent) as tmp:
            work = Path(tmp)
            work.chmod(0o755)
            tree = work/'ready'
            for index,name in enumerate(('client','server')):
                if state[index] != 'missing':
                    continue
                part = work/name
                try:
                    stage(part,index==0)
                except FAIL:
                    print('PARTIAL',name,'private package unavailable or check failed')
                    continue
                if not tree.exists():
                    part.rename(tree)
                elif index==1:
                    # The only earlier successful part is the stand-alone client.
                    (tree/CLIENT).rename(part/CLIENT)
                    tree = part
            if tree.exists():
                require(verified(pin,manifest_pin)==identity and not os.path.lexists(ROOT),
                        'UI or dependency tree changed')
                tree.rename(ROOT)
                v.sync_dir(ROOT.parent)
        state = inspect()
    require(verified(pin,manifest_pin)==identity,'UI changed')
    print('SMB',action,'client='+state[0],'server='+state[1],'listener_not_tested')
    # Private Samba may rely on host module paths. Version checks alone cannot
    # certify authentication or data transfer and must never start a listener.
    if 'missing' in state or state[1]=='private':
        print('PARTIAL SMB runtime not fully verified')
        return 3
    print('READY SMB prerequisites only')
    return 0


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=('plan','apply'))
    cli.add_argument('--sha256',dest='pin',required=True)
    cli.add_argument('--manifest-sha256',dest='manifest_pin',required=True)
    args=cli.parse_args()
    v.check_pi()
    v.directory(ROOT.parent)
    fd=os.open(ROOT.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    old=os.umask(0o022)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return update(**vars(args))
    finally:
        os.umask(old)
        os.close(fd)


if __name__=='__main__':
    try:
        sys.exit(main())
    except FAIL:
        sys.exit('REFUSED SMB prerequisite check')
