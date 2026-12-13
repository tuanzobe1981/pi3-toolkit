"""Build Android 904 from source and the pinned 903 signed resource package.

Run python3 -B make_android.py PiConnect-09.1-R3.apk --android-jar <android.jar>
--d8-jar <d8.jar>. Use JDK 21, Android platform 36 revision 2, build-tools
35.0.0. Both JARs can also be resolved from ANDROID_HOME or ANDROID_SDK_ROOT.
The output is unsigned. Keep the existing APK signing key on the Windows host.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import zipfile
import zlib

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'p91/android/app/src/main'
OUTPUT = ROOT / 'dist/android-unsigned.apk'
BASE = '0b8301a2156a0aebc18cd60f6853e4b32a6bb3f9579c4ab9d664e0858c3cd650'
CERT = '6d8392d5493c24c315534bc7e0d6f4385a64b472e5f5e203b05f82f9afaaaac5'
ASSETS = ('assets/app.js', 'assets/index.html', 'assets/style.css')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def signer(apk, end):
    """Read the first X.509 certificate from this known APK v2 signing block."""
    def qword(p):
        return struct.unpack_from('<Q', apk, p)[0]

    def item(p):
        n = struct.unpack_from('<I', apk, p)[0]
        return p + 4, p + 4 + n

    if apk[end-16:end] != b'APK Sig Block 42':
        raise ValueError('Missing base signing block')
    p = end - qword(end - 24) - 8
    if qword(p) != qword(end - 24):
        raise ValueError('Invalid base signing block')
    p += 8
    while p < end - 24:
        size = qword(p)
        if struct.unpack_from('<I', apk, p+8)[0] == 0x7109871a:
            signers, _ = item(p+12)
            single, _ = item(signers)
            signed_data, _ = item(single)
            _, certs_field = item(signed_data)
            certs, _ = item(certs_field)
            start, stop = item(certs)
            return sha(apk[start:stop])
        p += size + 8
    raise ValueError('Missing APK v2 certificate')


def manifest(data):
    # This is a fixed binary XML layout, safe only for the exact base digest.
    # String pool index 23 is versionName. Attribute 11 is the versionCode
    # integer in the root manifest element. Keep the XML offsets unchanged.
    old_name = '0.9.3'.encode('utf-16-le')
    if (data[896:906] != old_name or
            struct.unpack_from('<IIIHBBI', data, 2640) != (45, 11, 0xffffffff, 8, 0, 16, 903) or
            struct.unpack_from('<IIIHBBI', data, 2660) != (45, 12, 23, 8, 0, 3, 23)):
        raise ValueError('Unexpected AndroidManifest layout')
    out = bytearray(data)
    struct.pack_into('<I', out, 2656, 904)
    out[896:906] = '0.9.4'.encode('utf-16-le')
    return bytes(out)


def compile_java(android_jar, d8_jar):
    sources = sorted((SOURCE / 'java').rglob('*.java'))
    if not sources or not android_jar.is_file() or not d8_jar.is_file():
        raise ValueError('Java sources, android.jar and d8.jar are required')
    with tempfile.TemporaryDirectory() as work:
        directory = Path(work)
        out = directory / 'classes'
        dex = directory / 'dex'
        out.mkdir()
        dex.mkdir()
        # R classes already exist in the signed package's first DEX. The
        # resource table is unchanged. Never package the compile-only stub.
        stub = directory / 'R.java'
        stub.write_text('package vn.quoctuan.piconnect; public final class R {'
                        'public static final class drawable {public static final int qt=0x7f010000;}}',
                        encoding='ascii')
        subprocess.run(['java', '-m', 'jdk.compiler/com.sun.tools.javac.Main',
                        '-encoding', 'UTF-8', '-source', '8', '-target', '8',
                        '-Xlint:-options', '-proc:none', '-g:none', '-classpath', str(android_jar),
                        '-d', str(out), str(stub), *map(str, sources)], check=True)
        program = directory / 'program.jar'
        with zipfile.ZipFile(program, 'w') as jar:
            for path in sorted(out.rglob('*.class')):
                if path.name == 'R.class' or path.name.startswith('R$'):
                    continue
                jar.writestr(zipfile.ZipInfo(path.relative_to(out).as_posix()), path.read_bytes())
        subprocess.run(['java', '-cp', str(d8_jar), 'com.android.tools.r8.D8',
                        '--min-api', '26', '--lib', str(android_jar), '--thread-count', '1',
                        '--output', str(dex), str(program)], check=True)
        if list(dex.glob('*.dex')) != [dex / 'classes.dex']:
            raise ValueError('Expected a single application DEX')
        data = (dex / 'classes.dex').read_bytes()
        if (data[:8] != b'dex\n038\x00' or struct.unpack_from('<I', data, 32)[0] != len(data)
                or zlib.adler32(data[12:]) != struct.unpack_from('<I', data, 8)[0]
                or hashlib.sha1(data[32:]).digest() != data[12:32]
                or not all(x in data for x in (b'openBrowser', b'com.android.chrome',
                                              b'Landroid/webkit/JavascriptInterface;',
                                              b'Lvn/quoctuan/piconnect/MainActivity;',
                                              b'Lvn/quoctuan/piconnect/Bridge$Api;'))):
            raise ValueError('Invalid or incomplete DEX')
        return data


def build(path, android_jar, d8_jar):
    base = Path(path).read_bytes()
    if sha(base) != BASE:
        raise ValueError('Wrong 0.9.3 base APK digest')
    contents = {}
    dest = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(base)) as src, zipfile.ZipFile(dest, 'w') as target:
        if signer(base, src.start_dir) != CERT:
            raise ValueError('Unexpected 0.9.3 signing certificate')
        dex = compile_java(android_jar, d8_jar)
        # Rebuilding the ZIP excludes the old APK signing block. The pinned
        # base has no JAR signatures. Preserve its Gradle metadata.
        for orig in src.infolist():
            name = orig.filename
            body = src.read(orig)
            if name in ASSETS:
                body = (SOURCE / name).read_bytes()
                if not body.decode('utf-8').strip():
                    raise ValueError('Empty Android asset')
            elif name == 'AndroidManifest.xml':
                body = manifest(body)
            elif name == 'classes2.dex':
                body = dex
            contents[name] = body
            entry = zipfile.ZipInfo(name, orig.date_time)
            entry.create_system = orig.create_system
            entry.external_attr = orig.external_attr
            if orig.compress_type == zipfile.ZIP_STORED:
                # Android's 0xd935 extra field holds alignment and padding.
                offset = dest.tell() + 30 + len(name.encode('utf-8'))
                pad = -(offset + 6) % 4
                entry.extra = struct.pack('<HHH', 0xd935, 2 + pad, 4) + bytes(pad)
            target.writestr(entry, body, orig.compress_type, compresslevel=9)
    data = dest.getvalue()
    with zipfile.ZipFile(io.BytesIO(data)) as result:
        if (result.namelist() != list(contents) or not set(ASSETS) <= contents.keys()
                or data[result.start_dir-16:result.start_dir] == b'APK Sig Block 42'):
            raise ValueError('Unexpected unsigned APK layout')
        for entry in result.infolist():
            n, k = struct.unpack_from('<HH', data, entry.header_offset+26)
            if entry.compress_type == zipfile.ZIP_STORED and (entry.header_offset+30+n+k) % 4:
                raise ValueError('Unaligned Android resource')
            if result.read(entry) != contents[entry.filename]:
                raise ValueError('APK content verification failed')
    return data, sha(dex)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    sdk = Path(os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT') or '.')
    cli.add_argument('base', type=Path, help='Original signed Pi Connect 0.9.3 APK')
    cli.add_argument('--android-jar', type=Path, default=sdk/'platforms/android-36/android.jar')
    cli.add_argument('--d8-jar', type=Path, default=sdk/'build-tools/35.0.0/lib/d8.jar')
    args = cli.parse_args()
    image, dex_digest = build(args.base, args.android_jar, args.d8_jar)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    if args.base.resolve() == OUTPUT.resolve():
        cli.error('Keep the original APK separate')
    OUTPUT.write_bytes(image)
    print(json.dumps(dict(apk_result='UNSIGNED', apk_sha256=sha(image), base_cert_sha256=CERT,
                          classes2_sha256=dex_digest, versionCode=904, versionName='0.9.4')))
