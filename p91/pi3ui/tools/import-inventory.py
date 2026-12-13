#!/usr/bin/env python3
"""Validate a private local CSV and optionally replace the Pi's passive inventory."""
import argparse
import csv
from datetime import datetime
import fcntl
import hashlib
import io
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import tempfile
import unicodedata

HEADER = ('mac', 'name', 'kind', 'vendor', 'os', 'services', 'date')
LIMITS = (17, 63, 47, 63, 79, 127, 16)
MAX_ROWS = 256
MAX_BYTES = 256 * 1024
TARGET = Path('/var/lib/pi3ui/inventory.tsv')
BACKUPS = Path('/var/backups/pi3ui')
OWNER = (0, 0)
FINGERPRINT = '55f0c641ababe2b3'
BOARD = 'Raspberry Pi 3 Model B Plus Rev 1.3'


class Invalid(Exception):
    pass


def require(ok, msg):
    if not ok:
        raise Invalid(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def mac(text):
    require(re.fullmatch(r'(?i)(?:[a-f0-9]{12}|(?:[a-f0-9]{2}:){5}[a-f0-9]{2}|'
                         r'(?:[a-f0-9]{2}-){5}[a-f0-9]{2}|(?:[a-f0-9]{4}\.){2}[a-f0-9]{4})', text),
            'MAC sai định dạng')
    b = bytes.fromhex(re.sub('[:.-]', '', text))
    require(any(b) and not b[0] & 1, 'MAC rỗng, đa hướng hoặc quảng bá')
    return b.hex(':').upper()


def field(value):
    require(not any(unicodedata.category(ch) in ('Cc', 'Cf', 'Cs', 'Zl', 'Zp')
                    for ch in value), 'có ký tự điều khiển, xuống dòng hoặc định dạng ẩn')
    value = unicodedata.normalize('NFC', value.strip())
    return '' if value.casefold() == 'unknown' else value


def render(data):
    require(0 < len(data) <= MAX_BYTES, 'CSV trống hoặc vượt 256 KiB')
    try:
        source = data.decode('utf-8-sig')
    except UnicodeError:
        raise Invalid('CSV phải dùng UTF-8') from None
    rows = csv.reader(io.StringIO(source, newline=''), strict=True)
    seen = set()
    output = []
    try:
        require(tuple(next(rows, [])) == HEADER, 'Sai tiêu đề CSV')
        for raw in rows:
            try:
                require(len(output) < MAX_ROWS, 'quá 256 thiết bị')
                require(len(raw) == 7, 'cần đúng 7 cột CSV')
                row = [field(v) for v in raw]
                row[0] = mac(row[0])
                require(row[0] not in seen, 'MAC trùng')
                seen.add(row[0])
                for name, value, limit in zip(HEADER, row, LIMITS):
                    require(len(value.encode()) <= limit, f'cột {name} vượt {limit} byte')
                require(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}', row[-1]),
                        'ngày giờ phải là YYYY-MM-DD HH:MM')
                try:
                    datetime.strptime(row[-1], '%Y-%m-%d %H:%M')
                except ValueError:
                    raise Invalid('ngày giờ không hợp lệ') from None
                output.append('\t'.join(row) + '\n')
            except Invalid as e:
                raise Invalid(f'Dòng {rows.line_num} — {e}') from None
    except csv.Error:
        raise Invalid(f'Lỗi CSV tại dòng {rows.line_num}') from None
    require(output, 'Cần ít nhất một thiết bị, không dùng CSV trống để xóa dữ liệu')
    return ''.join(output).encode('utf-8')


def check_pi():
    require(os.geteuid() == 0, 'Cần quyền quản trị trên Pi đã xác minh')
    mid = Path('/etc/machine-id').read_text().strip().lower()
    require(sha(('pi3ui:' + mid).encode())[:16] == FINGERPRINT, 'Sai máy đích')
    require(Path('/proc/device-tree/model').read_text().rstrip('\0\n ') == BOARD, 'Sai bo mạch')
    require(sys.byteorder == 'little' and struct.calcsize('P') == 4 and
            subprocess.check_output(['/usr/bin/dpkg', '--print-architecture'], timeout=5,
                                    env={'LC_ALL': 'C', 'PATH': '/usr/bin:/bin'}).strip() == b'armhf',
            'Cần hệ điều hành armhf')


