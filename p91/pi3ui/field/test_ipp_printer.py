"""No live devices, network, DNS or printer jobs. IPP fixtures for the Pi."""
import asyncio
from pathlib import Path
import socket
import struct
import tempfile
import unittest
from unittest.mock import patch, AsyncMock, Mock
if __package__:
    from . import ipp_printer as p
else:
    import ipp_printer as p

HOST='192.168.20.3'
SRC='192.168.20.250'
ID=17


def item(tag,name,value):
    return bytes([tag])+p._part(name.encode())+p._part(value)


def reply(state=3, reasons=('none',), msg=b'', model=b'Canon LBP', accept=True, lang=False):
    raw=struct.pack('>HHIB',0x0101,0,ID,1)+item(0x47,'attributes-charset',b'utf-8')
    raw+=item(0x48,'attributes-natural-language',b'en')+b'\x04'
    raw+=item(0x23,'printer-state',struct.pack('>i',state))
    raw+=item(0x41,'printer-make-and-model',model)
    raw+=item(0x22,'printer-is-accepting-jobs',bytes([int(accept)]))
    for i,r in enumerate(reasons):
        raw+=item(0x44,'printer-state-reasons' if not i else '',r.encode())
    if lang:
        raw+=item(0x35,'printer-state-message',p._part(b'en')+p._part(msg))
    elif msg:
        raw+=item(0x41,'printer-state-message',msg)
    return raw+b'\x03'


def show(**kwargs):
    return p._render(p._parse(reply(**kwargs),ID))


def reader(data):
    r=asyncio.StreamReader(limit=8192)
    r.feed_data(data)
    r.feed_eof()
    return r


class IPP(unittest.TestCase):
    def test_ipp_operation_only(self):
        payload=p._request(HOST,'/ipp/print',ID)
        header,body=payload.split(b'\r\n\r\n')
        self.assertEqual(body[:9],struct.pack('>HHIB',0x0101,11,ID,1))
        self.assertIn(b'ipp://192.168.20.3:631/ipp/print',body)
        self.assertTrue(header.startswith(b'POST /ipp/print HTTP/1.1'))
        self.assertNotIn(b'Authorization',header)
        self.assertEqual(body[-1],3)
        for key in p._ATTRS:self.assertIn(key.encode(),body)

    def test_idle_processing_stopped(self):
        self.assertEqual(show()[:2],(0,'ok'))
        self.assertIn('Đang xử lý',show(state=4)[2][1])
        self.assertEqual(show(state=5)[1],'error')
        self.assertEqual(show(accept=False)[1],'warn')
        self.assertEqual(show(reasons=())[1],'warn')

    def test_reasons_and_vendor_support_code(self):
        _,s,rows=show(state=5,reasons=['cover-open-warning','media-jam-error'],
                      msg=b'Support Code: 1300',lang=True)
        self.assertEqual(s,'error')
        self.assertEqual(rows[:5],['LAN · Canon LBP','IPP · Đã dừng','Mã từ máy · 1300',
                                    'Kẹt giấy','Nắp đang mở'])
        self.assertNotIn('1300',str(show(model=b'Other',msg=b'Code: 1300')))
        self.assertNotIn('1300',str(show(msg=b'Queue 1300 files')))
        self.assertIn('E123-001',str(show(msg=b'E123-001')))
        self.assertIn('Kẹt giấy',str(show(msg=b'Paper Jam')))
        self.assertNotIn('private',str(show(msg=b'Unknown private job name')))

    def test_warning_and_report_suffix(self):
        for key,label in [('toner-low','Mực bột'),('marker-waste-full','Hộp mực thải'),
                          ('door-open','Cửa đang mở'),('paused','tạm dừng'),
                          ('media-empty','Khay hết giấy')]:
            s=show(reasons=[key+'-warning'])
            self.assertEqual(s[1],'warn')
            self.assertIn(label,str(s))
            self.assertEqual(show(reasons=[key+'-report'])[1],'ok')
            self.assertEqual(show(reasons=[key+'-error'])[1],'error')

    def test_frame_limits(self):
        result=show(model=b'Canon '+b'Z'*80, reasons=tuple(p._LABELS))
        self.assertEqual(len(result[2]),6)
        for line in result[2]:
            self.assertLessEqual(len(line),36)
            self.assertLessEqual(len(line.encode()),92)

    def test_denied_and_malformed(self):
        complete=reply()
        for raw in (complete[:-1],complete+b'\x03',complete[:7],reply(state=6),
                    complete[:8]+b'\x04'+complete[9:],reply(reasons=['one\ntwo']),
                    complete[:8]+b'\x01\x04\x03',bytes(65537)):
            with self.assertRaises(ValueError):p._parse(raw,ID)
        with self.assertRaises(ValueError):p._parse(complete,ID+1)
        with self.assertRaises(p._Issue):p._parse(struct.pack('>HHIB',257,0x0403,ID,3),ID)
        self.assertIsNone(p._parse(struct.pack('>HHIB',257,0x0406,ID,3),ID))

    def test_eth0_route(self):
        with tempfile.TemporaryDirectory() as tmp:
            local=Path(tmp)/'fib'
            routes=Path(tmp)/'route'
            local.write_text(SRC+'\n /32 host LOCAL\n169.254.21.9\n /32 host LOCAL\n')
            def table(nic):
                routes.write_text('header\n'+nic+' 0014A8C0 00000000 0001 0 0 4096 00FFFFFF\n'+
                                  nic+' 0000FEA9 00000000 0001 0 0 4096 0000FFFF\n')
            with patch.object(p.camera,'LOCAL',local),patch.object(p.camera,'ROUTES',routes):
                table('eth0')
                self.assertTrue(p._direct(HOST,SRC))
                self.assertFalse(p._direct(SRC,SRC))
                self.assertFalse(p._direct('192.168.20.255',SRC))
                self.assertTrue(p._direct('169.254.21.194','169.254.21.9'))
                self.assertFalse(p._direct('169.254.21.194',SRC))
                self.assertFalse(p._direct('169.254.169.254','169.254.21.9'))
                table('wlan0')
                self.assertFalse(p._direct(HOST,SRC))
                self.assertFalse(p._direct('169.254.21.194','169.254.21.9'))


