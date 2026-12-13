"""Loopback-only HTTPS on an ephemeral port. Temporary files and synthetic device fixtures."""
import concurrent.futures
import contextlib
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import quote

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
from server import tls_context
from connect import api,aoa,files
from connect.state import Error

def inventory():
    return dict(usb=[dict(label='USB demo',kind='storage',status='ready',app='files',serial='LOCALONLY')],
                network=[dict(role='builtin_lan',ifname='port5',link=True,default=False,
                              selected=False,ipv4=['192.168.91.20/24'])],
                internet='offline',conflicts=['192.168.91.0/24'],route='',system={'ram_available_mib':555})

class Camera:
    def __init__(self):
        self.closed=[]
    def jpeg(self,uid):return b'\xff\xd8opaque\xff\xd9'
    def profiles(self,uid):return [{'id':2}]
    def close(self,uid):self.closed.append(uid)

class FrameTest(unittest.TestCase):
    def test_parser(self):
        rows=[(1,101,b''),(2,101,b'msg'),(1,102,b''),(2,102,bytes(range(256))*32),
              (2,101,b'\0\1\2'),(3,101,b''),(3,102,b'')]
        data=b''.join(struct.pack('>BIH',op,k,len(b))+b for op,k,b in rows)
        for chunk in [1,5,7,63,512,8192,16384]:
            p=aoa.Frames()
            self.assertEqual([r for i in range(0,len(data),chunk) for r in p.feed(data[i:i+chunk])],rows)
            self.assertFalse(p.buf)

    def test_corrupt(self):
        for args in ((0,101,0),(1,0,0),(1,101,4),(2,103,0),(2,104,8193),(3,102,1),(255,101,0)):
            with self.assertRaises(Error):
                list(aoa.Frames().feed(aoa.HEADER.pack(*args)))

    def test_partial(self):
        f=aoa.Frames()
        self.assertEqual(list(f.feed(aoa.HEADER.pack(2,101,4)+b'ab')),[])
        self.assertEqual(list(f.feed(b'cd')),[(2,101,b'abcd')])

    def test_accessory_identity(self):
        class Fixture:
            idVendor=0x04e8
            idProduct=7
            calls=[]
            def get_active_configuration(self):
                return [type('Interface',(),dict(bInterfaceClass=6,bInterfaceSubClass=1))()]
            def ctrl_transfer(self,request,cmd,unused,index,arg=None,timeout=0):
                self.calls.append((request,cmd,index,arg))
                if cmd==51:return b'\x02\0'
                return len(arg) if arg is not None else 0
        accessory=Fixture()
        self.assertTrue(aoa.android(accessory))
        aoa.switch(accessory)
        self.assertEqual([v[1] for v in accessory.calls],[51]+[52]*6+[53])
        self.assertEqual(accessory.calls[1][3],b'Quoc Tuan\0')
        self.assertEqual(accessory.calls[2][3],b'Pi Connect\0')
        self.assertEqual(accessory.calls[4][3],b'1\0')
        accessory.idVendor=100
        self.assertFalse(aoa.android(accessory))

