"""Optional Pi-side Linux IPC preflight using only a private throwaway socket."""
import os
import socket
import stat
import tempfile
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from wifi import LocalSocket

def main():
    if os.geteuid()!=0:
        raise SystemExit('Run under the existing Pi administrator account.')
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='pi3ui-check-') as name:
        folder=Path(name)
        server=LocalSocket(folder)
        try:
            if stat.S_IMODE(server.path.stat().st_mode)!=0o600:
                raise SystemExit('Incorrect permissions on test socket')
            with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as sender:
                sender.settimeout(1)
                # Keep these dummy packets confined to the temporary test socket.
                samples=[(c,(c,None)) for c in ('hold','scan','release')]
                samples.append(('open\nTEST-OPEN',('join',('TEST-OPEN',''))))
                ssid='s'*32
                key='a0'*32
                samples.append(('join\n'+ssid+'\n'+key,('join',(ssid,key))))
                samples.append(('join\nNhà\n short! ',('join',('Nhà',' short! '))))
                for payload,expected in samples:
                    sender.sendto(payload.encode('utf-8'),str(server.path))
                    if server.poll()!=expected:
                        raise SystemExit('Check kernel credentials and timestamp support.')
        finally:
            server.close()
    print('PASS private AF_UNIX, SO_PASSCRED and SO_TIMESTAMPNS_NEW. No NetworkManager interaction.')

if __name__=='__main__':main()
