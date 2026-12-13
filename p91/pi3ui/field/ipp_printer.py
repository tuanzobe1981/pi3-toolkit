"""Read-only IPP 1.1, RFC 8010 and RFC 8011. Called only after a local touch."""
import asyncio
import ipaddress
import re
import secrets
import socket
import struct
import ssl

if __package__:
    from . import camera
else:
    import camera

_LIMIT = 65536
_TIMEOUT = 5.5
_ATTRS = ('printer-state', 'printer-state-reasons', 'printer-state-message',
          'printer-make-and-model', 'printer-is-accepting-jobs')
_STATES = {3:'Đang rảnh', 4:'Đang xử lý', 5:'Đã dừng'}
_LABELS = {
    'media-jam':'Kẹt giấy', 'media-empty':'Khay hết giấy', 'media-needed':'Cần nạp giấy',
    'media-low':'Sắp hết giấy', 'cover-open':'Nắp đang mở', 'door-open':'Cửa đang mở',
    'interlock-open':'Khóa liên động đang mở', 'input-tray-missing':'Thiếu khay giấy vào',
    'output-tray-missing':'Thiếu khay giấy ra', 'output-area-full':'Khay giấy ra đầy',
    'output-area-almost-full':'Khay giấy ra sắp đầy', 'toner-empty':'Hết mực bột',
    'toner-low':'Mực bột sắp hết', 'marker-supply-empty':'Hết vật tư in',
    'marker-supply-low':'Sắp hết vật tư in', 'marker-waste-almost-full':'Hộp mực thải sắp đầy',
    'marker-waste-full':'Hộp mực thải đầy', 'developer-empty':'Hết chất hiện ảnh',
    'developer-low':'Chất hiện ảnh sắp hết', 'paused':'Máy in tạm dừng',
    'moving-to-paused':'Đang chuyển sang tạm dừng', 'stopping':'Đang dừng',
    'spool-area-full':'Bộ đệm in đầy', 'shutdown':'Đang tắt máy',
    'fuser-over-temp':'Cụm sấy quá nóng', 'fuser-under-temp':'Cụm sấy chưa đủ nhiệt',
    'opc-near-eol':'Trống in sắp hết tuổi thọ', 'opc-life-over':'Trống in hết tuổi thọ',
    'connecting-to-device':'Đang kết nối thiết bị', 'timed-out':'Hết thời gian phản hồi',
    'other':'Có cảnh báo khác trên máy',
}


class _Issue(Exception):
    pass


def _answer(status, rows):
    items = [' '.join(s.split())[:36] for s in rows[:6]]
    return 0, status, items + ['']*(6-len(items))


def _check(test):
    if not test:
        raise ValueError('invalid response')


def _part(raw):
    return struct.pack('>H', len(raw)) + raw


def _request(host, path, ident, port=631, secure=False):
    def attr(tag, name, value):
        return bytes((tag,)) + _part(name.encode('ascii')) + _part(value.encode('ascii'))
    body = struct.pack('>HHIB', 0x0101, 0x000b, ident, 1)
    body += attr(0x47, 'attributes-charset', 'utf-8')
    body += attr(0x48, 'attributes-natural-language', 'vi')
    scheme = 'ipps' if secure else 'ipp'
    body += attr(0x45, 'printer-uri', f'{scheme}://{host}:{port}{path}')
    for i, key in enumerate(_ATTRS):
        body += attr(0x44, 'requested-attributes' if i == 0 else '', key)
    body += b'\x03'
    return (f'POST {path} HTTP/1.1\r\nHost: {host}:{port}\r\nConnection: close\r\n'
            f'Content-Type: application/ipp\r\nContent-Length: {len(body)}\r\n'
            'Accept: application/ipp\r\nAccept-Encoding: identity\r\n\r\n').encode('ascii') + body


def _take(raw, pos):
    _check(pos+2 <= len(raw))
    n = int.from_bytes(raw[pos:pos+2], 'big')
    pos += 2
    _check(n <= 0x7fff and pos+n <= len(raw))
    return raw[pos:pos+n], pos+n


