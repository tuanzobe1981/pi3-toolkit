"""Offline fixtures. No access to network, physical cameras or credentials."""
import asyncio
import json
import socket
from pathlib import Path
import stat
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import camera as c

HOST='192.168.12.45'
URL='http://'+HOST+'/ISAPI/Streaming/channels/101/picture'
ROW={'name':'Cổng 1','url':URL}
PROF=c._profile(ROW)
JPG=b'\xff\xd8\xffsample\xff\xd9'
OK=b'HTTP/1.1 200 OK\r\nContent-Type: image/jpeg\r\nContent-Length: '+str(len(JPG)).encode()+b'\r\n\r\n'+JPG
DIGEST=(b'HTTP/1.1 401 Unauthorized\r\nWWW-Authenticate: Digest realm="camera",'
        b'nonce="test", algorithm=SHA-256, qop="auth"\r\n\r\n')


class Config(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path=Path(root.name)/'cameras.json'
        self.enterContext(patch.object(c,'CONFIG',self.path))

    def create(self, rows):
        self.path.write_text(json.dumps({'cameras':rows}))
        self.path.chmod(0o640)

    def test_missing_or_empty(self):
        self.assertEqual(c.describe(99)[:2],(0,'warn'))
        with patch.object(c,'_load',return_value=[]):
            self.assertEqual(c.describe(-10)[:2],(0,'warn'))

    def test_metadata_is_local_and_redacted(self):
        p=c._profile({**ROW,'auth':'digest','username':'viewer','password':'local-test'})
        with patch.object(c,'_load',return_value=[PROF,p]), patch.object(c,'_direct') as routes:
            key,mode,lines=c.describe(100)
            self.assertEqual((key,mode),(1,'ok'))
            self.assertEqual(c.describe(-1)[0],0)
            self.assertIn('2/2',lines[0])
            self.assertLessEqual(len(lines),6)
            self.assertTrue(all(len(row)<=38 for row in lines))
            for secret in ('viewer','local-test','ISAPI'):
                self.assertNotIn(secret,str(lines)+repr(p))
            routes.assert_not_called()

    def test_mode_owner_and_link(self):
        self.create([ROW])
        self.path.chmod(0o644)
        self.assertEqual(c.describe(0)[1],'error')
        self.path.chmod(0o640)
        props=dict(st_mode=stat.S_IFREG|0o640,st_nlink=1,st_uid=0,
                   st_gid=777,st_size=self.path.stat().st_size)
        with patch.object(c.os,'fstat',return_value=SimpleNamespace(**props)),\
                patch.object(c.grp,'getgrnam',return_value=SimpleNamespace(gr_gid=777)):
            self.assertEqual(c.describe(0)[1],'ok')
            with patch.object(c.os,'fstat',return_value=SimpleNamespace(**{**props,'st_uid':102})):
                self.assertEqual(c.describe(0)[1],'error')
        src=self.path.with_name('other')
        self.path.rename(src)
        self.path.symlink_to(src)
        self.assertEqual(c.describe(0)[1],'error')

    def test_allow_only_direct_private_url(self):
        for url in ('file:///etc/passwd','http://169.254.169.254/x','http://127.0.0.1/f',
                    'http://10.1.1.1/a?password=secret','http://192.168.1.2/../secret',
                    'http://10.2.0.4/\r\nfoo','http://camera.home/img','https://10.1.2.3/',
                    'http://10.1.2.3///offsite','http://10.1.2.3:65536/img',
                    'http://10.1.1.1/img#x','http://user:pwd@10.1.2.3/img',
                    'http://172.32.0.7/img','https://[::1]/jpeg','http://1.1.1.1/img'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                c._profile({**ROW,'url':url})
        camera=c._profile({**ROW,'url':'https://172.19.7.4:8443/cgi-bin/snapshot.cgi?channel=1'})
        self.assertEqual(camera.port,8443)
        self.assertTrue(camera.tls)

    def test_auth_policies(self):
        for row in ({'auth':'basic','username':'test','password':'demo'},
                    {'auth':'digest','username':'missing'},
                    {'auth':'discover'},{'auth':'none','password':'nope'},
                    {'url':URL,'token':'invalid'}):
            with self.assertRaises(ValueError):
                c._profile({**ROW,**row})

    def test_lan_route(self):
        routes=self.path.with_name('route')
        local=self.path.with_name('local')
        local.write_text('|-- 192.168.12.1\n  /32 host LOCAL\n')
        route='Iface Destination Gateway Flags RefCnt Use Metric Mask\n'
        route+='eth0 00000000 01FF000A 0003 0 0 20 00000000\n'
        route+='eth0 000CA8C0 00000000 0001 0 0 10 00FFFFFF\n'
        routes.write_text(route)
        with patch.object(c,'ROUTES',routes), patch.object(c,'LOCAL',local):
            self.assertTrue(c._direct(HOST))
            self.assertTrue(c._direct(HOST,True,'192.168.12.1'))
            self.assertFalse(c._direct(HOST,True,'192.168.12.55'))
            for ip in ('192.168.12.1','192.168.12.0','192.168.12.255','10.0.0.4','127.0.0.1'):
                self.assertFalse(c._direct(ip))
            routes.write_text(route+'tun0 2D0CA8C0 00000000 0001 0 0 5 FFFFFFFF\n')
            self.assertFalse(c._direct(HOST))
            self.assertTrue(c._direct(HOST,True))
            routes.write_text(route.replace('eth0','wlan0'))
            self.assertTrue(c._direct(HOST))
            self.assertFalse(c._direct(HOST,True))
            routes.write_text(route.replace('eth0','wlan0') + 'eth0 000CA8C0 00000000 0001 0 0 4096 00FFFFFF\n')
            self.assertTrue(c._direct(HOST,True,'192.168.12.1'))


class Peer:
    def __init__(self):
        self.streams=[]
        self.sent=[]
        self.closed=0
    async def connect(self,host,port,**kwargs):
        reader=asyncio.StreamReader()
        reader.feed_data(self.streams.pop(0))
        reader.feed_eof()
        return reader,self
    def get_extra_info(self,key):
        return HOST,80
    def write(self,data):
        self.sent.append(data)
    async def drain(self):
        pass
    def close(self):
        self.closed+=1


class Transport(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.peer=Peer()
        self.enterContext(patch.object(c.asyncio,'open_connection',self.peer.connect))
        self.direct=self.enterContext(patch.object(c,'_direct',return_value=True))

    async def test_get_only(self):
        self.peer.streams=[OK]
        self.assertEqual(await c._Client(PROF).jpeg(),JPG)
        self.assertEqual(self.peer.closed,1)
        self.assertTrue(self.peer.sent[0].startswith(b'GET /ISAPI/'))
        self.assertIn(b'Cache-Control: no-cache',self.peer.sent[0])
        self.assertNotIn(b'Authorization:',self.peer.sent[0])

    async def test_no_route(self):
        self.direct.return_value=False
        with self.assertRaises(c.CameraError):
            await c._Client(PROF).jpeg()
        self.assertFalse(self.peer.sent)

    async def test_digest_one_challenge(self):
        profile=c._profile({**ROW,'auth':'digest','username':'viewer','password':'local-test'})
        self.peer.streams=[DIGEST,OK,OK]
        client=c._Client(profile)
        self.assertEqual(await client.jpeg(),JPG)
        self.assertEqual(await client.jpeg(),JPG)
        self.assertNotIn(b'Authorization',self.peer.sent[0])
        self.assertIn(b'Authorization: Digest ',self.peer.sent[1])
        self.assertIn(b'nc=00000002',self.peer.sent[2])
        self.assertNotIn(b'local-test',b''.join(self.peer.sent))

    async def test_failed_login_stops(self):
        profile=c._profile({**ROW,'auth':'digest','username':'viewer','password':'local-test'})
        self.peer.streams=[DIGEST,DIGEST]
        with self.assertRaises(c.CameraError):
            await c._Client(profile).jpeg()
        self.assertEqual(len(self.peer.sent),2)

    async def test_no_redirect(self):
        self.peer.streams=[b'HTTP/1.1 302 Found\r\nLocation: http://10.1.2.3/abc\r\n\r\n']
        with self.assertRaises(c.CameraError):
            await c._Client(PROF).jpeg()
        self.assertEqual(len(self.peer.sent),1)

    async def test_jpeg_limits(self):
        for raw in (OK.replace(b'image/jpeg',b'text/html'),
                    b'HTTP/1.1 200 OK\r\nContent-Type: image/jpeg\r\nContent-Length: 99999999\r\n\r\n',
                    OK.replace(b'Content-Length:',b'Transfer-Encoding: chunked\r\nContent-Length:')):
            with self.assertRaises(c.CameraError):
                self.peer.streams=[raw]
                await c._Client(PROF).jpeg()

    async def test_chunked(self):
        self.peer.streams=[b'HTTP/1.1 200 OK\r\nContent-Type: image/jpeg\r\n'
                           b'Transfer-Encoding: chunked\r\n\r\n'+
                           ('%X\r\n'%len(JPG)).encode()+JPG+b'\r\n0\r\n\r\n']
        self.assertEqual(await c._Client(PROF).jpeg(),JPG)


class Preview(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.events=[]
        self.published=asyncio.Event()
        self.enterContext(patch.object(c,'_load',return_value=[PROF]))
        self.enterContext(patch.object(c.asyncio,'open_connection',
                                       side_effect=AssertionError('No real camera')))

    def emit(self,*args):
        self.events.append(args)
        self.published.set()

    async def test_cancel_clears_private_frame(self):
        with patch.object(c._Client,'jpeg',return_value=JPG),\
                patch.object(c._Decoder,'decode',return_value=bytes(c.SIZE)):
            task=asyncio.create_task(c.preview(0,self.root,self.emit))
            await asyncio.wait_for(self.published.wait(),2)
            frame=self.root/'frame'
            self.assertEqual(frame.stat().st_size,115200)
            self.assertEqual(frame.stat().st_mode&0o777,0o600)
            self.assertEqual(self.events[0][0],'live')
            self.assertLessEqual(len(self.events[0][2][0]),32)
            self.assertLessEqual(len(self.events[0][2][1]),14)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(list(self.root.iterdir()),[])

    async def test_drop_old_frame_after_error(self):
        with patch.object(c._Client,'jpeg',side_effect=[JPG,OSError('sensitive internal info')]),\
                patch.object(c._Decoder,'decode',return_value=bytes(c.SIZE)):
            await asyncio.wait_for(c.preview(0,self.root,self.emit),2)
        self.assertEqual([r[0] for r in self.events],['live','error'])
        self.assertNotIn('sensitive',str(self.events))
        self.assertFalse(list(self.root.iterdir()))

    async def test_no_camera_or_stale_index(self):
        with patch.object(c._Client,'jpeg') as get:
            with patch.object(c,'_load',return_value=[]):
                await c.preview(0,self.root,self.emit)
            await c.preview(1,self.root,self.emit)
            get.assert_not_called()
        self.assertEqual([r[0] for r in self.events],['warn','error'])

    async def test_non_jpeg_blocked_before_decode(self):
        with patch.object(c.asyncio,'create_subprocess_exec') as proc:
            with self.assertRaises(c.CameraError):
                await c._Decoder().decode(b'<html>')
            proc.assert_not_called()

    async def test_real_decoder(self):
        jpeg=await asyncio.to_thread(subprocess.check_output,[c.FFMPEG,'-hide_banner','-loglevel','error','-nostdin',
            '-f','lavfi','-i','color=red:s=1280x720','-c:v','mjpeg','-frames:v','1',
            '-threads','1','-f','mjpeg','pipe:1'])
        decoder=c._Decoder()
        try:
            pid=None
            for _ in range(5):
                frame=await decoder.decode(jpeg)
                if pid is None:
                    pid=decoder.proc.pid
                self.assertEqual(pid,decoder.proc.pid)
                self.assertEqual(len(frame),115200)
                self.assertGreaterEqual(int.from_bytes(frame[:2],'little')>>11,30)
                self.assertLess(int.from_bytes(frame[:2],'little')&31,3)
        finally:
            await decoder.close()
        self.assertIsNone(decoder.proc)


class Wire:
    def __init__(self,readback=b'eth0\0'):
        self.readback=readback
        self.attempts=[]
        self.closed=False
    def setsockopt(self,*args):
        self.attempts.append(args)
    def getsockopt(self,*args):
        return self.readback
    def setblocking(self,on):
        pass
    def getsockname(self):
        return '192.168.12.1',42000
    def close(self):
        self.closed=True


class Brands(unittest.IsolatedAsyncioTestCase):
    def test_presets(self):
        for i,(name,ip,path) in enumerate((
                ('Hikvision','192.168.1.64','/ISAPI/Streaming/channels/101/picture'),
                ('Dahua','192.168.1.108','/cgi-bin/snapshot.cgi?channel=1'),
                ('AXIS','192.168.0.90','/axis-cgi/jpg/image.cgi'))):
            key,status,lines=c.brand_description(i)
            self.assertEqual((key,status,lines[:2]),(i,'ok',[name,ip]))
            self.assertLessEqual(len(lines),6)
            self.assertLessEqual(max(map(len,lines)),38)
            cam=c._session(i,ip,'viewer','example')
            self.assertEqual((cam.target,cam.port,cam.auth),(path,80,'digest'))
            self.assertNotIn('example',repr(cam))
        self.assertIn('11.11',c.brand_description(2)[2][2])

    def test_no_user_supplied_url_or_credentials_fallback(self):
        for index,ip,user,pwd in ((-1,HOST,'u','p'),(3,HOST,'u','p'),(0,'127.0.0.1','u','p'),
                                  (0,HOST+':8080/path','u','p'),(0,HOST,'','p'),(1,HOST,'u',''),
                                  (0,HOST,'u'*33,'p'),(2,HOST,'u','p'*65),(2,HOST,'u','p\n')):
            with self.assertRaises(c.CameraError):
                c._session(index,ip,user,pwd)

    async def test_verified_link_no_fallback(self):
        client=c._Client(c._session(1,HOST,'u','p'),True)
        wire=Wire(b'wlan0\0')
        with patch.object(c.socket,'socket',return_value=wire), \
                patch.object(c.asyncio,'open_connection') as fallback:
            with self.assertRaises(c.CameraError):
                await client._connect()
            self.assertTrue(wire.closed)
            fallback.assert_not_called()
            self.assertEqual(wire.attempts,[(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,b'eth0\0')])

    async def test_eth0_selection_sends_one_camera_request_pair(self):
        peer=Peer()
        peer.streams=[DIGEST,OK]
        wire=Wire()
        with patch.object(c.socket,'socket',return_value=wire), \
                patch.object(c,'_direct',return_value=True) as direct, \
                patch.object(asyncio.get_running_loop(),'sock_connect') as connect, \
                patch.object(c.asyncio,'open_connection',return_value=(None,peer)) as attach:
            async def stream(sock,limit):
                self.assertIs(sock,wire)
                return await peer.connect(HOST,80)
            attach.side_effect=stream
            client=c._Client(c._session(1,HOST,'u','testpass'),True)
            self.assertEqual(await client.jpeg(),JPG)
            self.assertEqual(connect.call_count,2)
            connect.assert_called_with(wire,(HOST,80))
            direct.assert_called_with(HOST,True,'192.168.12.1')
            self.assertEqual(len(peer.sent),2)
            self.assertEqual(peer.closed,2)
            self.assertNotIn(b'testpass',b''.join(peer.sent))
            self.assertTrue(all(row.startswith(b'GET /cgi-bin/snapshot.cgi?channel=1 HTTP/1.1') for row in peer.sent))

    async def test_no_matching_link(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(c,'_direct',return_value=False), \
                patch.object(c._Client,'_connect') as connection:
            states=[]
            await c.preview_brand(1,HOST,'u','dontdisplay',Path(tmp),lambda *a:states.append(a))
            connection.assert_not_called()
            self.assertEqual(states[0][0],'error')
            self.assertIn('eth0',str(states))
            self.assertNotIn('dontdisplay',str(states))
            self.assertFalse(list(Path(tmp).iterdir()))

    async def test_brand_live_only_until_cancel(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(c._Client,'jpeg',return_value=JPG), \
                patch.object(c._Decoder,'decode',return_value=bytes(c.SIZE)), \
                patch.object(c,'_load') as profiles:
            states=[]
            task=asyncio.create_task(c.preview_brand(0,HOST,'viewer','dontdisplay',Path(tmp),
                                                      lambda *a:states.append(a)))
            await asyncio.sleep(.02)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(states[0][0],'live')
            self.assertNotIn('dontdisplay',str(states))
            self.assertNotIn('viewer',str(states))
            profiles.assert_not_called()
            self.assertFalse(list(Path(tmp).iterdir()))


if __name__=='__main__':
    unittest.main()
