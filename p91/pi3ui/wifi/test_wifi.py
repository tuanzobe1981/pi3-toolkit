"""No live sockets, device, system bus, network or credentials are used."""
import importlib.util
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from nm_backend import ADDR, Link, Owned, network_guard, scan
from wifi import Service, qr, GRACE, AP_TTL, JOIN_TTL

HOME=Link(True,'/home','/old','Nhà','192.168.1.15')


class FakeNM:
    def __init__(self):
        self.current=HOME
        self.log=[]
        self.saved=[]
        self.simulate_failure=False
    def link(self):return self.current
    def create(self,ssid,password,ap,hidden=False):
        path='/ap' if ap else '/trial'
        self.log.append(path)
        if ap:
            assert len(password)==16 and ssid.startswith('PI3-')
            self.current=Link(True,path,'/setup',ssid,ADDR,True)
        else:
            self.hidden=hidden
            self.current=Link(True,path,'/new',ssid,'' if self.simulate_failure else '10.0.0.3')
        return Owned(self.current.profile,path,{})
    def commit(self,owned):self.saved.append(owned.profile)
    def stop(self,owned):
        if self.current.path==owned.path:
            self.current=Link(True)
            self.log.append('stop'+owned.path)
    def restore(self,path):
        assert self.current.path=='/' and path=='/old'
        self.log.append('restore')
        self.current=HOME


class FakePortal:
    def __init__(self,ssids):
        self.ssids=ssids
        self.input=None
        self.closed=False
    def poll(self):return self.input
    def close(self):self.closed=True


class Tests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir=Path(temp.name)
        self.clock=0
        self.nm=FakeNM()
        self.reject=''
        def scanner():
            self.nm.log.append('scan')
            return ['Mới','Khác']
        self.s=Service(self.nm,FakePortal,self.dir,lambda auto:self.reject,scanner,
                       lambda *args:b'test barcode',lambda:self.clock)
    def step(self,delay=1,action=None):
        self.clock+=delay
        if action:(self.dir/'request').write_text(action+'\n')
        self.s.step()
        status=(self.dir/'status').read_text().splitlines()
        self.assertEqual(len(status),4)
        self.assertEqual(status[0],self.s.state)
        return status
    def ap(self):
        self.assertEqual(self.step(action='start')[0],'starting')
        status=self.step()
        self.assertEqual(status[:3],['ap',self.s.apname,ADDR])
        self.assertEqual(self.s.web.ssids,['Mới','Khác'])
        self.assertEqual(self.nm.log,['scan','/ap'])
        self.assertEqual(self.s.qrfile.stat().st_mode&0o777,0o600)
    def submit(self,name='Mới'):
        self.ap()
        web=self.s.web
        web.input=(name,'example test password')
        self.assertEqual(self.step()[0],'joining')
        self.assertTrue(web.closed)
        self.assertFalse(self.s.qrfile.exists())
        self.step(2)
        self.assertEqual(self.nm.log[-2:],['stop/ap','/trial'])
        self.assertNotIn('example test password',(self.dir/'status').read_text())
    def test_connected_untouched(self):
        for wait in (1,120,240,300):self.assertEqual(self.step(wait)[0],'online')
        self.assertEqual(self.nm.log,[])
    def test_automatic_after_ready_once(self):
        self.nm.current=Link()
        self.step(120)
        self.nm.current=Link(True)
        self.step()
        self.step(GRACE-1)
        self.assertEqual(self.nm.log,[])
        self.assertEqual(self.step()[0],'starting')
        self.assertEqual(self.step()[0],'ap')
        self.assertEqual(self.step(AP_TTL+1)[0],'error')
        self.step(12)
        self.step(GRACE+10)
        self.assertEqual(self.nm.log,['scan','/ap','stop/ap'])
    def test_ssh_block(self):
        self.reject='SSH đang hoạt động'
        self.assertEqual(self.step(action='start')[3],self.reject)
        self.nm.current=Link(True)
        self.step(10)
        self.step(GRACE+5)
        self.assertEqual(self.nm.log,[])
    def test_success(self):
        self.submit()
        self.assertEqual(self.step()[:3],['online','Mới','10.0.0.3'])
        self.assertFalse(self.nm.hidden)
        self.assertEqual(self.nm.saved,['/new'])
        self.s.finish()
        self.assertEqual(self.nm.current.profile,'/new')
    def test_failure(self):
        self.nm.simulate_failure=True
        self.submit('Mạng ẩn')
        self.assertTrue(self.nm.hidden)
        self.assertEqual(self.step(JOIN_TTL+1)[0],'error')
        self.assertEqual(self.nm.saved,[])
        self.assertEqual(self.nm.current,HOME)
    def test_stop(self):
        self.ap()
        self.step(action='stop')
        self.assertFalse(self.s.qrfile.exists())
        self.assertEqual(self.nm.current,HOME)
    def test_lost_ap(self):
        self.ap()
        self.nm.current=Link(True)
        self.assertEqual(self.step()[0],'error')
        self.assertEqual(self.nm.current,HOME)
    def test_external_switch(self):
        self.ap()
        other=Link(True,'/other','/external','External','10.1.1.2')
        self.nm.current=other
        self.assertEqual(self.step()[0],'error')
        self.assertEqual(self.nm.current,other)
        self.assertNotIn('restore',self.nm.log)
    def test_network_guard(self):
        with patch('nm_backend.command') as cmd:
            cmd.return_value='0 0 10.0.1.1:2222 10.0.1.2:12345 users:(("sshd",pid=2,fd=4))'
            self.assertIn('SSH',network_guard(False))
            cmd.side_effect=['','[{"dst":"192.168.4.0/24"}]','','[{"dst":"default"}]','','[]']
            self.assertIn('IP',network_guard(False))
            self.assertTrue(network_guard(True))
            self.assertEqual(network_guard(False),'')
    def test_tunnel(self):
        with patch('nm_backend.command') as cmd:
            outbound='0 0 10.0.0.2:40123 10.0.0.5:22 users:(("ssh",pid=2,fd=4))'
            loopback='0 0 127.0.0.1:22 127.0.0.1:44042 users:(("sshd-session",pid=201,fd=4))'
            cmd.side_effect=[outbound,'[]',outbound,outbound+'\n'+loopback]
            self.assertEqual(network_guard(False),'')
            self.assertIn('SSH',network_guard(True))
            self.assertIn('SSH',network_guard(False))
    def test_scan(self):
        with patch('nm_backend.command',return_value='Nhà\nwifi:5\nNhà\n\n'):
            self.assertEqual(scan(),['Nhà','wifi:5'])
    @unittest.skipUnless(importlib.util.find_spec('qrcode'),'install python3-qrcode')
    def test_qr(self):
        lines=qr('PI3-ABCDEF','ABCDEFGH23456789').splitlines()
        self.assertEqual(lines[:2],[b'P1',b'41 41'])
        self.assertEqual(len(lines),43)
        for i,r in enumerate(lines[2:]):
            bits=r.split()
            self.assertEqual(len(bits),41)
            self.assertLessEqual(set(bits),{b'0',b'1'})
            if i<4 or i>=37:self.assertEqual(set(bits),{b'0'})
            else:self.assertEqual(set(bits[:4]+bits[-4:]),{b'0'})


if __name__=='__main__': unittest.main()
