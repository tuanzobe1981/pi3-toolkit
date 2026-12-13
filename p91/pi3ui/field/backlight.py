"""Exclusive owner of existing active-high BCM12. No audio PWM, no writes to SPI."""
import os
from pathlib import Path
import signal
import socket
import struct
import time
import contextlib

RUN=Path('/run/pi3light')
CRED=struct.Struct('=iII')
TS=struct.Struct('=qq')
STAMP=getattr(socket,'SO_TIMESTAMPNS_NEW',64)


def checked(data,aux,flags):
    if flags & (socket.MSG_CTRUNC|socket.MSG_TRUNC) or data not in (b'0',b'1'):
        return None
    recent=root=False
    for level,kind,info in aux:
        if level!=socket.SOL_SOCKET:continue
        if kind==socket.SCM_CREDENTIALS and len(info)==CRED.size:
            pid,uid,_=CRED.unpack(info)
            root=pid>0 and uid==0
        if kind==STAMP and len(info)==TS.size:
            sec,nano=TS.unpack(info)
            recent=0<=time.time_ns()-sec*10**9-nano<2000000000
    return (data==b'1') if root and recent else None


def run():
    import gpiod
    from gpiod.line import Direction, Value
    stop=False
    def exit_loop(*args):
        nonlocal stop
        stop=True
    for sig in (signal.SIGINT,signal.SIGTERM):
        signal.signal(sig,exit_loop)
    os.umask(0o077)
    path=RUN/'control.sock'
    path.unlink(missing_ok=True)
    line=gpiod.LineSettings(direction=Direction.OUTPUT,output_value=Value.ACTIVE)
    with gpiod.request_lines('/dev/gpiochip0',consumer='pi3ui-backlight',config={12:line}) as chip, \
            socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as ch:
        ch.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
        ch.setsockopt(socket.SOL_SOCKET,STAMP,1)
        ch.settimeout(.5)
        ch.bind(str(path))
        os.chmod(path,0o600)
        try:
            while not stop:
                try:
                    data,aux,flags,_=ch.recvmsg(2,socket.CMSG_SPACE(CRED.size)+socket.CMSG_SPACE(TS.size))
                except socket.timeout:
                    continue
                state=checked(data,aux,flags)
                if state is not None:chip.set_value(12,Value.ACTIVE if state else Value.INACTIVE)
        finally:
            path.unlink(missing_ok=True)
            with contextlib.suppress(OSError):chip.set_value(12,Value.ACTIVE)


if __name__=='__main__':run()
