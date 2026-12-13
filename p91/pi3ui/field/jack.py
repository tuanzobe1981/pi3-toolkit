"""Only a built-in test tone. No music decoder or user files."""
import asyncio
import math
from pathlib import Path
import re
import struct
import contextlib
PROC = Path('/proc/asound')
APLAY = '/usr/bin/aplay'
RATE = 48000
ID = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,31}')
DENY = re.compile(r'hdmi|usb|bluetooth|spdif|loopback|dummy|displayport|max98357|i2s')


def candidates():
    """Read local kernel metadata only. Never print human-readable card descriptions."""
    found = []
    try:
        cards = (PROC/'cards').read_text(errors='replace')
        entries = list(PROC.glob('card[0-9]*'))
    except OSError:
        return []
    for card in entries:
        match = re.fullmatch(r'card([0-9]+)',card.name)
        if not match or (card/'usbid').exists() or (card/'stream0').exists():
            continue
        try:
            name = (card/'id').read_text().strip()
            info = (card/'pcm0p'/'info').read_text(errors='replace')
        except (OSError, UnicodeError):
            continue
        if name != "Headphones":
            continue
        n = match.group(1)
        if not all(re.search(r'(?m)^'+key+r':[ \t]*'+value+r'[ \t]*$',info)
                   for key,value in [('card',n),('device','0'),('stream','PLAYBACK')]):
            continue
        row = re.search(r'(?m)^[ \t]*'+n+r'[ \t]+\[[ \t]*'+re.escape(name)+
                        r'[ \t]*\][^\n]*(?:\n[ \t]+(?![0-9]+[ \t]+\[)[^\n]*)?',cards)
        if not row:
            continue
        # Check individual fields so a name cannot combine with the next field.
        fields = [name, row.group(), info]
        fields = [re.sub('[^a-z0-9]', '', s.lower()) for s in fields]
        if any(DENY.search(s) for s in fields):
            continue
        if any("bcm2835" in s and "headphones" in s for s in fields):
            found.append(name)
    return sorted(set(found))


def tones(volume):
    # Both channels carry identical samples. 2.5% peak (-32 dBFS) with 20 ms ramps.
    out = bytearray()
    pause = bytes((RATE//10)*4)
    out.extend(pause)
    count, ramp = RATE//3, RATE//50
    for frequency in (523.25, 783.99):
        for i in range(count):
            env = min(i, count-1-i, ramp) / ramp
            sample = int(0.025 * min(1.0, volume/55.) * (2**15-1) * env * math.sin(2*math.pi*frequency*i/RATE))
            out.extend(struct.pack('<hh', sample, sample))
        out.extend(pause)
    return bytes(out)



async def test(volume, publish):
    if 'Headphones' not in candidates():
        publish('warn',0,['Chưa thấy jack 3,5 mm'])
        return
    if not volume:
        publish('ok',0,['Jack 3,5 mm · Sẵn sàng'])
        return
    publish('busy',0,['Đang phát hai âm thử'])
    proc = await asyncio.create_subprocess_exec(APLAY,'-q','-D','plughw:CARD=Headphones,DEV=0',
        '-t','raw','-f','S16_LE','-r','48000','-c','2','-',stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
    try:
        await asyncio.wait_for(proc.communicate(tones(volume)),4)
        if proc.returncode:publish('error',0,['Kiểm tra jack âm thanh'])
        else:publish('ok',0,['Đã gửi hai âm thử qua jack'])
    finally:
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):proc.kill()
            await proc.wait()
