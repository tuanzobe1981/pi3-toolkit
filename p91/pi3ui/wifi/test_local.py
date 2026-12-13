"""Direct-entry protocol tests using synthetic packets, links and AP clients."""
from pathlib import Path
import os
import socket
import tempfile
import time
import unittest
from unittest.mock import patch,Mock
from test_wifi import FakeNM,FakePortal,HOME
from nm_backend import Link,network_guard
from wifi import (Service,LocalSocket,parse_command,UCRED,STAMP,TIMESTAMPNS_NEW,
                  MAX_AGE_NS,HOLD_TTL,GRACE,AP_TTL,JOIN_TTL)

NAME='Mạng thử'
PW='      TestHere '
JOIN=('join',(NAME,PW))


class Protocol(unittest.TestCase):
    def test_valid(self):
        for cmd in ['scan','hold','release']:
            self.assertEqual(parse_command(cmd.encode()),(cmd,None))
        for pw in (PW,' !\"#$%&()*+-./:;=@[]\\^_{|}~', 'a'*8, 'z'*63, 'F'*64):
            self.assertEqual(parse_command(('join\n'+NAME+'\n'+pw).encode()),('join',(NAME,pw)))
        self.assertEqual(parse_command(('open\n'+NAME).encode()),('join',(NAME,'')))
    def test_invalid(self):
        for packet in (b'join\nname', b'join\n\n12345678',b'join\nnet\n',b'join\nnet\n1234567',
                       b'join\nnet\n01234567\n',b'join\nnet\n'+b'!'*64,b'join\nnet\n'+b'0'*65,
                       b'open\nbad\n',b'open\nx\npassword',b'open\n',b'open\nx\0',
                       b'open\n\xff',b'open\n'+b'x'*33,b'join\nx\n\xf0abcdefg',b'reset'):
            self.assertIsNone(parse_command(packet))
    def test_credentials_and_freshness(self):
        sock=LocalSocket.__new__(LocalSocket)
        sock.sock=Mock()
        def send(uid=0,age=0,flags=0,with_cred=True,with_stamp=True,raw=b'hold'):
            aux=[]
            if with_cred:aux.append((socket.SOL_SOCKET,socket.SCM_CREDENTIALS,UCRED.pack(453,uid,0)))
            if with_stamp:
                sec,nano=divmod(time.time_ns()-age,1000000000)
                aux.append((socket.SOL_SOCKET,TIMESTAMPNS_NEW,STAMP.pack(sec,nano)))
            sock.sock.recvmsg.return_value=(raw,aux,flags,None)
            return sock.poll()
        self.assertEqual(send(),('hold',None))
        self.assertEqual(send(raw=b'join\nnet\n12345678'),('join',('net','12345678')))
        self.assertIsNone(send(uid=1000))
        self.assertIsNone(send(age=MAX_AGE_NS+100000))
        self.assertIsNone(send(flags=socket.MSG_CTRUNC))
        self.assertIsNone(send(flags=socket.MSG_TRUNC))
        self.assertIsNone(send(with_stamp=False))
        self.assertIsNone(send(with_cred=False))
        self.assertEqual(send(raw=b'join\nx\n'),('invalid',None))
    def test_bind_permissions(self):
        with tempfile.TemporaryDirectory() as d,patch('wifi.socket.socket') as ctor,patch('wifi.os.chmod') as chmod:
            p=Path(d)
            sock=LocalSocket(p)
            ctor.assert_called_once_with(socket.AF_UNIX,socket.SOCK_DGRAM)
            ctor.return_value.setsockopt.assert_any_call(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
            ctor.return_value.setsockopt.assert_any_call(socket.SOL_SOCKET,TIMESTAMPNS_NEW,1)
            ctor.return_value.bind.assert_called_once_with(str(p/'local.sock'))
            chmod.assert_called_once_with(p/'local.sock',0o600)
            sock.close()
            (p/'local.sock').write_text('must not be touched')
            with self.assertRaises(RuntimeError):LocalSocket(p)
    def test_station_guard(self):
        with patch('nm_backend.command',return_value='') as cmd:
            self.assertFalse(network_guard(None))
            self.assertEqual(cmd.call_count,1)
            cmd.return_value='0 0 127.0.0.1:22 127.0.0.1:1234 users:(("sshd",pid=1,fd=2))'
            self.assertIn('SSH',network_guard(None))


class Direct(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir=Path(temp.name)
        self.t=0
        self.net=FakeNM()
        self.local=Mock()
        self.guard=''
        self.scan=Mock(return_value=['Nhà',NAME])
        self.service=Service(self.net,FakePortal,self.dir,lambda auto:self.guard,
            self.scan,lambda *_:b'dummy QR',lambda:self.t,self.local)
    def tick(self,cmd=None,delay=1):
        self.t+=delay
        self.local.poll.return_value=(cmd,None) if isinstance(cmd,str) else cmd
        self.service.step()
        for p in self.dir.iterdir():
            if p.is_file():
                self.assertNotIn(PW.encode(),p.read_bytes())
                self.assertEqual(p.stat().st_mode&0o777,0o600)
        status=(self.dir/'status').read_text().splitlines()
        self.assertEqual(len(status),4)
        return status
    def ap(self):
        (self.dir/'request').write_text('start\n')
        self.assertEqual(self.tick()[0],'starting')
        self.assertEqual(self.tick()[0],'ap')
    def test_scan_with_ssh(self):
        self.guard='SSH đang hoạt động'
        self.scan.return_value=[NAME,'A','A','\n','x'*33]+[f'network-{i}' for i in range(55)]
        self.tick('scan')
        names=(self.dir/'networks').read_text().splitlines()
        self.assertEqual(names[:3],['ready',NAME,'A'])
        self.assertEqual(len(names),49)
        self.assertEqual(self.net.log,[])
        self.assertEqual(self.tick(JOIN),['error',HOME.ssid,HOME.ip,self.guard])
        self.assertEqual(self.net.current,HOME)
        self.scan.side_effect=RuntimeError
        self.tick('scan')
        self.assertEqual((self.dir/'networks').read_text(),'error\n')
    def test_hold_release_and_expire(self):
        self.net.current=Link(True)
        self.tick()
        self.tick('hold',GRACE-1)
        for i in range(10):self.assertEqual(self.tick('hold',15)[0],'offline')
        self.assertEqual(self.tick('release')[0],'starting')
        self.assertEqual(self.tick()[0],'ap')
        self.assertEqual(self.tick('hold',AP_TTL+1)[0],'error')
    def test_hold_if_screen_crashes(self):
        self.net.current=Link(True)
        self.tick()
        self.tick('hold',GRACE)
        self.assertEqual(self.tick(delay=HOLD_TTL+1)[0],'starting')
    def test_direct_success_duplicate_and_unknown(self):
        self.tick('scan')
        self.assertEqual(self.tick(JOIN)[0],'joining')
        self.tick(JOIN)
        self.assertEqual(self.tick()[0:2],['online',NAME])
        self.assertFalse(self.net.hidden)
        self.tick(JOIN)
        self.assertEqual(self.net.log,['/trial'])
        self.assertEqual(self.net.saved,['/new'])
        self.assertEqual(self.tick(('join',('Hidden','')),9)[0],'joining')
        self.tick()
        self.assertTrue(self.net.hidden)
        self.assertEqual(self.tick()[0:2],['online','Hidden'])
    def test_new_ssh_after_submission(self):
        self.tick(JOIN)
        self.guard='SSH đang hoạt động'
        self.assertEqual(self.tick(),['error',HOME.ssid,HOME.ip,self.guard])
        self.assertEqual(self.net.log,[])
    def test_invalid_and_stale(self):
        self.assertEqual(self.tick('invalid')[0],'error')
        self.assertEqual(self.tick(JOIN)[0],'joining')
        self.assertEqual(self.tick(delay=JOIN_TTL+1)[0],'error')
        self.assertEqual(self.net.log,[])
    def test_ap_cache_direct_success(self):
        self.ap()
        portal=self.service.web
        self.tick('scan')
        self.assertEqual(self.scan.call_count,1)
        self.assertIn(NAME,(self.dir/'networks').read_text())
        self.assertEqual(self.tick(JOIN)[0],'joining')
        self.assertTrue(portal.closed)
        self.tick()
        self.assertEqual(self.tick()[0:2],['online',NAME])
        self.assertEqual(self.net.log,['/ap','stop/ap','/trial'])
    def test_ap_ssh_race(self):
        self.ap()
        self.service.web.input=JOIN[1]
        self.assertEqual(self.tick()[0],'joining')
        self.guard='SSH đang hoạt động'
        self.assertEqual(self.tick(delay=2)[0],'error')
        self.assertEqual(self.tick(delay=9)[0],'ap')
        self.assertTrue((self.dir/'qr.pbm').exists())
        self.assertEqual(self.net.log,['/ap'])
    def test_restore_on_failure(self):
        self.net.simulate_failure=True
        self.tick(JOIN)
        self.tick()
        self.assertEqual(self.tick(delay=JOIN_TTL+1)[0],'error')
        self.assertEqual(self.net.current,HOME)
        self.assertEqual(self.net.saved,[])
    def test_external_switch_before_submit(self):
        self.tick(JOIN)
        external=Link(True,'/external','/other','Other','10.1.2.3')
        self.net.current=external
        self.assertEqual(self.tick()[0],'error')
        self.assertEqual(self.net.current,external)
        self.assertEqual(self.net.log,[])

if __name__=='__main__':unittest.main()
