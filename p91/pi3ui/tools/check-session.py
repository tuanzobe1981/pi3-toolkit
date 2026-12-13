#!/usr/bin/env python3
"""Produce a minimal receipt from an existing Pi SSH session without disclosing endpoints."""
import argparse,datetime,hashlib,json,os,pathlib,runpy,subprocess,contextlib,io
P=pathlib.Path
def get(*args):
    try:
        r=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5)
        return r.stdout.decode().strip()
    except (OSError,UnicodeError,subprocess.TimeoutExpired):return ''
MODEL = r"Raspberry Pi 3 Model B(?: Plus|\+)?(?: Rev [0-9.]+)?"
def remote(action, expected, model_regex, digest, length):
    """Read-only inspection of the board in the existing SSH session."""
    import glob, hashlib, io, json, os, platform, re, shutil, struct, subprocess, sys, tarfile, tempfile
    from pathlib import Path
    def read(p):
        try:
            return Path(p).read_text().strip("\x00\n ")
        except OSError:
            return ""
    def reject(msg):
        print("STOP "+msg, flush=True)
        raise SystemExit(2)
    model=read("/proc/device-tree/model") or read("/sys/firmware/devicetree/base/model")
    if not re.fullmatch(model_regex,model):
        reject("not a Raspberry Pi 3 B/B+")
    kernel=platform.machine()
    bits=8*struct.calcsize("P")
    if kernel not in ("armv7l","armv8l","aarch64","arm64") or bits not in (32,64) or sys.byteorder!="little":
        reject("wrong kernel or ABI")
    abi="arm64" if bits==64 else "armhf"
    if bits==64 and kernel not in ("aarch64","arm64"):
        reject("inconsistent ARM architecture")
    dpkg=shutil.which("dpkg")
    if dpkg and subprocess.check_output([dpkg,"--print-architecture"]).decode().strip()!=abi:
        reject("unsupported userland ABI")
    mid=read("/etc/machine-id").lower()
    if not re.fullmatch("[0-9a-f]{32}",mid) or int(mid,16)==0:
        reject("missing machine-id")
    fp=hashlib.sha256(("pi3ui:"+mid).encode()).hexdigest()[:16]
    distro=" ".join(re.findall(r'^(?:ID|VERSION_ID)="?([A-Za-z0-9._-]+)"?$',read("/etc/os-release"),re.M))
    devices=[]
    for pattern in ["/dev/fb[0-9]*","/dev/spidev0.[01]","/dev/gpiochip0","/dev/input/event[0-9]*"]:
        for dev in sorted(glob.glob(pattern)):
            name=Path(dev).name
            if name.startswith("event"):
                label=read("/sys/class/input/"+name+"/device/name")
                if not re.search(r"touch|ads7846|xpt2046",label,re.I):
                    continue
            suffix=" r" if os.access(dev,os.R_OK) else " -"
            if not name.startswith("event"):
                suffix+="w" if os.access(dev,os.W_OK) else "-"
            if name.startswith("fb"):
                xy=read("/sys/class/graphics/"+name+"/virtual_size")
                if re.fullmatch("[0-9]+,[0-9]+",xy):
                    suffix+=" "+xy
            devices.append(dev+suffix)
    ready=dict(model=model,kernel=kernel,abi=abi,fingerprint=fp,os=distro,devices=devices,
               compiler=bool(shutil.which("g++")),root=os.geteuid()==0)
    print("PI3 "+json.dumps(ready),flush=True)
    if action=="inspect":
        return

def check():
    cli=argparse.ArgumentParser()
    cli.add_argument('--expect',required=True)
    args=cli.parse_args()
    buf=io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:remote('inspect','',MODEL,'',0)
        except SystemExit:raise SystemExit('Unexpected device, no receipt')
    info=json.loads(buf.getvalue().split(' ',1)[1])
    if not args.expect or args.expect!=info.get('fingerprint'):raise SystemExit('Different machine')
    report=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
                model=info['model'],fingerprint=info['fingerprint'],abi=info['abi'],
                ssh_environment=bool(os.getenv('SSH_CONNECTION')),services={})
    report['boot_hint']=hashlib.sha256(P('/proc/sys/kernel/random/boot_id').read_bytes()).hexdigest()[:12]
    report['home_marker']=P('/run/pi3ui-boot-ready').is_file()
    report['wifi_ipv4']=bool(get('ip','-4','-o','addr','show','dev','wlan0','scope','global'))
    try:
        routes=json.loads(get('ip','-4','-j','route','show','default'))
        report['default_ipv4_devices']=sorted({'wlan0' if v.get('dev')=='wlan0' else 'other' for v in routes})
    except ValueError:report['default_ipv4_devices']=None
    for u in ('pi3ui.service','pi3ui-ready.service','pi3ui-wifi.service','pi3ui-weather.timer'):
        report['services'][u]={}
        for action in ['is-active','is-enabled']:
            result=get('systemctl',action,u)
            report['services'][u][action]=result if result in ('active','enabled','inactive','failed','disabled','activating','static','masked','not-found') else 'unknown'
    app=P('/opt/pi3ui/pi-ui')
    if app.is_file() and not app.is_symlink():report['app_sha256']=hashlib.sha256(app.read_bytes()).hexdigest()
    print(json.dumps(report,ensure_ascii=True,indent=2))
if __name__=='__main__':check()
