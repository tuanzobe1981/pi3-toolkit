#!/usr/bin/python3
"""Pi Connect 09.1. Systemd supervises the process pair. No desktop required."""
import sys,os
from pathlib import Path
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))
if __name__=='__main__' and sys.argv[1:]==['gpt']:
    from connect.assistant import gpt
    try:gpt()
    except Exception:sys.exit(1)
    sys.exit(0)

import contextlib,grp,pwd,ssl,signal,socket,hashlib,subprocess,threading,time
from connect import broker,hardware,fieldnet
from connect.api import Core,Server
from connect.state import need
ETC=Path('/etc/pi-connect')
HOME=Path('/var/lib/pi-connect')
RUNTIME=Path('/run/pi-connect')

def tls_context(folder):
    cert=folder/'server.crt';key=folder/'server.key'
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(str(cert),str(key))
    fp=hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest().upper()
    return ctx,fp[:16]

def announce(tag):
    try:
        return subprocess.Popen(['/usr/bin/avahi-publish-service','Pi Connect '+tag[:6],'_piconnect._tcp','9443','v=1','tag='+tag],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    except OSError:return None

def worker(ui,rpc):
    account=pwd.getpwnam('pi3media')
    groups=[]
    for group in ('dialout','lp','scanner'):
        with contextlib.suppress(KeyError):groups.append(grp.getgrnam(group).gr_gid)
    # Read only the TLS identity while privileged. Never forward private keys to the app.
    tls,tag=tls_context(ETC)
    os.setgroups(groups);os.setgid(account.pw_gid);os.setuid(account.pw_uid)
    need(os.geteuid()==account.pw_uid and os.geteuid()!=0)
    os.environ['HOME']=str(HOME)
    from connect.video import Video
    app=Core(HOME,tag,rpc,video=Video(HOME))
    server=Server(('0.0.0.0',9443),app,tls)
    hardware.watch();app.tft.start(ui)
    def dns():
        while True:
            p=announce(tag)
            if p:p.wait()
            time.sleep(45)
    threading.Thread(target=dns,daemon=True).start()
    print('Pi Connect ready',flush=True)
    server.serve_forever(poll_interval=.7)

def main():
    need(os.geteuid()==0)
    os.umask(0o077)
    path=RUNTIME/'tft.sock'
    if path.is_socket():path.unlink()
    ui=socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET)
    ui.bind(str(path));os.chmod(path,0o600);ui.listen(2)
    pairs=[socket.socketpair() for _ in range(3)]
    pid=os.fork()
    if not pid:
        for a,b in pairs:a.close();b.settimeout(48)
        try:worker(ui,broker.Client([b for a,b in pairs]))
        except Exception as exc:
            print('Pi Connect worker exit · '+type(exc).__name__,file=sys.stderr,flush=True)
        os._exit(1)
    ui.close()
    parent=broker.Broker()
    for a,b in pairs:
        b.close();threading.Thread(target=parent.serve,args=(a,),daemon=True).start()
    def stop(*_):
        with contextlib.suppress(ProcessLookupError):os.kill(pid,signal.SIGTERM)
    signal.signal(signal.SIGTERM,stop)
    fieldnet.start();camera=hardware.watch_camera()
    try:return os.waitpid(pid,0)[1] and 1
    finally:
        camera.set();parent.temp.close();fieldnet.close()
        with contextlib.suppress(OSError):path.unlink()
if __name__=='__main__':sys.exit(main())

