"""Pi 3B+ 09.0 regression. All clients connect to an ephemeral loopback TLS listener."""
import contextlib
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE),str(BASE/'tests')]
import test_transport as transport
import test_paper as paper_test
from connect import api,files,paper
from connect.state import Error

MIB=1024**2
SIZE=MIB+83
RESERVE=2*1024**3
def fsinfo(amount):
    return SimpleNamespace(f_frsize=1,f_bavail=amount)
def free(amount):
    return patch.object(os,'fstatvfs',return_value=fsinfo(amount))

class Limits(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dest=Path(temp.name)
        fs=patch.object(files,'roots',return_value={'pi':(str(self.dest),None),'usb9':(str(self.dest),None)})
        fs.start();self.addCleanup(fs.stop)
        self.disk=files.Disk()
        self.assertEqual(self.disk.RESERVE,RESERVE)

    def tearDown(self):
        self.assertFalse(files._reserved)

    def test_boundary(self):
        with free(RESERVE+SIZE-1):
            with self.assertRaises(files.CapacityError):
                with files.atomic(self.disk,'pi',('small',),SIZE):self.fail('granted too early')
        with free(RESERVE+SIZE):
            with files.atomic(self.disk,'pi',('fit',),SIZE) as f:f.write(b'ok')
        self.assertEqual((self.dest/'fit').read_bytes(),b'ok')

    def test_occupancy_race(self):
        with free(RESERVE+SIZE+512):
            with files.atomic(self.disk,'pi',('first',),SIZE) as out:
                with self.assertRaises(files.CapacityError):
                    with files.atomic(self.disk,'pi',('second',),513):self.fail('double booking')
                out.write(b'first')
            with files.atomic(self.disk,'pi',('second',),SIZE) as out:out.write(b'second')
        self.assertEqual({p.name for p in self.dest.iterdir()},{'first','second'})

    def test_external_writer_before_publish(self):
        with patch.object(os,'fstatvfs',side_effect=[fsinfo(RESERVE+SIZE),fsinfo(RESERVE-1)]):
            with self.assertRaises(files.CapacityError):
                with files.atomic(self.disk,'pi',('partial',),SIZE) as out:out.write(b'abc')
        self.assertFalse(list(self.dest.iterdir()))

    def test_usb_not_subject_to_pi_floor(self):
        with free(460*MIB):
            with files.atomic(self.disk,'usb9',('data',),SIZE) as out:out.write(b'abc')
        self.assertEqual((self.dest/'data').read_bytes(),b'abc')

    def test_fresh_client_after_staging(self):
        name=self.dest/'rclone-fixture'
        with patch.object(files,'PRIVATE_RCLONE',str(name)),patch.object(files.s.Store,'RCLONE','/usr/bin/rclone'):
            self.assertEqual(files.Disk().RCLONE,'/usr/bin/rclone')
            name.touch(mode=0o600)
            self.assertEqual(files.Disk().RCLONE,'/usr/bin/rclone')
            name.chmod(0o700)
            self.assertEqual(files.Disk().RCLONE,str(name))

    def scanner(self):
        t=paper_test.TestPaper('test_scan')
        self.addCleanup(t.doCleanups);t.setUp()
        t.files.scratch=self.dest
        return t

    def test_scan_460_mib_no_device_action(self):
        t=self.scanner()
        with free(460*MIB),self.assertRaises(Error) as ctx:
            t.invoke('scan',format='pdf')
        self.assertEqual(ctx.exception.status,507)
        self.assertIn('2 GiB',str(ctx.exception));paper._read_scan.assert_not_called()
        self.assertFalse(list(t.root.iterdir()))

    def test_scan_reserves_both_files(self):
        t=self.scanner()
        with free(RESERVE+2*paper.SCAN_LIMIT-1),self.assertRaises(Error) as ctx:
            t.invoke('scan',format='png')
        self.assertEqual(ctx.exception.status,507)
        paper._read_scan.assert_not_called()
        self.assertFalse(list(t.root.iterdir()) or list(self.dest.iterdir()))

    def test_scan_private_scratch(self):
        t=self.scanner()
        with free(RESERVE+2*paper.SCAN_LIMIT),patch.object(tempfile,'TemporaryFile',wraps=tempfile.TemporaryFile) as tmp:
            t.invoke('scan',format='png')
        self.assertEqual(tmp.call_args_list[0].kwargs['dir'],self.dest)
        self.assertFalse(list(self.dest.iterdir()))
        self.assertEqual(len(list(t.root.iterdir())),1)

    def test_scan_full_midway(self):
        t=self.scanner()
        paper._read_scan.side_effect=OSError(errno.ENOSPC,'fixture')
        with self.assertRaises(Error) as ctx:t.invoke('scan',format='jpeg')
        self.assertEqual(ctx.exception.status,507)
        self.assertFalse(list(t.root.iterdir()) or list(self.dest.iterdir()))

class UploadTLS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        transport.Https.setUpClass()
        cls.addClassCleanup(transport.Https.doClassCleanups)

    def setUp(self):
        t=self.t=transport.Https('test_streaming_roundtrip')
        self.addCleanup(t.doCleanups);t.setUp()
        self.uid,self.key=t.grant()
        self.testname='private-fixture.bin'
        self.rid=secrets.token_hex(10)
        self.route='upload?root=pi&name='+self.testname+'&rid='+self.rid

    @contextlib.contextmanager
    def session(self,length=SIZE,token=None,extra=(),expect='100-continue'):
        with contextlib.closing(self.t.conn()) as c:
            c.connect()
            c.sock.settimeout(4)
            h=['PUT /v1/'+self.route+' HTTP/1.1','Host: localhost','Connection: close',
               'Authorization: Bearer '+(self.key if token is None else token)]
            if length is not None:h+=['Content-Length: '+str(length)]
            if expect:h+=['Expect: '+expect]
            c.sock.sendall(('\r\n'.join([*h,*extra,'',''])).encode('ascii'))
            with c.sock.makefile('rb') as file:
                yield c.sock,file

    def response(self,r,code):
        line=r.readline(512)
        self.assertTrue(line.startswith(('HTTP/1.1 %d '%code).encode()),line[:60])
        if code==100:
            self.assertEqual(r.readline(100),b'\r\n')
            return
        headers={}
        for _ in range(30):
            line=r.readline(512)
            if line==b'\r\n':break
            self.assertIn(b':',line)
            k,v=line.split(b':',1);headers[k.lower()]=v.strip()
        self.assertEqual(headers[b'connection'],b'close')
        return json.loads(r.read(int(headers[b'content-length'])))

    def test_460_mib_no_body_507(self):
        with free(460*MIB),self.assertLogs('pi-connect.upload') as capture:
            with self.session() as (_,r):
                self.assertIn('2 GiB',self.response(r,507)['error'])
        msg=''.join(capture.output)
        for s in ['stage=prepare','error=CapacityError','http=507','expected=1048659','received=0','discarded=0','expect=1']:self.assertIn(s,msg)
        for secret in (self.key,self.testname,self.rid):self.assertNotIn(secret,msg)
        self.assertFalse(list(self.t.disk.iterdir()))
        with self.session() as (_,r):self.response(r,409)

    def test_reject_8_gib_preflight_no_body(self):
        with free(460*MIB),self.assertLogs('pi-connect.upload'),self.session(length=8*1024**3) as (_,r):
            self.response(r,507)
        self.assertFalse(list(self.t.disk.iterdir()))

    def test_legacy_1048659_reject_cleanly(self):
        body=b'L'*SIZE
        with free(460*MIB),self.assertLogs('pi-connect.upload') as capture:
            for _ in range(3):
                msg=self.t.req('PUT',self.route+secrets.token_hex(4),self.key,body,507)
                self.assertIn('2 GiB',msg['error'])
        self.assertEqual(len(capture.output),3)
        for row in capture.output:self.assertIn('received=0 discarded=1048659 expect=0',row)
        self.assertFalse(list(self.t.disk.iterdir()))

    def test_accepted_file_continue_and_checksum(self):
        data=os.urandom(SIZE)
        with self.session() as (sock,r):
            self.response(r,100)
            self.assertFalse((self.t.disk/self.testname).exists())
            sock.sendall(data)
            answer=self.response(r,200)
        self.assertEqual(answer,dict(bytes=SIZE,sha256=hashlib.sha256(data).hexdigest()))
        self.assertEqual((self.t.disk/self.testname).read_bytes(),data)

    def test_preconditions_no_continue(self):
        for options,status in [
            (dict(token='bad'),401),(dict(length=None),411),(dict(length=-1),400),
            (dict(length=0),417),(dict(length=8*1024**3+1),413),
            (dict(expect='unknown'),417),(dict(extra=['Expect: 100-continue']),417),
            (dict(extra=['Content-Length: 1']),400),(dict(extra=['Transfer-Encoding: chunked']),400)]:
            with self.subTest(status=status),self.session(**options) as (_,r):self.response(r,status)
        self.assertFalse(list(self.t.disk.iterdir()))

    def test_no_continue_without_control(self):
        _,t=self.t.grant(control=False)
        with self.session(token=t) as (_,r):self.response(r,403)
        self.assertFalse(list(self.t.disk.iterdir()))

    def test_no_continue_duplicate_name(self):
        dest=self.t.disk/self.testname
        dest.write_bytes(b'old')
        with self.session() as (_,r):self.response(r,409)
        self.assertEqual(dest.read_bytes(),b'old')

    def test_empty_file_no_expect(self):
        reply=self.t.req('PUT',self.route,self.key,b'',200)
        self.assertEqual(reply['bytes'],0)
        self.assertEqual((self.t.disk/self.testname).stat().st_size,0)

    def test_full_after_continue(self):
        with patch.object(os,'fstatvfs',side_effect=(fsinfo(RESERVE+SIZE),fsinfo(RESERVE-1))),self.assertLogs('pi-connect.upload') as capture:
            with self.session() as (sock,r):
                self.response(r,100)
                sock.sendall(b'a'*SIZE)
                self.response(r,507)
        self.assertIn('received=1048659',capture.output[0])
        self.assertFalse(list(self.t.disk.iterdir()))

    def test_exhausted_quota(self):
        with patch.object(files.Disk,'_space',side_effect=OSError(errno.EDQUOT,'local secret')),self.assertLogs('pi-connect.upload') as capture:
            with self.session() as (_,r):
                self.assertNotIn('local secret',self.response(r,507)['error'])
        self.assertNotIn('local secret',capture.output[0])
        self.assertFalse(list(self.t.disk.iterdir()))

    def test_verify_local_unpaired(self):
        import verify_local
        result=verify_local.verify(self.t.tls/'server.crt',self.t.port)
        self.assertEqual(result['unpaired_http'],401)
        self.assertTrue(result['certificate_match'])
        self.assertEqual(result['status'],'PASS')

    def test_legacy_bound(self):
        class Fake:
            def __init__(self):
                self.rfile=io.BytesIO(b'z'*10)
                self.connection=None
        raw=Fake()
        api.UploadBody(raw,2*MIB+1,False).discard()
        self.assertEqual(raw.rfile.tell(),0)
        api.UploadBody(raw,1,True).discard()
        self.assertEqual(raw.rfile.tell(),0)

if __name__=='__main__':unittest.main()