def _parse(raw, ident):
    _check(9 <= len(raw) <= _LIMIT)
    version, status, ref = struct.unpack('>HHI', raw[:8])
    _check(version in (0x0100,0x0101,0x0200,0x0201,0x0202) and ref == ident)
    if status in (0x0401,0x0402,0x0403):
        raise _Issue('Máy in chặn quyền đọc IPP')
    if status == 0x0406:
        return None
    if status > 0xff:
        raise _Issue(f'Máy in báo lỗi IPP 0x{status:04X}')
    pos, group, name, found = 8, 0, '', {}
    _check(raw[pos] == 1)
    for _ in range(512):
        _check(pos < len(raw))
        tag = raw[pos]
        pos += 1
        if tag == 3:
            _check(pos == len(raw) and group == 4 and 'printer-state' in found)
            return found
        if tag <= 15:
            _check((group,tag) in ((0,1),(1,5),(1,4),(5,4)))
            group, name = tag, ''
            continue
        key, pos = _take(raw, pos)
        value, pos = _take(raw, pos)
        if key:
            _check(len(key) <= 255)
            name = key.decode('ascii')
        _check(name)
        if group != 4 or name not in _ATTRS or tag in (0x10,0x12,0x13):
            continue
        _check(name not in found or name == 'printer-state-reasons')
        if name == 'printer-state':
            _check(tag == 0x23 and len(value)==4)
            number = int.from_bytes(value,'big')
            _check(number in _STATES)
            found[name] = number
        elif name == 'printer-is-accepting-jobs':
            _check(tag==0x22 and value in (b'\0', b'\x01'))
            found[name] = value == b'\x01'
        elif name == 'printer-state-reasons':
            _check(tag == 0x44 and 0 < len(value) <= 255)
            reason = value.decode('ascii').lower()
            _check(re.fullmatch('[a-z0-9_.-]+',reason))
            found.setdefault(name,[]).append(reason)
        else:
            _check(tag in (0x35,0x41) and len(value) <= 1100)
            if tag == 0x35:
                _, p = _take(value,0)
                text, p = _take(value,p)
                _check(p == len(value))
                value = text
            found[name] = ' '.join(value.decode('utf-8').split())
    raise ValueError('too many attributes')


def _render(info):
    state = info['printer-state']
    model = info.get('printer-make-and-model','')
    if not re.fullmatch(r'[A-Za-z0-9][a-zA-Z0-9 _+()./-]{0,100}',model):
        model = 'Máy in IPP'
    severity = 2 if state == 5 else 0
    notes = {}
    def add(label, rank):
        nonlocal severity
        severity = max(severity, rank)
        notes[label] = max(notes.get(label,0),rank)
    for reason in info.get('printer-state-reasons',[]):
        if reason == 'none':
            continue
        rank = 2 if state == 5 else 1
        for suffix, score in (('-report',0),('-warning',1),('-error',2)):
            if reason.endswith(suffix):
                rank = score
                reason = reason[:-len(suffix)]
                break
        add(_LABELS.get(reason,'IPP · '+reason),rank)
    if info.get('printer-is-accepting-jobs') is False:
        add('Không nhận lệnh in mới',1)
    # Never display arbitrary device messages, links or job names. Extract only
    # an explicitly labelled device code, or an unambiguous short status.
    text = info.get('printer-state-message','')
    code = ''
    if re.search(r'\bCanon\b',model,re.I):
        match = re.search(r'\b(?:support code|error code|mã lỗi|mã hỗ trợ)\s*[:#=-]?\s*'
                          r'([A-Z0-9]{3,6}(?:-[0-9]{1,4})?)\b', text, re.I)
        if not match:
            match = re.fullmatch(r'(E[0-9]{3}(?:-[0-9]{1,4})?)', text, re.I)
        if match and re.search('[0-9]', match[1]):
            code = 'Mã từ máy · '+match[1].upper()
            severity = max(1,severity)
    short = text.lower().strip(' .!')
    for key, label in (('paper jam','media-jam'), ('out of paper','media-empty'),
                       ('cover open','cover-open'), ('toner low','toner-low'),
                       ('toner empty','toner-empty'), ('paused','paused')):
        if short == key:
            add(_LABELS[label],1)
    labels = sorted(notes,key=notes.get,reverse=True)
    if not labels:
        if state == 5:
            labels = ['Chưa rõ lý do dừng']
        elif not info.get('printer-state-reasons'):
            labels = ['Thiếu chi tiết lỗi qua IPP']
            severity = max(1,severity)
        elif not code:
            labels = ['IPP không báo lỗi cụ thể']
    rows = ['LAN · '+model, 'IPP · '+_STATES[state]]
    if code:
        rows.append(code)
    n = 6-len(rows)
    if len(labels)>n:
        labels = labels[:n-1] + [f'Còn {len(labels)-n+1} thông báo khác']
    rows.extend(labels)
    if severity and len(rows)<6:
        rows.append('Xem thêm trên bảng máy in')
    return _answer(('ok','warn','error')[severity],rows)