class Https(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tlsdir=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tlsdir.cleanup)
        cls.tls=Path(cls.tlsdir.name)
        subprocess.run(['openssl','req','-x509','-newkey','ec','-pkeyopt','ec_paramgen_curve:prime256v1',
                        '-nodes','-days','1','-subj','/CN=localhost','-addext','subjectAltName=IP:127.0.0.1',
                        '-keyout',str(cls.tls/'server.key'),'-out',str(cls.tls/'server.crt')],
                       check=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        cls.context,cls.tag=tls_context(cls.tls)
        cls.trust=ssl.create_default_context(cafile=str(cls.tls/'server.crt'))
        cls.fingerprint=hashlib.sha256(ssl.PEM_cert_to_DER_cert((cls.tls/'server.crt').read_text())).hexdigest().upper()

    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.disk=self.home/'shared';self.disk.mkdir()
        self.usb=self.home/'usb';self.usb.mkdir()
        mounts=patch.object(files,'roots',return_value={'pi':(str(self.disk),None),'usb1':(str(self.usb),None)})
        mounts.start();self.addCleanup(mounts.stop)
        self.video=Camera();self.rpc_calls=[];self.touches=[]
        self.start()
        self.addCleanup(self.stop)

    def rpc(self,which,data=None):
        self.rpc_calls.append(which)
        if which=='health':return {'ap':False,'camera':{'status':'hint','ip':'192.168.91.33'}}
        if which=='network':return {'test':True}
        raise AssertionError(which)

    def start(self):
        self.app=api.Core(self.home,self.tag,self.rpc,hw=inventory,video=self.video)
        self.app.tft.call=self.screen
        self.s=api.Server(('127.0.0.1',0),self.app,self.context)
        self.port=self.s.server_port
        self.thread=threading.Thread(target=lambda:self.s.serve_forever(.02),daemon=True)
        self.thread.start()

    def stop(self):
        self.s.shutdown();self.thread.join(2);self.s.server_close();self.app.db.close()

    def screen(self,*args):
        self.touches.append(args)
        return b'\x89PNGmock' if args[0]=='FRAME' else {'ok':True}

    def conn(self):
        return http.client.HTTPSConnection('127.0.0.1',self.port,context=self.trust,timeout=4)

    def req(self,verb,resource,token=None,body=None,expected=200,headers=None):
        data=body if isinstance(body,bytes) else b'' if body is None else json.dumps(body).encode()
        fields={'Connection':'close','Content-Type':'application/octet-stream' if verb=='PUT' else 'application/json'}
        if token:fields['Authorization']='Bearer '+token
        if headers:fields.update(headers)
        with contextlib.closing(self.conn()) as conn:
            conn.request(verb,'/v1/'+resource,body=data,headers=fields)
            reply=conn.getresponse()
            if expected is not None:self.assertEqual(reply.status,expected,(verb,resource,reply.status))
            payload=reply.read()
            self.assertEqual(reply.getheader('Connection'),'close')
            self.assertEqual(int(reply.getheader('Content-Length')),len(payload))
            self.assertEqual(reply.getheader('Cache-Control'),'no-store')
            if expected is None:return reply.status
            return json.loads(payload) if reply.getheader('Content-Type').startswith('application/json') else payload

    def start_pair(self):
        self.app.tft.receive(b'ARM')
        result=self.req('POST','pair/start',body={'name':'Sample', 'method':'WIFI'})
        self.assertEqual(self.tag,self.fingerprint[:16])
        self.assertEqual(result['tag'],self.tag)
        self.assertNotIn('code',result)
        display=self.app.tft.panel()[1].decode().split('\t')
        self.assertEqual(display[1],result['id'])
        self.assertRegex(display[5],r'^\d{8}$')
        return dict(id=display[1],code=display[5])

    def grant(self,control=True,save=True,reconnect=True):
        challenge=self.start_pair()
        self.app.tft.receive(('ACCEPT\t%s\t%d\t%d\t%d'%(challenge['id'],save,reconnect,control)).encode())
        r=self.req('POST','pair/finish',body=challenge)
        self.assertEqual(bool(r['remember']),save and reconnect)
        self.assertEqual(bool(r['control']),control)
        self.assertRegex(r['token'],r'^[a-zA-Z0-9_-]{32,100}$')
        return challenge['id'],r['token']

    def test_unauthenticated(self):
        for path in ('state','frame','files','download','camera/frame','tasks','network'):
            self.req('GET',path,expected=401)
        self.req('POST','screen',body={'op':'light','on':False},expected=401)
        self.req('GET','state','unknown',expected=401)
        self.req('POST','pair/start',body={'name':'Sample'},expected=403)
        self.assertFalse(self.touches or self.rpc_calls)

    def test_deny(self):
        challenge=self.start_pair()
        self.req('POST','pair/finish',body=challenge,expected=409)
        self.app.tft.receive(('DENY\t'+challenge['id']).encode())
        self.req('POST','pair/finish',body=challenge,expected=403)
        self.assertFalse(self.app.pair.list())

    def test_pair_deadline(self):
        challenge=self.start_pair()
        self.app.pair.approve(challenge['id'],1,1,1)
        self.app.pair.until=time.monotonic()-1
        self.req('POST','pair/finish',body=challenge,expected=403)

    def test_invalid_confirmations(self):
        challenge=self.start_pair()
        self.app.pair.approve(challenge['id'],1,1,1)
        for k in range(4):
            self.req('POST','pair/finish',body={**challenge,'code':'not-a-code'},expected=403)
        self.req('POST','pair/finish',body=challenge,expected=403)
        self.assertIsNone(self.app.pair.pending)

    def test_roles(self):
        viewer,t=self.grant(False)
        info=self.req('GET','state',t)
        self.assertFalse(info['control'])
        self.assertNotIn('ipv4',info['network'][0]);self.assertNotIn('serial',info['usb'][0])
        self.assertNotIn('ip',info['camera'])
        for path in ('files','frame','camera/frame','download?root=pi&path=x','paper','network'):
            self.req('GET',path,t,expected=403)
        self.req('PUT','upload?root=pi&name=x&rid=long_id_here',t,b'a',403)
        self.req('POST','screen',t,{'rid':'long_id_here','op':'light','on':True},403)
        self.assertFalse(self.touches)

    def test_saved_reconnection(self):
        uid,keep=self.grant()
        _,temporary=self.grant(save=False)
        _,one=self.grant(reconnect=False)
        self.req('GET','state',keep);self.req('GET','state',temporary);self.req('GET','state',one)
        self.assertNotIn(keep,repr(self.app.pair.list()))
        self.stop();self.start()
        self.assertTrue(self.req('GET','state',keep)['control'])
        self.req('GET','state',temporary,expected=401);self.req('GET','state',one,expected=401)
        self.assertEqual(len(self.app.pair.list()),1)
        self.assertEqual(self.app.pair.list()[0]['id'],uid)

    def test_revoke(self):
        uid,token=self.grant()
        _,second=self.grant()
        self.req('GET','state',token)
        self.app.tft.receive(('REVOKE\t'+uid).encode())
        self.req('GET','state',token,expected=401)
        self.req('GET','state',second)
        self.assertIn(uid,self.video.closed)

    def test_temporary_expiry(self):
        uid,token=self.grant(save=False)
        self.app.pair.seen[uid]-=91
        self.req('GET','state',token,expected=401)

    def test_idempotency(self):
        _,t=self.grant()
        d={'rid':secrets.token_hex(12),'op':'tap','x':55,'y':290}
        self.req('GET','frame',t);self.touches.clear()
        with concurrent.futures.ThreadPoolExecutor(2) as workers:
            results=list(workers.map(lambda _:self.req('POST','screen',t,d,None),range(2)))
        self.assertEqual(sorted(results),[200,409]);self.assertEqual(self.touches,[('TAP',55,290)])
        self.req('POST','screen',t,dict(d,x=480,rid=secrets.token_hex(12)),400)
        self.req('POST','screen',t,dict(d,rid='short'),400)
        self.stop();self.start()
        self.req('POST','screen',t,d,409)
        self.assertEqual(len(self.touches),1)

    def test_paired_screen_handoff(self):
        _,a=self.grant()
        _,b=self.grant()
        def click(which,status):
            self.req('POST','screen',which,dict(rid=secrets.token_hex(10),op='tap',x=98,y=12),status)
        click(a,409);self.req('GET','frame',a);click(b,409)
        self.req('GET','frame',a);click(a,200);click(a,409)
        self.req('GET','frame',a);self.app.last_frame=(self.app.last_frame[0],time.monotonic()-9)
        click(a,409)
        self.req('GET','frame',a);self.req('GET','frame',b);click(a,409)
        self.req('GET','frame',b)
        self.req('POST','screen',b,dict(rid=secrets.token_hex(10),op='text',text='example.org'))
        click(b,409)
        self.assertEqual(self.touches.count(('TAP',98,12)),1)

    def test_routes(self):
        _,token=self.grant()
        self.assertEqual(self.req('GET','frame',token),b'\x89PNGmock')
        self.assertTrue(self.req('GET','camera/frame',token).startswith(b'\xff\xd8'))
        self.assertEqual(self.req('GET','camera/profiles',token),[{'id':2}])
        self.assertEqual(self.req('GET','network',token),{'test':True})
        self.assertEqual(self.req('GET','tasks',token),[])
        self.req('GET','missing',token,expected=404)
        self.req('GET','state',token,expected=400,headers={'Origin':'https://example.invalid'})
        r=self.req('POST','ai',token,{'text':'Kiểm tra camera LAN','online':False,'rid':secrets.token_hex(10)})
        self.assertEqual((r['source'],r['target']),('Pi','camera'))
        self.assertNotIn('ai',self.rpc_calls)

    def test_boundaries(self):
        _,token=self.grant()
        for method,path,n in (('PUT','upload',8*1024**3+1),('POST','ai',3600001),('POST','screen',24577)):
            self.req(method,path,token,b'',413,headers={'Content-Length':str(n)})
        self.req('PUT','upload',token,b'',400,headers={'Transfer-Encoding':'chunked'})
        self.req('GET','files?root=pi&root=pi',token,expected=400)
        self.assertFalse(list(self.disk.iterdir()))

    def test_streaming_roundtrip(self):
        _,token=self.grant()
        name='Ảnh kỹ thuật.bin';raw=os.urandom(1024*1024+83)
        target='upload?root=pi&name='+quote(name)+'&rid='+secrets.token_hex(10)
        result=self.req('PUT',target,token,raw)
        self.assertEqual(result['sha256'],hashlib.sha256(raw).hexdigest())
        self.assertEqual(self.req('GET','download?root=pi&path='+quote(name),token),raw)
        self.assertEqual(self.req('GET','files?root=pi',token)['files'][0]['size'],len(raw))
        self.req('PUT',target,token,b'x',409)
        self.req('PUT',target+'new',token,b'x',409)
        self.assertEqual((self.disk/name).read_bytes(),raw)

    def test_open_when_interrupted(self):
        _,token=self.grant()
        target='upload?root=pi&name=partial&rid='+secrets.token_hex(10)
        entered=threading.Event()
        finished=threading.Event()
        original=api.UploadBody.ready
        def ready(body):
            original(body)
            entered.set()
        def rejected(body,code,reason):
            finished.set()
        with patch.object(api.UploadBody,'ready',ready),patch.object(api.UploadBody,'report',rejected):
            with contextlib.closing(self.conn()) as c:
                c.request('PUT','/v1/'+target,body=b'fraction',headers={
                    'Authorization':'Bearer '+token,'Content-Length':'262144'})
                self.assertTrue(entered.wait(4),'No destination was opened')
            self.assertTrue(finished.wait(4),'Upload cleanup did not finish')
        self.assertFalse(list(self.disk.iterdir()))

    def test_local_addresses(self):
        for ip in ['10.0.1.1','172.16.0.2','192.168.1.2','127.0.0.1','169.254.1.2']:self.assertTrue(api.local(ip))
        for ip in ['172.32.0.1','0.0.0.0','::1','192.0.2.1','203.0.113.1','example.invalid']:self.assertFalse(api.local(ip))

if __name__=='__main__':unittest.main()
