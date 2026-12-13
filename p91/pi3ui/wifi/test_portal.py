"""In-memory only. Run python3 -B test_portal.py."""
import socket
import unittest
from unittest.mock import patch
from urllib.parse import urlencode
from portal import Portal


class Fake:
    def __init__(self,req):
        self.data=req
        self.answer=b""
        self.done=False
    def recv(self,n):
        chunk=self.data[:31]
        self.data=self.data[31:]
        return chunk
    def send(self,data):
        self.answer+=data[:151]
        return min(151,len(data))
    def setblocking(self,b):pass
    def close(self): self.done=True


class Tests(unittest.TestCase):
    def setUp(self):
        with patch('portal.socket.socket') as sock:
            self.portal=Portal(['Nhà A','a<&"','bad\x00','x'*33])
            self.server=sock.return_value
            self.server.bind.assert_called_once_with(('192.168.4.1',80))
            self.server.setsockopt.assert_any_call(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,b'wlan0\0')
        self.addCleanup(self.portal.close)
    def request(self,req,peer='192.168.4.2'):
        fake=Fake(req)
        self.server.accept.return_value=(fake,(peer,42000))
        for _ in range(500):
            result=self.portal.poll()
            if fake.done:
                return result,fake.answer
            self.assertIsNone(result)
        self.fail('request did not finish')
    def post(self,fields=None,host='192.168.4.1',origin='http://192.168.4.1',extra='',tail=''):
        form={'net':'0','manual':'','password':'testing not secret','token':self.portal.token}
        form.update(fields or {})
        body=urlencode(form)+tail
        req=(f'POST /join HTTP/1.1\r\nHost: {host}\r\nOrigin: {origin}\r\nContent-Type: application/x-www-form-urlencoded\r\n'
             f'{extra}Content-Length: {len(body)}\r\n\r\n{body}')
        result,out=self.request(req.encode())
        self.assertIn(b'200 OK' if result else b'400 Bad Request',out)
        self.assertNotIn(b'testing not secret',out)
        return result
    def test_escape(self):
        result,page=self.request(b'GET / HTTP/1.1\r\nHost: 192.168.4.1\r\n\r\n')
        self.assertIsNone(result)
        self.assertIn(b'a&lt;&amp;&quot;',page)
        self.assertNotIn(b'bad\x00',page)
        self.assertIn(self.portal.token.encode(),page)
    def test_bound(self):
        self.assertEqual(self.request(b'GET / HTTP/1.1\r\nHost: 192.168.4.1\r\n\r\n','192.168.1.5'),(None,b''))
    def test_ok(self):
        token=self.portal.token
        self.assertEqual(self.post(),('Nhà A','testing not secret'))
        self.assertIsNone(self.post({'token':token}))
        self.assertEqual(self.post({'manual':'Ẩn','net':'','open':'1','password':''}),('Ẩn',''))
        self.assertEqual(self.post({'password':'a'*64}),('Nhà A','a'*64))
    def test_forgeries(self):
        self.assertIsNone(self.post({'token':'x'}))
        self.assertIsNone(self.post(origin=''))
        self.assertIsNone(self.post(origin='https://outside.invalid'))
        self.assertIsNone(self.post(host='outside.invalid'))
        self.assertIsNone(self.post(extra='Host: 192.168.4.1\r\n'))
        self.assertIsNone(self.post(extra='Transfer-Encoding: chunked\r\n'))
        self.assertIsNone(self.post(tail='&net=0'))
        self.assertIsNone(self.post(tail='%ZZ'))
    def test_reject(self):
        for patch_fields in ({'password':''},{'password':'a'*7},{'password':'p'*64},{'password':'a'*65},
                             {'net':'4'},{'net':''},{'net':'','manual':'ơ'*17},{'open':'1'},
                             {'password':'bad\nvalue'},{'manual':'two'},{'unknown':'x'}):
            self.assertIsNone(self.post(patch_fields))


if __name__=='__main__':
    unittest.main()
