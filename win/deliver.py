"""Windows transport for the Pi 3B+ release. One SSH session, no retries."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import datetime,secrets,zipfile


_CONFIG = Path(r"C:\pi3-example\pi3-open-ssh.conf")
_ALIAS = "pi3-example"
_NAME = "PI3-09.1-R4.zip"
_RESULT = "PI3-09.1-R4-result.json"
_MAX_ARCHIVE = 128 * 1024**2
_MAX_RESULT = 4096

# Executed by the existing unprivileged account on the verified destination.
# The only data on SSH stdin is the archive. Do not execute it until the file
# has been both flushed and read back. Keep the installer alive across a hangup.
_RECEIVE = r'''
import hashlib, os, signal, subprocess, sys, tempfile
from pathlib import Path

mode, expected, size = sys.argv[1:]
size = int(size)
os.umask(0o077)

def check(ok, why):
    if not ok:
        raise SystemExit('PI3_R4_' + why)

check(os.geteuid() != 0, 'USER')
mid = Path('/etc/machine-id').read_text().strip().lower()
check(hashlib.sha256(('pi3ui:' + mid).encode()).hexdigest()[:16] == '55f0c641ababe2b3'
      and Path('/proc/device-tree/model').read_text().rstrip('\0\n ') == 'Raspberry Pi 3 Model B Plus Rev 1.3', 'TARGET')
check(mode in ('install', 'status', 'rollback') and 0 < size <= 134217728, 'INPUT')
base = Path('/var/tmp')
check(base.resolve(strict=True) == base and base.is_dir(), 'STAGE')

with tempfile.TemporaryDirectory(dir=base, prefix='pi3-r4-') as folder:
    dest = Path(folder) / 'PI3-09.1-R4.zip'
    with dest.open('xb') as out:
        remaining = size
        while remaining:
            part = sys.stdin.buffer.read(min(remaining, 262144))
            check(part, 'TRANSFER')
            out.write(part)
            remaining -= len(part)
        check(not sys.stdin.buffer.read(1), 'TRANSFER')
        out.flush()
        os.fsync(out.fileno())
    sha = hashlib.sha256()
    with dest.open('rb') as src:
        for part in iter(lambda: src.read(262144), b''):
            sha.update(part)
    check(sha.hexdigest() == expected and dest.stat().st_size == size, 'SHA256')
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    p = subprocess.run(['/usr/bin/python3', '-I', '-B', str(dest), mode],
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

# The ZIP is gone even if stdout has been closed by a disconnected client.
sys.stdout.buffer.write(p.stdout)
sys.stderr.buffer.write(p.stderr[-4096:])
sys.exit(p.returncode)
'''


def _ssh():
    # Never run an ssh.exe found next to the downloaded ZIP.
    windows = Path(os.environ.get('SystemRoot', r'C:\Windows'))
    for folder in ('Sysnative', 'System32'):
        exe = windows / folder / 'OpenSSH' / 'ssh.exe'
        if exe.is_file():
            return str(exe)
    raise FileNotFoundError('Windows OpenSSH')


def _command(mode, digest, size):
    remote = shlex.join(['/usr/bin/python3', '-I', '-B', '-c', _RECEIVE,
                         mode, digest, str(size)])
    return [_ssh(), '-T', '-F', str(_CONFIG),
            '-o', 'StrictHostKeyChecking=yes', '-o', 'UpdateHostKeys=no',
            '-o', 'BatchMode=yes', '-o', 'PreferredAuthentications=publickey',
            '-o', 'ForwardAgent=no', '-o', 'ClearAllForwardings=yes',
            '-o', 'ControlPath=none', '-o', 'ConnectionAttempts=1',
            '-o', 'ConnectTimeout=20', '-o', 'ServerAliveInterval=20',
            '-o', 'ServerAliveCountMax=5', _ALIAS, remote]


def _note(line):
    print(line, file=sys.stderr, flush=True)


def _save(archive, data):
    name='PI3-R4-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+secrets.token_hex(3)+'.json'
    try:
        with archive.with_name(name).open('xb') as f:f.write(data)
        _note('REPORT='+name)
    except OSError:_note('Khong ghi duoc bao cao. Luu dong JSON tren man hinh.')
    return name

def _android(archive):
    try:
        from signapk import sign
        with zipfile.ZipFile(archive) as z:
            apk=z.read('data/android-unsigned.apk')
        return sign(apk,archive.parent)
    except Exception as e:
        return {'apk_result':'SKIPPED','apk_reason':'sign_'+type(e).__name__}

def main(archive: Path, mode: str) -> int:
    start=datetime.datetime.now(datetime.timezone.utc)
    report=dict(release='09.1-R4',mode=mode,code=2,result='STOP',started=start.isoformat(),
                actual_android='NOT_TESTED',dual_display='NOT_TESTED',on_pi_simulation=False,
                android_target='0.9.4 (904)',browser_runtime='NOT_OPENED',drive_upload='PENDING_CODEX')
    def finish(reason=None,**details):
        report.update(details)
        if reason:report['reason']=reason
        report['finished']=datetime.datetime.now(datetime.timezone.utc).isoformat()
        raw=json.dumps(report,ensure_ascii=True)
        print(raw,flush=True)
        _save(archive,(raw+'\n').encode('ascii'))
        return report['code']
    if os.name!='nt' or mode not in ('install','status','rollback','apk'):return finish('wrong_platform_or_mode')
    try:
        if not archive.is_file() or not 0<archive.stat().st_size<=_MAX_ARCHIVE:return finish('invalid_archive')
        data=archive.read_bytes()
        digest=hashlib.sha256(data).hexdigest()
        report.update(archive_sha256=digest,archive_bytes=len(data))
        if mode in ('install','apk'):report.update(_android(archive))
        if mode=='apk':
            complete=report.get('apk_result')=='VERIFIED'
            return finish(code=0 if complete else 2,result='APK_VERIFIED' if complete else 'APK_NOT_SIGNED')
        if not _CONFIG.is_file():return finish('ssh_profile_missing')
        cmd=_command(mode,digest,len(data))
    except OSError:return finish('archive_or_ssh_unavailable')
    _note('Pi 3B+ | '+mode+' | SHA-256 '+digest)
    try:
        p=subprocess.run(cmd,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    except (OSError,KeyboardInterrupt):return finish('no_ssh_result_use_status')
    report['ssh_exit']=p.returncode
    if p.returncode==255:return finish('ssh_interrupted_use_status')
    for token in ('USER','TARGET','STAGE','TRANSFER','SHA256'):
        if ('PI3_R4_'+token).encode() in p.stderr.splitlines():return finish('receiver_'+token)
    try:
        raw=p.stdout.strip()
        if len(p.stdout)>_MAX_RESULT or len(raw.splitlines())!=1:raise ValueError
        result=json.loads(raw.decode('ascii'))
        if (not isinstance(result,dict) or result.get('release')!='09.1-R4'
                or not isinstance(result.get('result'),str) or p.returncode not in (0,2,3,4)
                or type(result.get('code')) is not int or result['code']!=p.returncode):
            raise ValueError
    except (ValueError,RecursionError):return finish('invalid_response_use_status')
    if p.returncode==0:
        from pins import UI_PIN,PINS
        evidence=result.get('browser_packages')
        if (not isinstance(evidence,dict) or evidence.get('package')!='chromium-headless-shell'
                or result.get('browser_result') not in ('PURGED','ALREADY_ABSENT')
                or evidence.get('browser_result')!=result['browser_result']
                or evidence.get('dpkg_status')!='absent'
                or any(evidence.get(k) is not False for k in
                       ('browser_service','browser_socket','binary_present','web_api','web_files'))):
            return finish('browser_removal_not_verified')
        if (result.get('result') not in ('VERIFIED','ALREADY_VERIFIED')
                or result.get('ui_sha256')!=UI_PIN or result.get('https')!=401
                or result.get('api_sha256')!=PINS['connect/api.py'] or result.get('browser_socket') is not False
                or result.get('services')!='VERIFIED' or not result.get('job')):
            return finish('mismatched_status_review')
    report.update(result)
    return finish()
