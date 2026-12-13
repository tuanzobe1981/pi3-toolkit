"""Local Android update signing. No downloads, key creation or remote signing."""
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
from zipfile import BadZipFile, ZipFile

CERT_SHA256 = '6d8392d5493c24c315534bc7e0d6f4385a64b472e5f5e203b05f82f9afaaaac5'
OUTPUT = 'PiConnect-09.1-R4.apk'
_ALIAS = 'androiddebugkey'
_FILES = ('META-INF/com/android/build/gradle/app-metadata.properties', 'classes.dex',
          'classes2.dex', 'assets/app.js', 'assets/index.html', 'assets/style.css',
          'AndroidManifest.xml', 'res/drawable-nodpi-v4/qt.webp',
          'res/xml/accessory_filter.xml', 'resources.arsc')
# Aggregate of the R4 dex files, unchanged resources and 904 manifest.
_FIXED = '080bace559b45efe90cdfce7f0a70437376ae9cbf8aec4004b2ae0f6ee7727f1'


class _Skip(Exception):
    pass


def _payload(data, unsigned):
    """Allow exactly this package and three updateable web assets."""
    if not 0 < len(data) <= 2**21:
        raise _Skip('invalid_apk')
    with ZipFile(BytesIO(data)) as apk:
        if (tuple(apk.namelist()) != _FILES or apk.comment or
                sum(i.file_size for i in apk.infolist()) > 2**22):
            raise _Skip('invalid_apk_layout')
        fixed, all_files = sha256(), sha256()
        end = 0
        for i in apk.infolist():
            n, k = struct.unpack_from('<HH', data, i.header_offset+26)
            start = i.header_offset+30+n+k
            if i.header_offset != end or i.flag_bits or (i.compress_type == 0 and start % 4):
                raise _Skip('invalid_apk_layout')
            end = start+i.compress_size
            body = apk.read(i)
            digest = sha256(body).digest()
            all_files.update(digest)
            if i.filename.startswith('assets/'):
                if not body.decode('utf-8').strip():
                    raise _Skip('empty_asset')
            else:
                fixed.update(digest)
        if unsigned and end != apk.start_dir:
            raise _Skip('unexpected_signing_block')
        if fixed.hexdigest() != _FIXED:
            raise _Skip('unexpected_android_code_or_resources')
        return all_files.digest()


def _paths(*names):
    for name in names:
        val = os.getenv(name, '').strip('" ')
        if val and Path(val).is_absolute() and not val.startswith(('\\\\', '//')):
            yield Path(val)


def _path_bins():
    for item in os.getenv('PATH', '').split(os.pathsep):
        name = item.strip('" ')
        if name and Path(name).is_absolute() and not name.startswith(('\\\\', '//')):
            yield Path(name)


def _version(path):
    return tuple(map(int, re.findall(r'\d+', str(path))[:12]))


def _java_bins(home):
    for jdk in _paths('JAVA_HOME', 'JDK_HOME', 'STUDIO_JDK'):
        yield jdk / 'bin'
    for base in _paths('ProgramFiles', 'ProgramW6432'):
        yield base / 'Android/Android Studio/jbr/bin'
        for vendor in ('Java', 'Eclipse Adoptium', 'Microsoft'):
            yield from sorted((base / vendor).glob('jdk*/bin'), key=_version, reverse=True)
    for base in _paths('LOCALAPPDATA'):
        yield base / 'Programs/Android Studio/jbr/bin'
        yield base / 'Programs/Android/Android Studio/jbr/bin'
    for base in (*_paths('GRADLE_USER_HOME'), home / '.gradle'):
        yield from sorted((base / 'jdks').glob('*/bin'), key=_version, reverse=True)
    yield from sorted((home / '.jdks').glob('*/bin'), key=_version, reverse=True)
    for folder in _path_bins():
        if folder.name.lower() == 'bin':
            yield folder


def _jars(home):
    roots = [*_paths('ANDROID_SDK_ROOT', 'ANDROID_HOME'),
             *(base / 'Android/Sdk' for base in _paths('LOCALAPPDATA')),
             home / 'AppData/Local/Android/Sdk', home / 'Android/Sdk']
    for root in dict.fromkeys(roots):
        folders = sorted((root / 'build-tools').glob('*'), key=_version, reverse=True)
        for folder in folders:
            yield folder / 'lib/apksigner.jar'
    for folder in _path_bins():
        if folder.parent.name.lower() == 'build-tools':
            yield folder / 'lib/apksigner.jar'
    # Only the specific Android tool coordinates. A library-only apksig
    # jar cannot act as the CLI. Never execute random files from Downloads.
    for cache in (*_paths('GRADLE_USER_HOME'), home / '.gradle'):
        root = cache / 'caches/modules-2/files-2.1/com.android.tools.build'
        for name in ('apksigner', 'apksig'):
            yield from sorted((root / name).glob('*/*/apksig*.jar'), key=_version, reverse=True)