def _direct(host, source=None):
    address = ipaddress.IPv4Address(host)
    if not address.is_link_local:
        return camera._direct(host, True, source)
    if not (ipaddress.IPv4Address('169.254.1.0') <= address <= ipaddress.IPv4Address('169.254.254.255')):
        return False
    if host == '169.254.169.254':
        return False
    try:
        table = camera.ROUTES.read_text().splitlines()[1:]
        owned = re.findall(r'(\d+\.\d+\.\d+\.\d+)\s*\n\s*/32 host LOCAL',camera.LOCAL.read_text())
    except OSError:
        return False
    if host in owned or not owned or (source is not None and
        (source not in owned or not ipaddress.IPv4Address(source).is_link_local)):
        return False
    matches = []
    for row in table:
        cols = row.split()
        if len(cols)<8 or cols[0]!='eth0':
            continue
        try:
            dest, mask = (socket.inet_ntoa(bytes.fromhex(cols[i])[::-1]) for i in (1,7))
            net = ipaddress.IPv4Network(f'{dest}/{mask}', strict=False)
            flags, metric = int(cols[3],16), int(cols[6])
        except (ValueError,OSError):
            continue
        if address in net and flags & 1:
            direct = (16 <= net.prefixlen <= 30 and cols[2]=='00000000' and not flags & 0x202
                      and address not in (net.network_address,net.broadcast_address)
                      and any(ipaddress.IPv4Address(a) in net for a in owned)
                      and (not source or ipaddress.IPv4Address(source) in net))
            matches.append((-net.prefixlen,metric,direct))
    return bool(matches and min(matches)[2])


async def _open(host,port=631,secure=False,usb=False):
    if not usb and not _direct(host):
        raise _Issue('Cần IP cùng mạng LAN eth0')
    interface = b'lo' if usb else b'eth0'
    wire = socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    try:
        try:
            wire.setsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,interface+b'\0')
            if wire.getsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,16).rstrip(b'\0') != interface:
                raise OSError
        except OSError:
            raise _Issue('Không thể chọn cổng kết nối') from None
        wire.setblocking(False)
        await asyncio.get_running_loop().sock_connect(wire,(host,port))
        source = wire.getsockname()[0]
        if usb:
            _check(source == host == '127.0.0.1')
        elif not _direct(host,source):
            raise _Issue('Kiểm tra IP cùng mạng LAN eth0')
        if secure:
            return await asyncio.open_connection(sock=wire, limit=8192, ssl=ssl.create_default_context(),
                                                 server_hostname=host,ssl_handshake_timeout=3)
        return await asyncio.open_connection(sock=wire,limit=8192)
    except BaseException:
        wire.close()
        raise


