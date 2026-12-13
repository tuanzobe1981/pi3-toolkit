"""Read only bounded PC reports uploaded to the File Manager's common folder."""
from datetime import datetime
import heapq
import json
import os
from pathlib import Path
import re
import stat

COMMON = Path('/var/lib/pi3media/common')
_MAX = 16384
_REPORTS = 256
_FILE = re.compile(r'PI-CHECK-([0-9]{8}-[0-9]{6})-([0-9A-F]{4})\.json')
_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_KEYS = {'kind', 'schema', 'captured_at', 'ref', 'os', 'build', 'bits', 'cpu_percent',
         'logical_cpus', 'memory_total_mib', 'memory_free_mib',
         'disk_total_mib', 'disk_free_mib', 'links_up'}


def _folder(folder):
    if Path(folder) != COMMON:
        raise ValueError('folder')
    fd = os.open('/', _DIR)
    try:
        for part in COMMON.parts[1:]:
            child = os.open(part, _DIR, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def _read(folder_fd, name):
    flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(name, flags, dir_fd=folder_fd)
    try:
        info = os.fstat(fd)
        if not (stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= _MAX):
            raise ValueError('unsafe report')
        raw = os.read(fd, _MAX + 1)
        end = os.fstat(fd)
        if (len(raw) != info.st_size or info.st_size != end.st_size or
                info.st_ctime_ns != end.st_ctime_ns or end.st_nlink != 1):
            raise ValueError('report changed')
        return raw
    finally:
        os.close(fd)


def _unique(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError('duplicate key')
    return out


def _number(num, low, high):
    if not type(num) is int or not low <= num <= high:
        raise ValueError('invalid number')


def _pair(total, free, missing=False):
    if missing and total is None and free is None:
        return
    _number(total, 1, 2**34)
    _number(free, 0, total)


def _parse(raw, match):
    data = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=_unique)
    if not isinstance(data, dict) or set(data) != _KEYS or data['kind'] != 'PI-CHECK':
        raise ValueError('schema')
    _number(data['schema'], 1, 1)
    iso = data['captured_at']
    if not isinstance(iso, str) or not re.fullmatch(
            r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[+-][0-9]{2}:[0-5][0-9]', iso):
        raise ValueError('timestamp')
    when = datetime.fromisoformat(iso)
    if not 2000 <= when.year <= 2099 or when.strftime('%Y%m%d-%H%M%S') != match[1] or data['ref'] != match[2]:
        raise ValueError('filename')
    if not isinstance(data['os'], str) or not re.fullmatch(
            r'Windows(?: Server)?(?: [0-9]{1,4}(?:\.[0-9])?(?: R2)?)?', data['os']):
        raise ValueError('OS name')
    if type(data['bits']) is not int or data['bits'] not in (32, 64):
        raise ValueError('architecture')
    _number(data['build'], 1, 999999)
    _number(data['logical_cpus'], 1, 65535)
    if data['cpu_percent'] is not None:
        _number(data['cpu_percent'], 0, 100)
    if data['links_up'] is not None:
        _number(data['links_up'], 0, 65535)
    _pair(data['memory_total_mib'], data['memory_free_mib'])
    _pair(data['disk_total_mib'], data['disk_free_mib'], True)
    return data, when


def _space(label, free, total):
    if total is None:
        return label + ' · Chưa đo được'
    if total >= 1024**3:
        unit, size = 'PiB', 1024**3
    else:
        unit, size = ('TiB', 1024**2) if total >= 1024**2 else ('GiB', 1024)
    return f'{label} {free/size:.1f}/{total/size:.1f} {unit}'.replace('.', ',')


def _render(data, when, index, count):
    percent, links = data['cpu_percent'], data['links_up']
    busy = f'{percent}%' if percent is not None else 'Chưa đo được'
    connected = f'{links} kết nối vật lý' if links is not None else 'Chưa đo được'
    mt, mf = data['memory_total_mib'], data['memory_free_mib']
    dt, df = data['disk_total_mib'], data['disk_free_mib']
    warn = (percent is None or percent >= 90 or not links or mf * 10 <= mt or
            dt is None or df * 10 <= dt)
    platform = f"{data['os']} · {data['bits']} bit · {data['build']}"
    if len(platform) > 38:
        platform = f"{data['os']} {data['bits']}b · {data['build']}"
    lines = [
        f"Báo cáo {index+1}/{count} {data['ref']} · {when:%d/%m/%y %H:%M}",
        platform,
        f"CPU {busy} · {data['logical_cpus']} luồng",
        _space('RAM trống', mf, mt),
        _space('Ổ hệ thống trống', df, dt),
        'Mạng · '+connected,
    ]
    return index, 'warn' if warn else 'ok', [line[:38] for line in lines]


def describe(index: int, folder: Path):
    """Index is zero-based. Never render file contents except validated report fields."""
    try:
        fd = _folder(folder)
        try:
            with os.scandir(fd) as entries:
                names = heapq.nlargest(_REPORTS, (e.name for e in entries if _FILE.fullmatch(e.name)
                                                 and e.is_file(follow_symlinks=False)))
            if not names:
                return 0, 'warn', ['Chưa có báo cáo máy tính', 'Trên PC cần kiểm tra',
                                   'Chạy Export-PiCheck trên Windows', 'Chọn Tải tệp lên trên Pi',
                                   'Gửi PI-CHECK-*.json vào Chung', 'Sau đó mở lại mục này']
            i = min(max(0, index if type(index) is int else 0), len(names)-1)
            try:
                data, when = _parse(_read(fd, names[i]), _FILE.fullmatch(names[i]))
                return _render(data, when, i, len(names))
            except (ValueError, OSError, TypeError, RecursionError, OverflowError):
                return i, 'error', [f'Báo cáo {i+1}/{len(names)} không hợp lệ', 'Giữ nguyên tên tệp khi gửi',
                                    'Kiểm tra lại tệp JSON trên PC', 'Dung lượng tối đa 16 KiB',
                                    'Chạy lại Export-PiCheck.cmd', 'Gửi tệp mới vào Chung']
        finally:
            os.close(fd)
    except (ValueError, OSError, TypeError):
        return 0, 'error', ['Không mở được thư mục Chung', 'Kiểm tra Quản lý tệp',
                            'Kiểm tra quyền đọc và thẻ nhớ', '', '', 'Thử lại sau khi kiểm tra']
