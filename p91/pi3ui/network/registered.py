#!/usr/bin/python3 -I
"""Read only the site-installed client and ask it to submit a normal inventory report."""
import hashlib, json, os, stat, sys, types, time
from pathlib import Path
from urllib.parse import urlsplit

EXPECTED='e5a47d50a642ca1864e0234a5c81c52b68ef91245124314956934cd123d34f3d'
IDENTITY='00000000-0000-4000-8000-000000000000'
BINDING=Path('/etc/pi3ui/registered-paths.json')
ACK=Path('/run/pi3ui-ip-report/last-ack')

def verify(path):
    if not path.is_absolute() or path.resolve(strict=True)!=path:raise ValueError()
    for p in [path,*path.parents]:
        s=p.lstat()
        if s.st_uid or s.st_mode&0o022 or not (stat.S_ISREG(s.st_mode) if p==path else stat.S_ISDIR(s.st_mode)):
            raise ValueError()

def client(agentfile,configfile):
    verify(agentfile);verify(configfile)
    if configfile.stat().st_mode&0o077:raise ValueError()
    source=agentfile.read_bytes()
    if hashlib.sha256(source).hexdigest()!=EXPECTED:raise ValueError()
    mod=types.ModuleType('registered_linux_client')
    mod.__file__=str(agentfile)
    exec(compile(source,str(agentfile),'exec'),mod.__dict__)
    if mod.VERSION!='linux-2.5':raise ValueError()
    cfg=mod.configuration(configfile)
    if cfg.get('MachineId')!=IDENTITY:raise ValueError()
    # configuration() enforces authenticated HTTPS origin, port and /ssh path.
    if urlsplit(cfg['ServerUrl']).scheme!='https':raise ValueError()
    return mod,cfg

def report(data,agent,cfg):
    if data['version']!=1 or cfg['MachineId']!=IDENTITY:raise ValueError()
    allowed={(link['name'],ip) for link in data['interfaces'] for ip in link['ipv4']}
    if not allowed:raise ValueError()
    raw=agent.report(cfg)
    if raw['machine_id']!=IDENTITY:raise ValueError()
    # Post only addresses that still exist in the live registered agent inventory.
    keep=[a for a in raw['info']['addresses'] if (a['interface'],a['ip']) in allowed]
    if {(x['interface'],x['ip']) for x in keep}!=allowed:raise ValueError()
    primary=data['primary']
    if primary:
        lead=(primary['interface'],primary['address'])
        if lead not in allowed:raise ValueError()
        keep.sort(key=lambda a:(a['interface'],a['ip'])!=lead)
    raw['info']['addresses']=keep
    result=agent.post(cfg,'/api/report',raw)
    return result.get('ok') is True and result.get('machine_id')==IDENTITY

def main():
    if os.geteuid()!=0:raise ValueError()
    os.umask(0o077)
    mid=Path('/etc/machine-id').read_text().strip().lower()
    if hashlib.sha256(('pi3ui:'+mid).encode()).hexdigest()[:16]!='55f0c641ababe2b3':raise ValueError()
    if len(sys.argv)==4 and sys.argv[1]=='--bind':
        paths=[str(Path(p)) for p in sys.argv[2:]]
        client(*(Path(p) for p in paths))
        with BINDING.open('x',encoding='utf-8') as f:
            json.dump(paths,f)
        return 0
    if len(sys.argv)!=1:raise ValueError()
    verify(BINDING)
    paths=json.loads(BINDING.read_text())
    agent,cfg=client(*(Path(p) for p in paths))
    data=json.loads(sys.stdin.buffer.read(16384))
    if not report(data,agent,cfg):return 1
    # A local check can observe acknowledgement time without seeing the addresses.
    ACK.write_text(str(time.monotonic_ns())+'\n',encoding='ascii')
    return 0

if __name__=='__main__':
    try:status=main()
    except Exception:status=1
    raise SystemExit(status)
