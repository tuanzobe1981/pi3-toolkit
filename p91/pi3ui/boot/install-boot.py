#!/usr/bin/env python3
"""Install startup units without starting/restarting the UI or rebooting the machine."""
import argparse,re,subprocess,os
from settings import base,dest,update,restore,Path
units=['pi3ui.service','pi3ui-ready.service']
source=Path(__file__).resolve().parent
opt=argparse.ArgumentParser(description=__doc__)
opt.add_argument('--root',default='/')
opt.add_argument('--restore')
opt.add_argument('--apply',action='store_true')
backend=opt.add_mutually_exclusive_group()
backend.add_argument('--spi-ili9488',action='store_true')
backend.add_argument('--fb')
opt.add_argument('--touch')
opt.add_argument('--swap',action='store_true')
opt.add_argument('--rotate',choices=('0','180'))
opt.add_argument('--spi-hz',type=int)
opt.add_argument('--no-touch',action='store_true')
opt.add_argument('--cal')
a=opt.parse_args()
top=base(a.root)
paths=['etc/systemd/system/'+u for u in units]
env='etc/default/pi3ui'
if a.restore:
    restore(top,a.restore,'service',paths+[env],a.apply)
    if a.apply and top==Path('/'):subprocess.run(['systemctl','daemon-reload'],check=True)
    raise SystemExit(0)
if a.spi_ili9488:
    if a.touch:opt.error('--touch belongs to framebuffer mode')
    args=['--spi-ili9488']
elif a.fb and re.fullmatch('/dev/fb[0-9]+',a.fb):
    args=['--fb',a.fb]
    if a.touch:
        if not re.fullmatch('/dev/input/event[0-9]+',a.touch):opt.error('Expected /dev/input/eventN')
        args+=['--touch',a.touch]
else:opt.error('Choose --spi-ili9488 or --fb /dev/fbN')
if a.no_touch and (a.cal or a.swap or a.touch):opt.error('Conflicting touch options')
if a.no_touch:args.append('--no-touch')
if a.rotate:args+=['--rotate',a.rotate]
if a.spi_hz is not None:
    if not a.spi_ili9488 or a.spi_hz not in (4000000,6000000,8000000,10000000,12000000,14000000,16000000,18000000,20000000):opt.error('Invalid SPI clock or display mode')
    args+=['--spi-hz',str(a.spi_hz)]
if a.swap:args.append('--swap')
if a.cal:
    if not re.fullmatch(r'[0-9]{1,5}(,[0-9]{1,5}){3}',a.cal):opt.error('Expected --cal X0,X1,Y0,Y1')
    u,v,w,x=map(int,a.cal.split(','))
    if u==v or w==x or max(u,v,w,x)>65535:opt.error('Invalid calibration endpoints')
    args+=['--cal',a.cal]
exe=dest(top,'opt/pi3ui/pi-ui')
if a.apply and top==Path('/'):
    if not os.access(exe,os.X_OK):opt.error('Install /opt/pi3ui/pi-ui first')
    for p in (exe,exe.parent):
        if p.stat().st_uid!=0 or p.stat().st_mode&0o022:opt.error('Root-owned executable and folder required, without group or other write access')
changes={path:(source/u).read_bytes() for path,u in zip(paths,units)}
changes[env]=('PI_UI_ARGS="'+' '.join(args)+'"\n').encode()
print(changes[env].decode().strip())
update(top,changes,'service',a.apply)
if a.apply and top==Path('/'):
    subprocess.run(['systemctl','daemon-reload'],check=True)
    subprocess.run(['systemctl','enable']+units,check=True)
    print('Enabled for next boot. No reboot or live service start requested.')