def _has_cli(path):
    if not path.is_file():
        return False
    try:
        with ZipFile(path) as jar:
            return 'com/android/apksigner/ApkSignerTool.class' in jar.namelist()
    except (BadZipFile, OSError):
        return False


def _run(cmd, cwd, reason, answers=0):
    from getpass import getpass
    answer = (getpass('Keystore: ') + '\n').encode() if answers else b''
    # Never put keystore data in command arguments, diagnostics or results.
    env = {k: v for k, v in os.environ.items() if k.upper() not in
           ('JAVA_TOOL_OPTIONS', 'JDK_JAVA_OPTIONS', '_JAVA_OPTIONS', 'CLASSPATH')}
    proc = subprocess.run(list(map(str, cmd)), cwd=cwd, env=env,
                          input=answer*answers, timeout=40,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if proc.returncode:
        raise _Skip(reason)
    return proc.stdout


def _sign(unsigned, folder):
    expected = _payload(unsigned, True)
    home = next(_paths('USERPROFILE'), None)
    if not home:
        raise _Skip('missing_windows_profile')
    key = home / '.android/debug.keystore'
    if not key.is_file() or key.is_symlink():
        raise _Skip('missing_original_debug_keystore')
    cli = next((p for p in _jars(home) if _has_cli(p)), None)
    if not cli:
        raise _Skip('missing_android_apksigner')
    jdk = next((p for p in _java_bins(home)
                if (p / 'java.exe').is_file() and (p / 'keytool.exe').is_file()), None)
    if not jdk:
        raise _Skip('missing_java_or_keytool')
    target = folder / OUTPUT
    with tempfile.TemporaryDirectory(prefix='pi3-apk-') as tmp:
        cert = _run([jdk / 'keytool.exe', '-exportcert', '-alias', _ALIAS, '-keystore', key],
                    tmp, 'cannot_read_debug_certificate', 1)
        if sha256(cert).hexdigest() != CERT_SHA256:
            raise _Skip('certificate_mismatch')
        tool = [jdk / 'java.exe', '-Duser.language=en', '-Duser.country=US',
                '-cp', cli, 'com.android.apksigner.ApkSignerTool']
        src, dest = Path(tmp) / 'unsigned.apk', Path(tmp) / 'signed.apk'
        src.write_bytes(unsigned)
        if target.is_symlink():
            raise _Skip('output_conflict')
        if target.exists():
            if not target.is_file() or target.stat().st_size > 2**21:
                raise _Skip('output_conflict')
            dest.write_bytes(target.read_bytes())
        else:
            _run([*tool, 'sign', '--ks', key, '--ks-key-alias', _ALIAS,
                  '--ks-pass', 'stdin', '--key-pass', 'stdin',
                  '--v1-signing-enabled', 'false', '--v2-signing-enabled', 'true',
                  '--out', dest, src], tmp, 'signing_failed', 2)
        check = _run([*tool, 'verify', '--verbose', '--print-certs', dest],
                     tmp, 'apk_verification_failed').decode('utf-8', 'replace')
        pins = re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]{64})\s*$', check, re.M)
        if len(pins) != 1 or pins[0].lower() != CERT_SHA256:
            raise _Skip('signed_certificate_mismatch')
        if not re.search(r'^Verified using v2 scheme [^\r\n]*: true\s*$', check, re.M):
            raise _Skip('apk_v2_not_verified')
        signed = dest.read_bytes()
        if _payload(signed, False) != expected:
            raise _Skip('signed_content_mismatch')
    # Publish only a fully verified copy. Never overwrite a different APK.
    folder.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=folder, prefix='pi3-apk-') as tmp:
            staged = Path(tmp) / OUTPUT
            staged.write_bytes(signed)
            if os.name == 'nt':
                staged.rename(target)  # Windows fails if target already exists.
            else:
                os.link(staged, target)
    if target.is_symlink() or target.stat().st_size != len(signed) or target.read_bytes() != signed:
        raise _Skip('output_conflict')
    return dict(apk_result='VERIFIED', apk_sha256=sha256(signed).hexdigest(),
                apk_cert_sha256=CERT_SHA256)


def sign(unsigned_bytes: bytes, output_dir: Path) -> dict:
    """A signing failure never blocks the independent Pi installation."""
    try:
        return _sign(unsigned_bytes, Path(output_dir).absolute())
    except _Skip as exc:
        return dict(apk_result='SKIPPED', apk_reason=str(exc))
    except subprocess.TimeoutExpired:
        return dict(apk_result='SKIPPED', apk_reason='tool_timeout')
    except Exception:
        return dict(apk_result='SKIPPED', apk_reason='invalid_apk_or_local_tool_error')