def check_dir(path):
    for d in (path, *path.parents):
        st = d.lstat()
        require(stat.S_ISDIR(st.st_mode) and st.st_uid == OWNER[0] and not st.st_mode & 0o022,
                'Thư mục hệ thống không an toàn')


def read_file(path, private=False):
    path = Path(path)
    require(path.resolve(strict=False) == path.absolute(), 'Đường dẫn qua liên kết hoặc không chuẩn')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        st = os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and 0 < st.st_size <= MAX_BYTES,
                'Cần tệp thường có dữ liệu, không liên kết, tối đa 256 KiB')
        if private:
            require((st.st_uid, st.st_gid) == OWNER and stat.S_IMODE(st.st_mode) == 0o600,
                    'Sai quyền hoặc chủ sở hữu dữ liệu cũ')
        data = f.read(MAX_BYTES + 1)
        require(len(data) == st.st_size, 'Tệp thay đổi trong khi đọc')
        return data


def sync_folder(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_verified(directory, data, prefix):
    fd, name = tempfile.mkstemp(dir=directory, prefix=prefix, suffix='.tsv')
    path = Path(name)
    try:
        with os.fdopen(fd, 'wb') as f:
            os.fchown(fd, *OWNER)
            os.fchmod(fd, 0o600)
            f.write(data)
            f.flush()
            os.fsync(fd)
        require(read_file(path, True) == data, 'Không xác minh được bản ghi')
        sync_folder(directory)
        return path
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def current():
    return read_file(TARGET, True) if os.path.lexists(TARGET) else None


def apply(tsv, pin):
    require(re.fullmatch('[0-9a-f]{64}', pin or '') and sha(tsv) == pin, 'SHA-256 TSV không khớp')
    check_pi()
    check_dir(TARGET.parent)
    check_dir(BACKUPS)
    lock = os.open(TARGET.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        old = current()
        if old == tsv:
            print('Dữ liệu đã khớp, giữ nguyên.')
            return
        if old is not None:
            backup = write_verified(BACKUPS, old, 'inventory-')
            print('Bản sao lưu đã xác minh', backup, flush=True)
        tmp = write_verified(TARGET.parent, tsv, '.inventory-')
        try:
            require(current() == old, 'Dữ liệu cũ đã thay đổi trong lúc nhập')
            os.replace(tmp, TARGET)
            sync_folder(TARGET.parent)
            require(current() == tsv, 'Cần kiểm tra lại dữ liệu sau khi thay thế')
        finally:
            tmp.unlink(missing_ok=True)
        print('Đã cập nhật và xác minh.')
    finally:
        os.close(lock)


def main(argv=None):
    p = argparse.ArgumentParser(usage='%(prog)s [plan|apply] file.csv [--sha256 HASH]')
    p.add_argument('args', nargs='+')
    p.add_argument('--sha256')
    args = p.parse_args(argv)
    parts = args.args
    if len(parts) == 1:
        parts = ['plan', parts[0]]
    if len(parts) != 2 or parts[0] not in ('plan', 'apply'):
        p.error('Cần chỉ rõ tệp CSV và thao tác hợp lệ')
    action, path = parts
    if (action == 'plan' and args.sha256 is not None) or (action == 'apply' and not args.sha256):
        p.error('Chỉ bước apply cần --sha256 của TSV')
    data = render(read_file(path))
    count = data.count(b'\n')
    print(f'{count} thiết bị hợp lệ · {len(data)} byte TSV')
    print('SHA256', sha(data))
    if action == 'apply':
        apply(data, args.sha256)
    else:
        print('PLAN OK · chưa ghi dữ liệu')


if __name__ == '__main__':
    try:
        main()
    except Invalid as e:
        sys.exit('DỪNG · ' + str(e))
    except (OSError, RuntimeError, subprocess.SubprocessError) as e:
        sys.exit('DỪNG · kiểm tra đường dẫn, khóa, quyền hoặc thiết bị · ' + type(e).__name__)
