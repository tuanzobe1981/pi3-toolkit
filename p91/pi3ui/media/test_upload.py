"""Portal tests. All paths are temporary. HTTP smoke uses loopback only."""
import http.client
import io
import ipaddress
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from urllib.parse import quote
import upload as u


class ImportTest(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.files=[]
        self.p=u.Portal(self.root,lambda p:p.read_bytes().startswith(b'DEMO'),
                        lambda:self.files.append('import'))
        self.addCleanup(self.p.close)
        self.s=u.Session(self.p,'10.20.30.40')
        free=patch.object(u,'available',return_value=2**34)
        self.space=free.start()
        self.addCleanup(free.stop)

    def write(self,name='abc.mp3',body=b'DEMO',size=None):
        self.s.receive(self.s.key,quote(name),len(body) if size is None else size,io.BytesIO(body))

    def test_private_only(self):
        for ip in ('0.0.0.0','127.0.0.1','203.0.113.1','169.254.1.5','172.32.1.4','8.8.8.8','::1'):
            with self.assertRaises(ValueError): self.p.open(ip)
        for ip in ('192.168.1.123','172.16.255.255','10.1.2.3'): self.assertTrue(u.private(ip))
        self.assertEqual(self.p.status(),('','',0))

    def test_multiple_files(self):
        data=b'DEMO'+os.urandom(2*u.CHUNK+4)
        for name in ['Đất nước 01.mp3','music #2.FLAC','Câu hát.wav']:
            self.write(name,data)
            self.assertEqual((self.root/name).read_bytes(),data)
            self.assertEqual((self.root/name).stat().st_mode&0o777,0o600)
        self.assertEqual(len(self.files),3)
        self.assertEqual(len(list(self.root.iterdir())),3)

    def test_invalid_names(self):
        for name in ['.song.mp3','/mp3.wav','x/y.flac','..','../hi.mp3','b\\a.mp3','a\n.wav',
                     'm:2.flac','file.mp3 ','hot.zip','x.webm','a'*240+'.mp3','a\0.flac']:
            with self.assertRaises(u.Refusal):self.write(name)
        for enc in ['%FF.mp3','%0Z.mp3','%2fabc.mp3','%2E%2E%2Fabc.mp3']:
            with self.assertRaises(u.Refusal):u.filename(enc)
        self.assertEqual(list(self.root.iterdir()),[])
        self.assertFalse(self.files)

    def test_no_overwrite_symlink_or_regular(self):
        dest=self.root/'abc.mp3';dest.mkdir()
        with self.assertRaisesRegex(u.Refusal,'409'):self.write()
        dest.rmdir();dest.symlink_to(self.root/'nowhere')
        with self.assertRaisesRegex(u.Refusal,'409'):self.write()
        dest.unlink();dest.write_bytes(b'good')
        with self.assertRaisesRegex(u.Refusal,'409'):self.write()
        self.assertEqual(dest.read_bytes(),b'good')
        self.assertFalse(self.files)

    def test_close_or_duplicate_during_probe(self):
        def collision(_):
            (self.root/'abc.mp3').write_text('other')
            return True
        self.p.validate=collision
        with self.assertRaisesRegex(u.Refusal,'409'):self.write()
        def close(_):
            self.s.closed=True
            return True
        self.p.validate=close
        with self.assertRaisesRegex(u.Refusal,'403'):self.write('xyz.wav')
        self.assertEqual([p.name for p in self.root.iterdir()],['abc.mp3'])
        self.assertEqual((self.root/'abc.mp3').read_text(),'other')
        self.assertFalse(self.files)

    def test_failure_cleanup(self):
        with self.assertRaisesRegex(u.Refusal,'400'):self.write(size=123456)
        with self.assertRaisesRegex(u.Refusal,'415'):self.write(body=b'invalid')
        with self.assertRaisesRegex(u.Refusal,'507'):self.write(size=2**35)
        self.space.side_effect=[10,0]
        with self.assertRaisesRegex(u.Refusal,'507'):self.write()
        self.assertEqual(list(self.root.iterdir()),[])
        self.assertFalse(self.files)

    def test_pin_and_limit(self):
        self.assertEqual(len(self.s.pin),8)
        self.assertEqual(self.s.unlock(self.s.pin).split()[0],self.s.key)
        for _ in range(5):
            with self.assertRaisesRegex(u.Refusal,'403'):self.s.unlock('not a PIN')
        with self.assertRaisesRegex(u.Refusal,'429'):self.s.unlock(self.s.pin)
        with self.assertRaisesRegex(u.Refusal,'403'):self.s.receive('wrong','x.mp3',1,io.BytesIO(b'1'))
        self.s.deadline=0
        with self.assertRaisesRegex(u.Refusal,'403'):self.write()

    def test_shared_folder_all_formats(self):
        self.p.video_folder=self.root
        self.assertEqual(self.s.unlock(self.s.pin).split()[-1],'2')
        checked=[]
        self.p.validate=lambda path:checked.append(path.suffix) or path.read_bytes()==b'DEMO'
        for ext in u.AUDIO+u.VIDEO+u.DATA:
            name='Tệp thử'+ext.upper()
            self.write(name)
            self.assertEqual((self.root/name).read_bytes(),b'DEMO')
            self.assertEqual((self.root/name).stat().st_mode&0o777,0o600)
        self.assertEqual(checked,list(u.AUDIO+u.VIDEO))
        self.assertEqual(len(self.files),len(u.AUDIO+u.VIDEO+u.DATA))
        with self.assertRaisesRegex(u.Refusal,'415'):self.write('bad.mp4',b'bad')
        with self.assertRaisesRegex(u.Refusal,'415'):self.write('bad.mp3',b'bad')
        self.write('Chung.pdf',b'%PDF-1.5')
        with self.assertRaisesRegex(u.Refusal,'409'):self.write('Chung.pdf',b'%PDF-2')
        self.assertEqual((self.root/'Chung.pdf').read_bytes(),b'%PDF-1.5')
        self.assertIn('Quản lý tệp → Chung',u.PAGE.decode())
        self.assertNotIn('__DATA_EXT__',u.PAGE.decode())

    def test_shared_extension_filter_and_cleanup(self):
        for option in (None,self.root/'videos'):
            self.p.video_folder=option
            with self.assertRaisesRegex(u.Refusal,'400'):self.write('only-in-shared.pdf')
        self.p.video_folder=self.root
        for name in ('test.py','file.exe','demo.html','a.sh','b.cmd','b.js','i.svg',
                     'x.ps1','t.zip.exe','hidden.webm','../a.pdf','/images/x.jpg'):
            with self.assertRaisesRegex(u.Refusal,'400'):self.write(name)
        for body in (b'MZxxx',b'\x7fELF123',b'#!/bin/sh',b' <SCRIPT>',b'<!DOCTYPE html>'):
            with self.assertRaisesRegex(u.Refusal,'415'):self.write('bad.txt',body)
        self.assertEqual(list(self.root.iterdir()),[])
        self.assertFalse(self.files)

    def test_video_destinations(self):
        with self.assertRaisesRegex(u.Refusal,'415'):self.write('film.mp4')
        folder=self.p.video_folder=self.root/'videos'
        folder.mkdir(mode=0o700)
        seen=[]
        self.p.validate=lambda path: seen.append((path.parent,path.suffix)) or True
        for name in ('Hồ sơ.MP4','phim.MOV','a.mkv'):
            self.write(name)
            self.assertEqual((folder/name).read_bytes(),b'DEMO')
            self.assertFalse((self.root/name).exists())
        self.write('song.mp3')
        self.assertEqual(seen,[(folder,'.mp4'),(folder,'.mov'),(folder,'.mkv'),(self.root,'.mp3')])
        self.assertEqual(len(self.files),4)
        with self.assertRaisesRegex(u.Refusal,'409'):self.write('a.mkv')
        with self.assertRaisesRegex(u.Refusal,'400'):self.write('a.webm')
        self.p.validate=lambda path:False
        with self.assertRaisesRegex(u.Refusal,'415'):self.write('invalid.mov')
        self.assertEqual(len(list(folder.iterdir())),3)

    def test_network_binds_single_interface(self):
        server=Mock()
        server.socket.fileno.return_value=123
        host='192.168.2.20'
        for wanted in (b'wlan0',b'eth0'):
            def ioctl(fd,op,req):
                if req.split(bytes(1),1)[0]!=wanted:raise OSError('not up')
                return bytes(20)+socket.inet_aton(host if op==0x8915 else '255.255.255.0')
            with patch.object(u.fcntl,'ioctl',side_effect=ioctl):
                server.socket.setsockopt.reset_mock()
                self.assertEqual(str(u.Server._bind_interface(server,host)),'192.168.2.0/24')
                server.socket.setsockopt.assert_called_once_with(socket.SOL_SOCKET,
                        socket.SO_BINDTODEVICE,wanted+bytes(1))
                with self.assertRaises(ValueError):u.Server._bind_interface(server,'192.168.2.33')
                with self.assertRaises(ValueError):u.Server._bind_interface(server,'192.168.4.1')

    def test_one_long_stream_may_finish(self):
        folder=self.p.video_folder=self.root/'videos'
        folder.mkdir(mode=0o700)
        now=[self.s.deadline-1]
        body=b'DEMO'+bytes(2*u.CHUNK)
        stream=io.BytesIO(body)
        state=Mock()
        state.session=self.s
        self.p.server=state
        self.p.timer=Mock()
        state.clients=set()
        def read(size):
            now[0]+=5
            self.assertFalse(self.s.active())
            self.assertEqual(self.p.status()[2],1)
            with self.assertRaisesRegex(u.Refusal,'403'):self.write('blocked.wav')
            with self.assertRaisesRegex(u.Refusal,'403'):self.s.unlock(self.s.pin)
            return stream.read(size)
        stream.read1=read
        with patch.object(u.time,'monotonic',side_effect=lambda:now[0]):
            self.s.receive(self.s.key,'film.mkv',len(body),stream,
                           lambda dest:self.assertEqual(self.p.status()[2],1))
            self.assertEqual((folder/'film.mkv').read_bytes(),body)
            self.assertEqual(self.p.status(),('','',0))
            self.assertTrue(self.s.closed)
            state.shutdown.assert_called_once()
        self.assertEqual(self.files,['import'])

    def test_expired_transfer_without_progress(self):
        now=[self.s.deadline-1]
        stream=io.BytesIO(b'DEMO')
        def read(size):
            now[0]+=u.IDLE+1
            return b'DEMO'
        stream.read1=read
        with patch.object(u.time,'monotonic',side_effect=lambda:now[0]):
            with self.assertRaisesRegex(u.Refusal,'403'):
                self.s.receive(self.s.key,'stalled.mp3',4,stream)
        self.assertEqual(list(self.root.iterdir()),[])

    def test_loopback_http(self):
        # No local network interface or external client is needed.
        with patch.object(u,'PORT',0), patch.object(u,'private',return_value=True), \
                patch.object(u.Server,'_bind_interface',return_value=ipaddress.ip_network('127.0.0.0/8')):
            self.p.video_folder=self.root/'videos'
            self.p.video_folder.mkdir(mode=0o700)
            try:self.p.open('127.0.0.1')
            except PermissionError:self.skipTest('platform prevents loopback test')
            try:
                server=self.p.server
                server.session.host='127.0.0.1:'+str(server.server_port)
                server.session.origin='http://'+server.session.host
                origin,pin,ttl=self.p.status()
                self.assertIn(ttl,range(1,601))
                def request(method,url,body=b'',**headers):
                    conn=http.client.HTTPConnection(server.session.host,timeout=2)
                    try:
                        conn.request(method,url,body=body,headers=headers)
                        reply=conn.getresponse()
                        return reply.status,reply.read()
                    finally:conn.close()
                self.assertEqual(request('GET','/'),(200,u.PAGE))
                self.assertEqual(request('GET','/',Host='untrusted')[0],403)
                self.assertEqual(request('GET','/foo.mp3')[0],403)
                self.assertEqual(request('POST','/unlock',Origin='http://example.net',**{'X-Pi-Pin':pin})[0],403)
                s,data=request('POST','/unlock',Origin=origin,**{'X-Pi-Pin':pin})
                self.assertEqual(s,200)
                headers={'X-Pi-Key':data.decode().split()[0],'X-Name':quote('Bài nhạc.mp3'),'Origin':origin}
                self.assertEqual(request('PUT','/upload',b'DEMO',**headers)[0],201)
                self.assertEqual(request('PUT','/upload',b'DEMO',**headers)[0],409)
                self.assertEqual(len(self.files),1)
                self.assertEqual((self.root/'Bài nhạc.mp3').read_bytes(),b'DEMO')
                self.assertEqual(data.decode().split()[-1],'1')
                headers['X-Name']=quote('Đường về.mp4')
                self.assertEqual(request('PUT','/upload',b'DEMO',**headers)[0],201)
                self.assertEqual((self.p.video_folder/'Đường về.mp4').read_bytes(),b'DEMO')
                headers['X-Name']=quote('không.webm')
                self.assertEqual(request('PUT','/upload',b'DEMO',**headers)[0],400)
                self.p.video_folder=self.root
                for name in ('Ảnh.jpg','phim.mov','âm thanh.wav','tài liệu.pdf'):
                    headers['X-Name']=quote(name)
                    self.assertEqual(request('PUT','/upload',b'DEMO',**headers)[0],201)
                    self.assertEqual((self.root/name).read_bytes(),b'DEMO')
            finally:
                self.p.close()
            self.assertEqual(self.p.status(),('','',0))
            self.assertTrue(server.session.closed)
            self.assertEqual(server.socket.fileno(),-1)


if __name__=='__main__':unittest.main()
