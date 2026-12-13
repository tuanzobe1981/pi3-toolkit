#!/usr/bin/env python3
"""Dry-run by default. Preserve the console, boot device and networking."""
import argparse,re
from settings import base,dest,update,restore,Path
opt=argparse.ArgumentParser(description=__doc__)
opt.add_argument('--root',default='/')
opt.add_argument('--restore')
opt.add_argument('--apply',action='store_true')
opt.add_argument('--spi',action='store_true')
a=opt.parse_args()
top=base(a.root)
locations=['boot/firmware','boot']
if a.restore:
    restore(top,a.restore,'boot',[d+'/'+x+'.txt' for d in locations for x in ('config','cmdline')],a.apply)
    raise SystemExit(0)
folder=next((d for d in locations if all((top/d/(n+'.txt')).is_file() for n in ('config','cmdline'))),None)
if folder is None:opt.error('Missing boot config.txt and cmdline.txt')
config=folder+'/config.txt'
cmdline=folder+'/cmdline.txt'
data=dest(top,config).read_bytes().decode('utf-8')
cmd=dest(top,cmdline).read_bytes().decode('utf-8')
if len(cmd.splitlines())!=1 or not any(t.startswith('root=') for t in cmd.split()):
    opt.error('Expected a single Raspberry Pi kernel command line containing root=')
if re.search(r'(?m)^\s*cmdline\s*=',data):
    opt.error('Nonstandard cmdline selection. Review manually.')
parts=cmd.split()
extra=[s for s in ('quiet','logo.nologo','loglevel=3','systemd.show_status=false') if not any(t.split('=')[0]==s.split('=')[0] for t in parts)]
if 'debug' in parts or 'ignore_loglevel' in parts:
    print('Existing kernel debugging options preserved. Some messages can remain visible.')
active=[re.sub(r'\s+','',line.partition('#')[0]) for line in data.splitlines()]
append=[]
if 'disable_splash=1' not in active:append.append('disable_splash=1')
if a.spi and 'dtparam=spi=on' not in active:
    if 'dtparam=spi=off' in active:opt.error('Explicit SPI off setting. Resolve manually.')
    append.append('dtparam=spi=on')
if 'splash' in parts:print('Existing splash option preserved. Check Plymouth if it controls the same panel.')
if any(t.startswith('include') for t in active):print('Review included configuration files separately for conflicts.')
changes={}
if extra:
    print('cmdline.txt +',' '.join(extra))
    core=cmd.rstrip('\r\n')
    changes[cmdline]=(core+' '+' '.join(extra)+cmd[len(core):]).encode()
if append:
    print('config.txt +',append)
    sep='\r\n' if '\r\n' in data else '\n'
    changes[config]=(data+sep+'[all]'+sep+'# Pi3UI'+sep+sep.join(append)+sep).encode()
update(top,changes,'boot',a.apply)
