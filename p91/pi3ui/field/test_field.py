"""Headless tests for diagnostics. No root, HTTP, interface writes or real GPIO."""
import asyncio, unittest, time, socket, json, tempfile, struct
from unittest.mock import patch, Mock, AsyncMock
from pathlib import Path
import cable, service, backlight, network_check as net, jack


def aux(uid=0,delay=0):
    stamp=divmod(time.time_ns()-delay,10**9)
    return [(socket.SOL_SOCKET,socket.SCM_CREDENTIALS,service.UCRED.pack(22,uid,1)),
            (socket.SOL_SOCKET,service.NS_NEW,service.NS.pack(*stamp))]


class Unit(unittest.TestCase):
    def test_messages(self):
        for src,flag in ((aux(1000),0),(aux(delay=4*10**9),0),(aux(),socket.MSG_TRUNC),([],0)):
            self.assertIsNone(backlight.checked(b'0',src,flag))
            self.assertFalse(service.trusted(src,flag))
        self.assertTrue(service.trusted(aux(),0))
        self.assertIs(backlight.checked(b'0',aux(),0),False)
        self.assertIs(backlight.checked(b'1',aux(),0),True)
        self.assertIsNone(backlight.checked(b'on',aux(),0))
    def test_cable(self):
        for bad in ['::1','127.0.0.1','169.254.1.2','192.168.0.255','8.8.8.8','10.0.0.0']:
            with self.assertRaises(ValueError):cable.candidate(bad)
        self.assertEqual(cable.candidate('192.168.1.64'),'192.168.1.250/24')
        self.assertEqual(cable.candidate('192.168.1.250'),'192.168.1.249/24')
        self.assertIn('18',cable.command('add','10.0.0.250/24'))
    def test_hold(self):
        with patch.object(cable,'CARRIER') as c,patch.object(cable,'ip',return_value='[]') as ip, \
             patch.object(cable,'addresses',side_effect=[[],[('192.168.1.250',cable.LABEL)]]), \
             patch.object(cable.select,'select',side_effect=[([],[],[]),([0],[],[])]):
            c.read_text.return_value='1'
            cable.hold('192.168.1.64')
            self.assertEqual([x.args[2] for x in ip.call_args_list if x.args[1]=='addr'],['add','del'])
    def test_protect_dhcp(self):
        with patch.object(cable,'CARRIER') as c,patch.object(cable,'ip') as ip, \
             patch.object(cable,'addresses',return_value=[('192.168.1.12','eth0')]):
            c.read_text.return_value='1'
            cable.hold('192.168.1.64')
            ip.assert_not_called()
    def test_details(self):
        data=json.dumps([{'ifname':'wlan0','addr_info':[{'family':'inet','local':'10.10.10.13','prefixlen':24}]}])
        routes=json.dumps([{'dev':d,'dst':'default','gateway':a} for d,a in
                           [('eth0','10.0.0.1'),('wlan0','10.10.10.1')]])
        x=net.parse(net.Info('wlan0',link='up'),data,routes,'IP4.DNS[1]:10.10.10.1\nDHCP4.OPTION[1]:dhcp_lease_time = 300',
                    '  SSID: Sao Việt\n  signal: -57 dBm\n  freq: 2437\n tx bitrate: 72.2 MBit/s')
        self.assertTrue(x.online)
        self.assertEqual((x.ssid,x.signal,x.gateway,x.dhcp,x.dns),('Sao Việt','-57 dBm','10.10.10.1','DHCP',('10.10.10.1',)))
        self.assertIn('255.255.255.0',net.rows(x,detail=True)[1])
        self.assertIn('Chưa xác minh',net.rows(x,https=False)[5])
        self.assertNotIn('10.10.10.1',str(net.rows(net.parse(net.Info('eth0'),data,routes,''))))
        x.addr='169.254.1.3'
        self.assertFalse(x.online)
    def test_link(self):
        with tempfile.TemporaryDirectory() as d,patch.object(net,'SYS',Path(d)):
            p=Path(d)/'eth0'
            self.assertEqual(net.physical('eth0').link,'absent')
            p.mkdir()
            for k,v in [('carrier','1'),('speed','100'),('duplex','full')]:
                (p/k).write_text(v)
            self.assertEqual(net.physical('eth0').speed,'100 Mb/s')
            (p/'carrier').write_text('0')
            self.assertIn('Chưa có liên kết LAN',net.rows(net.physical('eth0')))
    def test_dns(self):
        q=b'\x01a\0\0\1\0\1'
        def rr(addr):return struct.pack('!6H',43,0x8180,1,1,0,0)+q+struct.pack('!HHHIH',49164,1,1,10,4)+socket.inet_aton(addr)
        self.assertEqual(net.reply(rr('8.8.8.8'),43,q),'8.8.8.8')
        self.assertEqual(net.reply(rr('8.8.8.8'),44,q),'')
        self.assertEqual(net.reply(rr('10.0.0.8'),43,q),'')
    def test_bind(self):
        with patch.object(net.socket,'socket') as mk:
            sock=mk.return_value
            sock.getsockopt.return_value=b'wlan0\0'
            x=net.Info('eth0',link='up',addr='10.10.10.13')
            with self.assertRaises(OSError):net.bound(x,socket.SOCK_STREAM)
            sock.close.assert_called_once()
            sock.getsockopt.return_value=b'eth0\0'
            net.bound(x,socket.SOCK_STREAM)
            sock.bind.assert_called_once_with((x.addr,0))
    def test_tone(self):
        self.assertNotEqual(set(jack.tones(20)),{0})
        self.assertEqual(set(jack.tones(0)),{0})


