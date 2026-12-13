"""Optional JDK-to-Python integration. Uses only a temporary loopback TLS server."""
import os,pathlib,shutil,subprocess,sys,tempfile,unittest
from unittest.mock import patch
from types import SimpleNamespace
BASE=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE.parent/'tests'))
from test_transport import Https

def verify():
    src=BASE/'app'/'src'/'main'/'java'/'vn'/'quoctuan'/'piconnect'
    java=['java']
    compiler=['javac'] if shutil.which('javac') else java+['-m','jdk.compiler/com.sun.tools.javac.Main']
    with tempfile.TemporaryDirectory() as temp:
        subprocess.run(compiler+['-encoding','UTF-8','-d',temp,str(src/'Wire.java'),str(BASE/'tests'/'PythonPeer.java')],check=True,timeout=35)
        Https.setUpClass()
        tester=Https('test_routes')
        try:
            tester.setUp()
            tester.app.tft.receive(b'ARM')
            with subprocess.Popen(java+['-cp',temp,'vn.quoctuan.piconnect.PythonPeer',str(tester.port)],
                                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as peer:
                try:
                    marker=peer.stdout.readline().strip()
                    q=tester.app.pair.pending
                    assert q and marker=='APPROVE '+q['id']
                    tester.app.pair.approve(q['id'],True,True,True)
                    peer.stdin.write(q['code']+'\n');peer.stdin.flush()
                    assert peer.stdout.readline().strip()=='DISK_LOW'
                    with patch.object(os,'fstatvfs',return_value=SimpleNamespace(f_bavail=460*256,f_frsize=4096)):
                        peer.stdin.write('READY\n');peer.stdin.flush()
                        assert peer.stdout.readline().strip()=='DISK_DONE'
                    assert sorted(f.name for f in tester.disk.iterdir())==['Android.txt']
                    peer.stdin.write('READY\n');peer.stdin.flush()
                    assert peer.stdout.readline().strip()=='REVOKE'
                    assert (tester.disk/'Large.bin').stat().st_size==1048659
                    assert (tester.disk/'Zero.txt').stat().st_size==0
                    tester.app.pair.revoke(q['id'])
                    peer.stdin.write('OK\n');peer.stdin.flush()
                    result=peer.stdout.readline().strip()
                    assert peer.wait(10)==0 and result.startswith("PASS ")
                    print(result)
                finally:
                    if peer.poll() is None:peer.kill()
        finally:
            tester.doCleanups()
            Https.doClassCleanups()

if __name__=='__main__':verify()
