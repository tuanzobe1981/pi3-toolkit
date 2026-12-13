#!/usr/bin/env python3
"""Detect only the Raspberry Pi analog Headphones PCM. --tone is an explicit, short, direct test."""
import argparse
import math
from pathlib import Path
import re
import struct
import subprocess
import sys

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


def tones():
    # Both channels carry identical samples. 2.5% peak (-32 dBFS) with 20 ms ramps.
    out = bytearray()
    pause = bytes((RATE//10)*4)
    out.extend(pause)
    count, ramp = RATE//3, RATE//50
    for frequency in (523.25, 783.99):
        for i in range(count):
            env = min(i, count-1-i, ramp) / ramp
            sample = int(0.025 * (2**15-1) * env * math.sin(2*math.pi*frequency*i/RATE))
            out.extend(struct.pack('<hh', sample, sample))
        out.extend(pause)
    return bytes(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--card', metavar='ALSA_ID')
    parser.add_argument('--device', choices=('0',))
    parser.add_argument('--tone', action='store_true')
    args = parser.parse_args(argv)
    if not args.tone:
        if args.card is not None or args.device is not None:
            parser.error('Use --card ALSA_ID --device 0 --tone together')
        for name in candidates():
            print(name)
        return 0
    if args.device != '0' or not args.card or not ID.fullmatch(args.card):
        parser.error('Require explicit --card ALSA_ID --device 0 --tone')
    data = tones()
    if args.card not in candidates():
        print('No verified onboard analog output. No tone sent.', file=sys.stderr)
        return 2
    cmd = [APLAY, '-q', '-D', 'plughw:CARD='+args.card+',DEV=0', '-t', 'raw',
           '-f', 'S16_LE', '-r', '48000', '-c', '2', '-']
    try:
        result = subprocess.run(cmd,input=data,timeout=6,stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    except (OSError, subprocess.TimeoutExpired):
        print('aplay unavailable or timed out.',file=sys.stderr)
        return 1
    if result.returncode:
        why = 'Check device, permissions and S16_LE at 48 kHz.'
        if b'Device or resource busy' in result.stderr:
            why = 'Device busy. Pause playback first.'
        print('ALSA playback failed. '+why,file=sys.stderr)
        return 1
    print('ALSA accepted PCM. Confirm two tones at the jack.')
    return 0


if __name__=='__main__':
    sys.exit(main())
