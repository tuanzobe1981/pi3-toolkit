"""Offline integration tests. No remote endpoints, real accounts, or system writes."""
import os,sys,socket,subprocess,tempfile,re,unittest
from pathlib import Path
from unittest.mock import MagicMock,patch
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))
import terminal as term, dispatch as wire
def space(*parts):
    out={'__name__':'simulator'}
    text='\n'.join((BASE/(k+'.py')).read_text() for k in parts)
    exec(compile(text,'offline','exec'),out)
    return out
share=space('storage','share','dispatch')
class Apps(unittest.TestCase):
    def setUp(self):
        self.app=share['App']()
        self.app.db=MagicMock()
        self.app.db.listing.return_value=[('Dir',True,0),('test.txt',False,123)]
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app.PROFILE=self.temp.name+'/profile'
    def click(self,act,text=''):
        rows=self.app.handle(act,text)
        self.assertLess(len(wire.send_rows(self.app,rows)),7500)
        return rows
    def test_lan(self):
        line='=;eth0;IPv4;example;_smb._tcp;local;PC.local;192.168.1.20;445;x'
        for q in ['wlan1','lo','eth1']:
            self.assertFalse(share['servers'](line.replace('eth0',q)))
        self.assertEqual(share['servers'](line+'\n'+line),['192.168.1.20'])
        self.assertFalse(share['servers'](line.replace('192.168','203.0')))
        self.app.found=['192.168.1.20']
        self.click('lan');self.click('dev0')
        self.assertEqual(self.app.host,'192.168.1.20')
        self.app.db.connect.assert_not_called()
    def test_profile(self):
        for op,field in [('new',''),('SMB',''),('address','nas.local:445/Files'),('user','demo'),('keep','sample-value')]:
            self.click(op,field)
        profile=Path(self.app.PROFILE)
        self.assertEqual(profile.stat().st_mode&0o777,0o600)
        self.assertNotIn('sample-value',profile.read_text())
        self.assertTrue(self.app.online);self.assertFalse(self.app.password)
        self.click('disconnect');self.click('saved')
        self.assertEqual(self.app.user,'demo');self.assertFalse(self.app.password)
        self.click('forget');self.assertTrue(profile.exists())
        self.click('forgetyes');self.assertFalse(profile.exists())
    def test_transfer(self):
        self.click('NFS');self.click('row1');self.click('cut');self.click('USB');self.click('row0')
        self.click('paste');self.app.db.copy.assert_not_called()
        self.click('agree');self.app.db.copy.assert_called_once_with('Net',('test.txt',),'USB',('Dir',),move=True)
        self.assertIsNone(self.app.clip)
        self.click('agree');self.assertEqual(self.app.db.copy.call_count,1)
    def test_mutations(self):
        self.click('Pi');self.click('row1');self.click('delete');self.click('reload');self.click('agree')
        self.app.db.delete.assert_not_called()
        self.click('row1');self.click('rename');self.click('newname','new.txt');self.click('agree')
        self.app.db.rename.assert_called_once_with('Pi',('test.txt',),'new.txt')
        self.click('reload');self.click('row1');self.click('delete');self.click('agree')
        self.app.db.delete.assert_called_once()
    def test_ui(self):
        for item in self.app.PROTOS:
            self.click('new');self.click(item)
        for action in ['home','export','Pi','USB','disconnect','saved','drop']:
            self.click(action)
        self.app.db.listing.side_effect=PermissionError('sensitive')
        self.assertNotIn('sensitive',str(self.click('Pi')))
    def test_terminal(self):
        t=term.App()
        self.assertIn('Chạy',str(t.handle('open','')))
        self.assertTrue(t.handle('samples',''))
        with patch.object(term,'execute',return_value=(1,'Permission denied','/')) as run:
            for i in range(2,12):t.handle('c'+str(i),'')
            run.assert_not_called()
            txt=wire.send_rows(t,t.handle('run','df -h /'))
            self.assertTrue(txt.startswith(b'H 4 1 1 0 1'))
        for i,text in enumerate(['unknown','permission denied','not found','disk full','read-only file system','timed out','network is unreachable','i/o error']):
            self.assertEqual(term.classify(text,1),i)
        self.assertEqual(term.classify('',124),5)
    def test_wire(self):
        for parts in (('storage','share','dispatch'),('terminal','dispatch')):
            ns=space(*parts)
            a=ns['App']()
            if 'share' in parts:a.search=lambda:None
            self.assertTrue(ns['send_rows'](a,a.handle('open','')).startswith(b'H 0 -1'))
    def test_interactive_worker(self):
        # Same script and descriptor transport as the TFT. Only terminal printf.
        for name in ('terminal',):
            code=(BASE/(name+'.py')).read_text()+'\n'+(BASE/'dispatch.py').read_text()
            a,b=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
            self.addCleanup(a.close);self.addCleanup(b.close)
            self.assertNotEqual(os.getuid(),0)
            with subprocess.Popen([sys.executable,'-I','-B','-c',code],stdin=b,stdout=subprocess.DEVNULL,cwd='/') as proc:
                try:
                    b.close();a.settimeout(10);a.send(b'open\t')
                    self.assertTrue(a.recv(7600).startswith(b'H 0 -1 0 0 0\ninput\t'))
                    if name=='terminal':
                        a.send(b'run\tprintf pi-local');r=a.recv(7600)
                        self.assertTrue(r.startswith(b'H 1 0 0 0 0'))
                        self.assertIn(b'text\t\tpi-local',r)
                finally:a.close()
                self.assertEqual(proc.wait(5),0)
if __name__=='__main__':unittest.main()
