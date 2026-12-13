"""One-shot, read-only local printer check. No queues, libusb or driver changes."""
from dataclasses import dataclass
import errno
import fcntl
import os
from pathlib import Path
import re
import stat
import struct
import threading

USB = Path('/sys/bus/usb/devices')
MISC = Path('/sys/class/usbmisc')
NODES = Path('/dev/usb')
WAIT = 1.1
_GATE = threading.Lock()
LPGETSTATUS = 0x060b       # Linux uapi/linux/lp.h, returns sizeof(int)
_PAPER, _SELECT, _NO_ERROR = 0x20, 0x10, 0x08
_INTERFACE = re.compile(r'([0-9]+-[0-9]+(?:\.[0-9]+)*):[0-9]+\.[0-9]+')
_MODEL = re.compile(r'\b(?:LBP[ -]?[0-9]+|MF[ -]?[0-9]+|PIXMA|i-SENSYS|imageCLASS|MAXIFY|CAPT|printer)',re.I)


@dataclass(frozen=True)
class Printer:
    title: str
    interface: Path
    standard: bool
    ieee: bool
    capt: bool
    ipp: bool = False


def _text(path):
    try:
        with path.open('rb') as f:
            return f.read(4096).decode('ascii','ignore').strip('\0 \n\t')
    except OSError:
        return ''


def _label(value):
    # Do not display the raw IEEE 1284 ID, serial number, location or freeform description.
    value = re.split(r'(?i)\b(?:s/?n|ser(?:ial)?(?:[ ._-]*number)?)\b|[;:\r\n#]',value)[0]
    value = re.sub(r'[^a-zA-Z0-9 ._()+/-]',' ',value)
    return ' '.join(x for x in value.split() if not re.fullmatch(
        r'(?i)(?=[0-9a-z]{10,}$)(?=.*[0-9])[a-z0-9]+',x))[:48]


def _ids(raw):
    fields = {}
    for part in raw.split(';'):
        name,sep,value = part.partition(':')
        key = name.strip().upper()
        if sep and key in ('MFG','MANUFACTURER','MDL','MODEL','CMD','COMMAND SET'):
            fields.setdefault(key,value.strip())
    maker = _label(fields.get('MFG') or fields.get('MANUFACTURER',''))
    model = _label(fields.get('MDL') or fields.get('MODEL',''))
    commands = fields.get('CMD') or fields.get('COMMAND SET','')
    return maker,model,bool(re.search(r'(?i)\bCAPT\b',commands))


def _supports_ipp(device):
    # An alternate setting may advertise 7/1/4 while the active setting is 7/1/2.
    try:
        with (device/'descriptors').open('rb') as packet:
            data = packet.read(65536)
    except OSError:
        return False
    pos = 0
    while pos+2<=len(data):
        length,kind = data[pos],data[pos+1]
        if length<2 or pos+length>len(data):
            return False
        if kind==4 and length>=9 and data[pos+5:pos+8]==bytes((7,1,4)):
            return True
        pos += length
    return False


def _printers(legacy_only=False):
    found = {}
    for interface in sorted(USB.iterdir()):
        match = _INTERFACE.fullmatch(interface.name)
        if not match:
            continue
        parent = match[1]
        dev = USB/parent
        klass = _text(interface/'bInterfaceClass').lower()
        if klass not in ('07','ff'):
            continue
        maker,model,capt = _ids(_text(interface/'ieee1284_id'))
        known = bool(maker or model)
        vendor = _text(dev/'idVendor').lower()
        if vendor == '04a9':
            maker = 'Canon'
        maker = maker or _label(_text(dev/'manufacturer'))
        model = model or _label(_text(dev/'product'))
        canon = bool(re.search(r'(?i)\bcanon\b',maker+' '+model))
        if klass!='07' and not (canon and (capt or _MODEL.search(model))):
            continue
        if canon:
            maker='Canon'
            model=re.sub(r'(?i)^Canon\s*','',model)
        title = ' '.join((maker+' '+model).split()) or 'Máy in'
        previous = found.get(parent)
        ipp = bool((previous and previous.ipp) or
                   (klass=='07' and _text(interface/'bInterfaceSubClass')=='01'
                    and _text(interface/'bInterfaceProtocol')=='04') or
                   (not previous and _supports_ipp(dev)))
        p = Printer(title,interface,klass=='07',known,capt or bool(re.search(r'(?i)\bCAPT\b',model)),ipp)
        if not previous or (p.standard,p.ieee) > (previous.standard,previous.ieee):
            found[parent] = p
        elif ipp and not previous.ipp:
            found[parent] = Printer(previous.title,previous.interface,previous.standard,
                                    previous.ieee,previous.capt,True)
    visible = (p for p in found.values() if not (legacy_only and p.ipp))
    return sorted(visible,key=lambda p: not p.title.startswith('Canon'))[:100]


def count(legacy_only=False):
    """Number of physical printers, not interfaces. No port I/O."""
    try:
        return len(_printers(legacy_only))
    except (OSError,RuntimeError):
        return 0


