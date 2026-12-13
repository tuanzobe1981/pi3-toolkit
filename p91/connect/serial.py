"""Explicit, exclusive one-second RX preview from an enumerated USB serial device."""
import os,termios,fcntl,select,time,re
from .state import need

def observe(q,hw):
    port=q['port'];baud=q.get('baud','115200')
    available=[n for d in hw['usb'] for n in d.get('serial_nodes',[])]
    name=os.path.basename(port)
    need(re.fullmatch(r'tty(?:USB|ACM)[0-9]{1,3}',name) and (name in available or '/dev/'+name in available))
    need(baud in ('9600','19200','38400','57600','115200'))
    fd=os.open('/dev/'+name,os.O_RDONLY|os.O_NOCTTY|os.O_NONBLOCK|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        old=termios.tcgetattr(fd)
        try:
            cfg=termios.tcgetattr(fd)
            cfg[0]=cfg[1]=cfg[3]=0;cfg[2]=termios.CS8|termios.CREAD|termios.CLOCAL
            cfg[4]=cfg[5]=getattr(termios,'B'+baud)
            termios.tcsetattr(fd,termios.TCSANOW,cfg)
            end=time.monotonic()+1;buf=bytearray()
            while len(buf)<4096 and select.select([fd],[],[],max(0,end-time.monotonic()))[0]:
                block=os.read(fd,4096-len(buf))
                if not block:break
                buf.extend(block)
            return dict(text=buf.decode('utf8','replace'),bytes=len(buf))
        finally:termios.tcsetattr(fd,termios.TCSANOW,old)
    finally:os.close(fd)