class Transport(unittest.IsolatedAsyncioTestCase):
    async def test_real_message_mock_streams(self):
        data=reply()
        header=b'HTTP/1.1 200 OK\r\nContent-Type: application/ipp\r\n'
        for body in (b'Content-Length: %d\r\n\r\n'%len(data)+data,
                     b'Transfer-Encoding: chunked\r\n\r\n%x\r\n'%len(data)+data+b'\r\n0\r\n\r\n',
                     b'\r\n'+data):
            writer=Mock()
            writer.drain=AsyncMock()
            with patch.object(p,'_direct',return_value=True),patch.object(p.secrets,'randbelow',return_value=16), \
                    patch.object(p,'_open',return_value=(reader(header+body),writer)):
                result=await p.describe(HOST)
                self.assertEqual(result,show())
                writer.close.assert_called_once()

    async def test_no_redirect_auth_or_oversize(self):
        for answer in (b'302 Found\r\nLocation: http://elsewhere',b'401 Unauthorized',b'403 Forbidden'):
            with self.assertRaises(p._Issue):
                await p._response(reader(b'HTTP/1.1 '+answer+b'\r\n\r\n'))
        header=b'HTTP/1.1 200 OK\r\nContent-Type: application/ipp\r\n'
        for size in (b'Content-Length: 65537',b'Content-Length: 3\r\nContent-Length: 3',
                     b'Content-Length: 1\r\nTransfer-Encoding: chunked',
                     b'Transfer-Encoding: chunked\r\n\r\nffffffff\r\n'):
            with self.assertRaises(ValueError):
                await p._response(reader(header+size+b'\r\n\r\n'))

    async def test_same_host_fallback(self):
        with patch.object(p,'_direct',return_value=True), \
             patch.object(p,'_query',side_effect=[None,p._parse(reply(),ID)]) as q:
            self.assertEqual((await p.describe(HOST))[1],'ok')
            self.assertEqual([c.args[:2] for c in q.await_args_list],[(HOST,'/ipp/print'),(HOST,'/ipp')])

    async def test_device_binding_and_source_check(self):
        loop=asyncio.get_running_loop()
        wire=Mock()
        wire.getsockopt.return_value=b'eth0\0'
        wire.getsockname.return_value=(SRC,15999)
        with patch.object(p.socket,'socket',return_value=wire),patch.object(loop,'sock_connect') as connect, \
                patch.object(p,'_direct',side_effect=[True,False]) as check:
            with self.assertRaises(p._Issue):
                await p._open(HOST)
            wire.setsockopt.assert_called_once_with(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,b'eth0\0')
            connect.assert_awaited_once_with(wire,(HOST,631))
            check.assert_called_with(HOST,SRC)
            wire.close.assert_called_once()

    async def test_tls_uses_machine_trust_store(self):
        loop=asyncio.get_running_loop()
        wire=Mock()
        wire.getsockopt.return_value=b'eth0\0'
        wire.getsockname.return_value=(SRC,15000)
        with patch.object(p.socket,'socket',return_value=wire),patch.object(loop,'sock_connect'), \
                patch.object(p,'_direct',return_value=True),patch.object(asyncio,'open_connection') as op:
            await p._open(HOST,443,True)
            opts=op.await_args.kwargs
            self.assertEqual(opts['server_hostname'],HOST)
            self.assertTrue(opts['ssl'].check_hostname)
            self.assertEqual(opts['ssl'].verify_mode,p.ssl.CERT_REQUIRED)

    async def test_invalid_hosts_paths_ports(self):
        with patch.object(p,'_query') as q:
            for target in ('8.8.8.8','127.0.0.1','1.1.1.1','host','127.0.0.1:631','::1'):
                self.assertEqual((await p.describe(target))[1],'error')
            for bad in ((HOST,80,'ipp',False,False), (HOST,443,'ipp',False,False),
                        ('127.0.0.1',59999,'ipp',False,True),(HOST,60001,'ipp',False,True),
                        ('127.0.0.1',60000,'http://example',False,True),
                        ('127.0.0.1',60000,'/../jobs',False,True),
                        ('127.0.0.1',60000,'/ipp/print\r\n',False,True)):
                self.assertEqual((await p.describe_advertised(*bad))[1],'error')
            q.assert_not_called()

    async def test_advertised_usb_and_secure_lan(self):
        with patch.object(p,'_direct',return_value=True),patch.object(p,'_query',return_value=p._parse(reply(),ID)) as q:
            self.assertEqual((await p.describe_advertised('127.0.0.1',60000,'ipp/print',usb=True))[2][0],'USB · Canon LBP')
            q.assert_awaited_once_with('127.0.0.1','/ipp/print',60000,False,True)
            self.assertEqual((await p.describe_advertised(HOST,443,'/ipp/print',True))[2][1],'IPPS · Đang rảnh')

    async def test_timeout_and_cancellation(self):
        async def pending(*args):await asyncio.sleep(2)
        with patch.object(p,'_direct',return_value=True),patch.object(p,'_query',side_effect=pending), \
             patch.object(p,'_TIMEOUT',.01):
            self.assertEqual((await p.describe(HOST))[1],'error')
            job=asyncio.create_task(p.describe(HOST))
            await asyncio.sleep(0)
            job.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await job


if __name__=='__main__':
    unittest.main()