def ipp_capable(index):
    """USB protocol capability, not proof of a running local IPP service."""
    try:
        printers = _printers()
        return type(index) is int and 0 <= index < len(printers) and printers[index].ipp
    except (OSError,RuntimeError):
        return False


def _node(interface):
    """Associate the specific USB interface with the exact kernel character device."""
    if (interface/'driver').resolve(strict=True).name != 'usblp':
        raise FileNotFoundError
    real = interface.resolve(strict=True)
    for entry in MISC.glob('lp[0-9]*'):
        if not re.fullmatch(r'lp[0-9]{1,3}',entry.name):
            continue
        try:
            if (entry/'device').resolve(strict=True) != real:
                continue
            major,minor = _text(entry/'dev').split(':')
            if major!='180' or not re.fullmatch('[0-9]{1,3}',minor):
                continue
            return NODES/entry.name,os.makedev(180,int(minor))
        except (OSError,ValueError):
            continue
    raise FileNotFoundError


def _check_device(meta,expected):
    if not stat.S_ISCHR(meta.st_mode) or meta.st_rdev!=expected:
        raise FileNotFoundError


def _read(interface):
    node,expected = _node(interface)
    _check_device(node.lstat(),expected)
    fd = os.open(node,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        _check_device(os.fstat(fd),expected)
        if _node(interface)!=(node,expected):
            raise FileNotFoundError
        data = bytearray(struct.calcsize('=i'))
        fcntl.ioctl(fd,LPGETSTATUS,data,True)
        value, = struct.unpack('=i',data)
        if not 0<=value<=255:
            raise ValueError
        return value
    finally:
        os.close(fd)


def _status(interface):
    # The driver control timeout can exceed the UI deadline. At most one
    # unfinished request may exist, and no late value is ever reused.
    if not _GATE.acquire(blocking=False):
        return None,'Đang đợi cổng máy in'
    answer = []
    def worker():
        try:
            answer.append((_read(interface),''))
        except FileNotFoundError:
            answer.append((None,'Chưa có cổng usblp'))
        except PermissionError:
            answer.append((None,'Kiểm tra quyền đọc nhóm lp'))
        except OSError as exc:
            answer.append((None,'Cổng đang bận' if exc.errno==errno.EBUSY else 'Chưa đọc được cờ USB'))
        except (ValueError,RuntimeError):
            answer.append((None,'Chưa đọc được cờ USB'))
        finally:
            _GATE.release()
    probe = threading.Thread(target=worker,daemon=True)
    try:
        probe.start()
    except RuntimeError:
        _GATE.release()
        return None,'Không thể kiểm tra lúc này'
    probe.join(WAIT)
    return answer[0] if answer else (None,'Hết thời gian chờ cổng USB')


def _report(index,status,lines):
    return index,status,[row[:36] for row in (lines+['']*6)[:6]]


def describe(index,legacy_only=False):
    try:
        printers = _printers(legacy_only)
    except (OSError,RuntimeError):
        return _report(0,'error',['Máy in USB','Không đọc được thông tin USB',
                                  'Kiểm tra quyền đọc sysfs.'])
    if not printers:
        return _report(0,'warn',['Máy in USB','Chưa nhận ra máy in USB','Bật nguồn và nối cáp dữ liệu.',
                                 'Kiểm tra cổng USB trên Pi.','Một số máy cần driver riêng.'])
    i = max(0,min(index if type(index) is int else 0,len(printers)-1))
    p = printers[i]
    rows = [f'USB {i+1}/{len(printers)} · {p.title}',
            'Nhận dạng IEEE 1284' if p.ieee else 'Nhận dạng qua USB']
    if p.ipp and not (p.interface/'driver').exists():
        return _report(i,'warn',rows+['Hỗ trợ IPP qua USB','Kiểm tra dịch vụ ipp-usb',
                                      'Chưa đọc được trạng thái in','Không gửi lệnh in'])
    if not p.standard:
        return _report(i,'warn',rows+['Giao tiếp riêng của hãng','Chưa có trạng thái chuẩn USB',
                           'Kiểm tra tiện ích Canon CAPT' if p.capt else 'Kiểm tra driver Canon đúng mẫu',
                           'Xem đèn báo trên máy in'])
    value,reason = _status(p.interface)
    if value is None:
        return _report(i,'warn',rows+[reason,'Chưa xác định giấy hay lỗi',
                          'Kiểm tra tiện ích Canon CAPT' if p.capt else 'Xem đèn báo trên máy in',
                          'Chỉ đọc, không in thử'])
    ok = (value & (_PAPER|_SELECT|_NO_ERROR)) == (_SELECT|_NO_ERROR)
    return _report(i,'ok' if ok else 'warn',rows+[
        'Có cờ hết giấy' if value&_PAPER else 'Chưa thấy cờ hết giấy',
        'Đang được chọn' if value&_SELECT else 'Chưa chọn / có thể ngoại tuyến',
        'Chưa thấy cờ lỗi' if value&_NO_ERROR else 'Có cờ lỗi chung',
        'Chi tiết qua Canon CAPT' if p.capt else 'Cờ USB có thể không đủ thông tin'])
