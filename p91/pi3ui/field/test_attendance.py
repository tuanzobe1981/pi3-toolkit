import unittest
from unittest.mock import patch,Mock,AsyncMock
import attendance as t
import network_check as n
import asyncio


class Session(unittest.IsolatedAsyncioTestCase):
    host='192.168.12.9'
    def setUp(self):
        self.x=n.Info('eth0',link='up',addr='192.168.12.5',prefix=24)
        self.emit=Mock()
    async def test_limits(self):
        with patch.object(n,'sample') as sample:
            for h,p in [('127.0.0.1',1),('192.168.1.1',69000),('1.1.1.1',80)]:
                await t.check(h,p,False,self.emit)
                self.assertEqual(self.emit.call_args.args[0],'error')
            sample.assert_not_called()
    async def test_cable(self):
        with patch.object(n,'sample',return_value=n.Info('eth0',link='down')),patch.object(t,'echo') as e:
            await t.check(self.host,0,False,self.emit)
            e.assert_not_called()
            self.assertIn('liên kết LAN',str(self.emit.call_args))
    async def test_ping(self):
        with patch.object(n,'command',return_value='time=1.1 ms\ntime=3.1 ms') as cmd:
            ok,row=await t.echo(self.host)
            self.assertTrue(ok)
            self.assertIn('2,1 ms',row)
            self.assertIn('eth0',cmd.call_args.args)
    async def test_no_port(self):
        with patch.object(n,'bound') as b:
            ok,row=await t.connection(self.x,self.host,0)
            self.assertIsNone(ok)
            b.assert_not_called()
    async def test_one_port(self):
        with patch.object(n,'bound') as b,patch.object(asyncio.get_running_loop(),'sock_connect',new=AsyncMock()) as conn:
            sock=b.return_value.__enter__.return_value
            sock.getsockname.return_value=(self.x.addr,33412)
            self.assertTrue((await t.connection(self.x,self.host,99))[0])
            conn.assert_awaited_once_with(sock,(self.host,99))
            conn.side_effect=ConnectionRefusedError()
            self.assertFalse((await t.connection(self.x,self.host,99))[0])
    async def test_refresh(self):
        for changed in (False,True):
            with patch.object(n,'sample',side_effect=[self.x,n.Info('eth0') if changed else self.x]), \
                 patch.object(t.camera,'_direct',return_value=True),patch.object(t,'echo',return_value=(False,'Ping')), \
                 patch.object(t,'connection',return_value=(True,'TCP')):
                await t.check(self.host,99,False,self.emit)
                self.assertEqual(self.emit.call_args.args[0],'error' if changed else 'ok')
    async def test_wrong_subnet(self):
        with patch.object(n,'sample',return_value=self.x),patch.object(t.camera,'_direct',return_value=False), \
             patch.object(t,'echo') as e,patch.object(t,'connection') as conn:
            await t.check(self.host,99,False,self.emit)
            e.assert_not_called()
            conn.assert_not_called()