async def _response(reader):
    header = await reader.readuntil(b'\r\n\r\n')
    _check(len(header) <= 8192)
    rows = header[:-4].split(b'\r\n')
    code = re.fullmatch(rb'HTTP/1\.[01] ([0-9]{3})(?: .*)?',rows[0])
    _check(code)
    if code[1] == b'404':
        return None
    if code[1] in (b'401',b'403'):
        raise _Issue('Máy in cần quyền đọc IPP')
    if code[1].startswith(b'3'):
        raise _Issue('Máy in yêu cầu chuyển hướng')
    if code[1] != b'200':
        raise _Issue('Máy in trả HTTP '+code[1].decode())
    fields = {}
    for row in rows[1:]:
        key, sep, val = row.partition(b':')
        key = key.lower()
        _check(sep and re.fullmatch(b'[a-z0-9-]+',key))
        if key in (b'content-type',b'transfer-encoding',b'content-encoding',b'content-length'):
            _check(key not in fields)
            fields[key] = val.lower().strip()
    _check(fields.get(b'content-type',b'').split(b';')[0].strip()==b'application/ipp')
    _check(fields.get(b'content-encoding',b'identity')==b'identity')
    size, transfer = fields.get(b'content-length'), fields.get(b'transfer-encoding')
    if size is not None:
        _check(transfer is None and re.fullmatch(rb'[0-9]{1,8}',size) and 0 < int(size) <= _LIMIT)
        return await reader.readexactly(int(size))
    data = bytearray()
    if transfer is not None:
        _check(transfer==b'chunked')
        for _ in range(256):
            chunk = await reader.readuntil(b'\r\n')
            _check(len(chunk)<=128)
            raw = chunk[:-2].partition(b';')[0]
            _check(re.fullmatch(rb'[0-9A-Fa-f]{1,8}',raw))
            count = int(raw,16)
            if count == 0:
                _check(await reader.readexactly(2)==b'\r\n')
                return bytes(data)
            _check(count+len(data)<=_LIMIT)
            data.extend(await reader.readexactly(count))
            _check(await reader.readexactly(2)==b'\r\n')
        raise ValueError('too many chunks')
    while len(data)<=_LIMIT:
        part = await reader.read(8192)
        if not part:
            return bytes(data)
        data.extend(part)
    raise ValueError('too large')


async def _query(host,path,port=631,secure=False,usb=False):
    ident = secrets.randbelow(0x7fffffff)+1
    reader, writer = await _open(host,port,secure,usb)
    try:
        writer.write(_request(host,path,ident,port,secure))
        await writer.drain()
        response = await _response(reader)
        return None if response is None else _parse(response,ident)
    finally:
        writer.close()


def _path(path):
    if not isinstance(path,str) or not 1 <= len(path) <= 180:
        raise _Issue('Đường dẫn IPP không hợp lệ')
    path = path.removeprefix('/')
    if (not re.fullmatch(r'[A-Za-z0-9_./~+()-]+', path) or
            any(segment in ('','.','..') for segment in path.split('/'))):
        raise _Issue('Đường dẫn IPP không hợp lệ')
    return '/'+path


async def _describe(host,port,paths,secure,usb):
    try:
        _check(type(port) is int and type(secure) is bool and type(usb) is bool)
        if usb:
            _check(host=='127.0.0.1' and 60000<=port<=65535)
        else:
            _check(port==631 or (port==443 and secure))
            if not isinstance(host,str) or str(ipaddress.IPv4Address(host))!=host or not _direct(host):
                raise _Issue('Cần IP cùng mạng LAN eth0')
        async with asyncio.timeout(_TIMEOUT):
            for endpoint in paths:
                info = await _query(host,_path(endpoint),port,secure,usb)
                if info is not None:
                    idx, status, rows = _render(info)
                    if usb:
                        rows[0] = 'USB · '+rows[0][6:]
                    if secure:
                        rows[1] = 'IPPS · '+rows[1][6:]
                    return idx, status, rows
        problem = 'Không tìm thấy dịch vụ IPP'
    except ipaddress.AddressValueError:
        problem = 'Địa chỉ IPv4 không hợp lệ'
    except _Issue as ex:
        problem = str(ex)
    except TimeoutError:
        problem = 'Máy in chưa phản hồi kịp'
    except ssl.SSLCertVerificationError:
        problem = 'Chứng chỉ IPPS chưa hợp lệ'
    except ssl.SSLError:
        problem = 'Không kết nối được IPPS'
    except OSError:
        problem = 'Không kết nối được máy in'
    except (ValueError,asyncio.IncompleteReadError,asyncio.LimitOverrunError):
        problem = 'Phản hồi IPP không hợp lệ'
    return _answer('error',['USB · Máy in IPP' if usb else 'LAN · Máy in IPP', problem,
                            'Kiểm tra máy và cáp USB' if usb else 'Kiểm tra địa chỉ máy in',
                            'Kiểm tra ipp-usb' if usb else 'Kiểm tra dịch vụ IPP và cáp',
                            'Chưa đọc được trạng thái máy'])


async def describe(host: str):
    """Target one explicitly selected local printer. Never follow redirects."""
    return await _describe(host,631,('/ipp/print','/ipp'),False,False)


async def describe_advertised(host: str, port: int, path: str, secure: bool=False, usb: bool=False):
    """Caller verifies local ipp-usb ownership for loopback before invoking this API."""
    return await _describe(host,port,(path,),secure,usb)