class Loops(unittest.IsolatedAsyncioTestCase):
    async def test_controller(self):
        with tempfile.TemporaryDirectory() as d,patch.object(net,'monitor',new_callable=AsyncMock) as monitor:
            folder=Path(d); c=service.Controller(folder)
            c.command(b'speed');self.assertEqual(c.page,'idle')
            for op in (b'detail',b'speedlan',b'wifi',b'speed'):
                c.command(op);await c.work
            self.assertEqual([k.args[:2] for k in monitor.await_args_list],
                             [('detail',False),('net',True),('wifi',False),('wifi',True)])
            c.command(b'ping');c.tick()
            self.assertIn(' wifi ',(folder/'state').read_text())
            c.until=0;c.tick()
            self.assertIn(' idle idle 0',(folder/'state').read_text())
            monitor.await_args.args[2]('ok',0,['old'])
            c.tick()
            self.assertNotIn('old',(folder/'state').read_text())
    async def test_top(self):
        with tempfile.TemporaryDirectory() as d,patch.object(net,'physical',side_effect=lambda n:net.Info(n,link='up')), \
             patch.object(net,'command',return_value='SSID: Test\nsignal: -50 dBm'):
            t=asyncio.create_task(service.top(Path(d)))
            await asyncio.sleep(.01)
            t.cancel();await asyncio.gather(t,return_exceptions=True)
            self.assertIn(' 4 1\nTest\n',(Path(d)/'top').read_text())
    async def test_network_throughput(self):
        x=net.Info('wlan0',link='up',addr='10.0.0.2',dns=('10.0.0.1',))
        r=Mock()
        with patch.object(net,'reach',return_value=True),patch.object(net,'resolve',return_value=('8.8.8.8','10.0.0.1')), \
             patch.object(net,'transfer',side_effect=[14.23,3.4]) as send:
            await net.check(x,False,r)
            send.assert_not_called()
            await net.check(x,True,r)
            self.assertEqual(r.call_args.args[0],'ok')
            self.assertIn('14,23',r.call_args.args[-1][3])
            self.assertEqual(send.await_count,2)
    async def test_unplug(self):
        x=net.Info('eth0',link='up',addr='10.0.0.2')
        r=Mock()
        with patch.object(net,'physical',side_effect=[x]+[net.Info('eth0',link='down')]*10), \
             patch.object(net,'sample',return_value=x),patch.object(net,'reach',return_value=True), \
             patch.object(net,'resolve',return_value=('','')):
            t=asyncio.create_task(net.monitor('net',False,r))
            await asyncio.sleep(.41)
            t.cancel();await asyncio.gather(t,return_exceptions=True)
            self.assertFalse(any(k.args[0]=='ok' for k in r.call_args_list))
            self.assertIn('Chưa có liên',r.call_args.args[-1][0])
    async def _exercise_main(self, stop):
        # RUN is bound in Controller.__init__ at import. Inject the real
        # controller with an explicit temporary folder, even on a live Pi.
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            frame, sock = root/'frame', root/'control.sock'
            controller = service.Controller(root)
            self.assertEqual(controller.folder, root)
            unlink, removed = Path.unlink, []
            frame.write_bytes(b'previous')
            sock.write_bytes(b'stale')
            def checked_unlink(path, *args, **kwargs):
                # Reject any unexpected target BEFORE a filesystem operation.
                self.assertIn(path, (frame, sock))
                removed.append(path)
                return unlink(path, *args, **kwargs)
            def on_tick():
                if tick.call_count == 1:
                    self.assertEqual(removed, [sock, frame])
                    self.assertFalse(frame.exists())
                    self.assertFalse(sock.exists())
                    frame.write_bytes(b'current')
                    sock.write_bytes(b'current')
                    if stop == 'signal':
                        signal_handler.call_args_list[0].args[1]()
                    elif stop == 'error':
                        raise RuntimeError('simulated tick failure')
            with patch.object(service, 'RUN', root), \
                 patch.object(service, 'Controller', return_value=controller) as factory, \
                 patch.object(controller, 'tick', side_effect=on_tick) as tick, \
                 patch.object(Path, 'unlink', checked_unlink), \
                 patch.object(service.socket, 'socket') as mk, \
                 patch.object(service.os, 'chmod') as chmod, \
                 patch.object(service, 'top', new_callable=AsyncMock) as top, \
                 patch.object(asyncio.get_running_loop(), 'add_signal_handler') as signal_handler:
                ch = mk.return_value.__enter__.return_value
                ch.recvmsg.side_effect = BlockingIOError()
                if stop == 'timeout':
                    with self.assertRaises(asyncio.TimeoutError):
                        await asyncio.wait_for(service.main(), .12)
                elif stop == 'error':
                    with self.assertRaisesRegex(RuntimeError, '^simulated tick failure$'):
                        await asyncio.wait_for(service.main(), 3)
                else:
                    await asyncio.wait_for(service.main(), 3)
                factory.assert_called_once()
                top.assert_called_once_with(root)
                ch.bind.assert_called_once_with(str(sock))
                chmod.assert_called_once_with(sock, 0o600)
                self.assertGreaterEqual(tick.call_count, 1)
                self.assertEqual(removed, [sock, frame, frame, sock])
                self.assertFalse(frame.exists())
                self.assertFalse(sock.exists())

    async def test_main(self):
        await self._exercise_main('timeout')

    async def test_main_signal_cleanup(self):
        await self._exercise_main('signal')

    async def test_main_error_cleanup(self):
        await self._exercise_main('error')


if __name__=='__main__':unittest.main()
