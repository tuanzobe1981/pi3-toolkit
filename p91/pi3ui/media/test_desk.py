"""Offline service integration. No sockets, system data or personal images."""
import json
from pathlib import Path
import stat
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from PIL import Image
import daemon as d


class Portal:
    def __init__(self,folder,*_):
        self.folder=folder
        self.url=''
        self.ttl=0
        self.opens=0

    def open(self,ip):
        self.opens+=1
        self.url='http://'+ip+':8766'
        self.ttl=600

    def status(self):
        return (self.url,'00010002',self.ttl) if self.ttl else ('','',0)

    def close(self):
        self.url=''
        self.ttl=0


class Desk(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)/'base'
        self.run=Path(tmp.name)/'run'
        for dest in self.base,self.run:
            dest.mkdir(mode=0o700)
        self.ip='192.168.10.12'
        self.now=60.
        self.enterContext(patch.object(d,'CLOCK',side_effect=lambda:self.now))
        self.generate=self.enterContext(patch.object(d,'make_code',return_value=b'P1\n1 1\n0\n'))
        self.desk=d.Desk(self.base,self.run,portal=Portal,addr=lambda:self.ip)
        self.addCleanup(self.desk.close)
        self.send=self.desk.command

    def frame(self):
        rows=self.desk.frame().decode().splitlines()
        header=rows[0].split()
        self.assertEqual(len(header),13)
        self.assertEqual(header[0],'P4')
        self.assertEqual(len(rows[6].split()),32)
        return header,rows

    def wait(self,condition):
        limit=time.monotonic()+3
        while time.monotonic()<limit:
            self.frame()
            if condition():
                return
            time.sleep(.004)
        self.fail('Timed out waiting for serialized task')

    def snapshot(self,name,status):
        path=self.run/name
        self.wait(path.exists)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
        header,*lines=path.read_text().splitlines()
        self.assertRegex(header,rf'^F6 [0-9]+ {name} {status} [0-9]+$')
        self.assertEqual(len(lines),6)
        self.assertTrue(all(len(x.encode())<=92 for x in lines))
        return lines

    def start(self):
        self.send('ping 0')
        self.send('open')

    def closed(self):
        header,rows=self.frame()
        self.assertEqual(header[11],'0')
        self.assertEqual(rows[3:5],['',''])
        self.assertFalse((self.run/'receive.pbm').exists())

    def test_capacity_unit_is_tenths_of_gib(self):
        for free,expected in ((0,0),(2**30,10),(53*2**30+2**29,535)):
            with patch.object(d.shutil,'disk_usage',return_value=SimpleNamespace(free=free)):
                self.assertEqual(int(self.frame()[0][10]),expected)

    def test_open_requires_heartbeat_and_pin_not_in_qr(self):
        self.send('open')
        self.closed()
        self.assertFalse(self.desk.web.opens)
        self.start()
        self.send('open')
        header,rows=self.frame()
        self.assertEqual(header[11],'600')
        self.assertEqual(rows[3:5],['http://192.168.10.12:8766','00010002'])
        self.generate.assert_called_once_with(rows[3])
        self.assertEqual(self.desk.web.opens,1)
        self.assertEqual(self.desk.web.folder,self.base/'common')
        self.assertEqual(stat.S_IMODE((self.run/'receive.pbm').stat().st_mode),0o600)
        self.send('close')
        self.send('leave')
        self.send('open')
        self.closed()

    def test_expire_on_lost_ui(self):
        self.start()
        self.now+=5.
        self.send('ping 0')
        self.now+=5.
        self.assertEqual(self.frame()[0][11],'600')
        self.now+=1.5
        self.closed()

    def test_expire_on_ip_change_or_portal_timeout(self):
        self.start()
        self.ip='192.168.1.60'
        self.now+=2.2
        self.closed()
        self.start()
        self.desk.web.ttl=0
        self.closed()

    def test_no_ip_and_qr_failure(self):
        self.ip=''
        self.start()
        self.closed()
        self.assertTrue(self.frame()[1][5])
        self.ip='10.0.0.17'
        self.generate.side_effect=ImportError()
        self.start()
        _,rows=self.frame()
        self.assertIn(self.ip,rows[3])
        self.assertTrue(rows[5])
        self.assertFalse((self.run/'receive.pbm').exists())

    def test_local_addresses_only(self):
        def link(nic,addr,flags=None):
            return dict(ifname=nic,flags=flags or ['UP'],operstate='UP',
                        addr_info=[dict(scope='global',family='inet',local=addr)])
        eth=link('eth0','10.1.2.3')
        wifi=link('wlan0','192.168.3.5')
        self.assertEqual(d.address_of([eth,wifi]),'192.168.3.5')
        self.assertEqual(d.address_of([eth,link('wlan0','192.168.4.1')]),'10.1.2.3')
        self.assertFalse(d.address_of([link('eth0','10.0.0.1',['UP','NO-CARRIER']),
                                       link('wlan0','8.8.8.8'),link('vpn0','10.1.2.3')]))

    def test_file_manager_and_malformed_messages(self):
        with patch.object(self.desk.files,'command') as route,patch.object(self.desk.job,'submit') as task:
            self.send('fs list 0 0')
            route.assert_called_once_with('fs list 0 0')
            for msg in ('photo -1','wall 400','pc 0\n','pc-close!','wall-reset bad','play 0'):
                self.send(msg)
            task.assert_not_called()

    def test_pc_report_from_common_and_close(self):
        common=self.base/'common'
        self.enterContext(patch.object(d.computer,'COMMON',common))
        report=dict(kind='PI-CHECK',schema=1,captured_at='2026-12-12T09:10:11+07:00',
                    ref='0A2B',os='Windows 10',build=19045,bits=64,cpu_percent=30,logical_cpus=4,
                    memory_total_mib=8192,memory_free_mib=4096,disk_total_mib=32768,
                    disk_free_mib=16384,links_up=1)
        src=common/'PI-CHECK-20261212-091011-0A2B.json'
        src.write_text(json.dumps(report))
        self.send('pc 0')
        data=self.snapshot('pc','ok')
        self.assertIn('0A2B',data[0])
        self.assertIn('Windows 10',data[1])
        self.send('pc-close')
        self.wait(lambda:not (self.run/'pc').exists())
        self.assertTrue(src.exists())

    def test_pc_error_does_not_show_exception(self):
        with patch.object(d.computer,'describe',side_effect=OSError('sensitive internal details')):
            self.send('pc 2')
            rows=self.snapshot('pc','error')
            self.assertFalse('sensitive' in str(rows))

    def test_photo_wallpaper_and_exit(self):
        src=self.base/'pictures'/'local.png'
        Image.new('RGB',(72,40),'red').save(src)
        self.send('photo 0')
        self.assertEqual(self.snapshot('photo','ok')[1],src.name)
        self.assertEqual((self.run/'image').stat().st_size,307200)
        self.send('wall 0')
        self.wait(lambda:(self.base/'wallpaper.rgb565').exists())
        self.send('wall-reset')
        self.wait(lambda:not (self.base/'wallpaper.rgb565').exists())
        self.send('photo-close')
        self.wait(lambda:not any((self.run/p).exists() for p in ('photo','image')))
        self.assertTrue(src.exists())

    def test_close_during_pc_load_discards_result_and_keeps_portal_alive(self):
        entered=threading.Event()
        release=threading.Event()
        def slow(*args):
            entered.set()
            release.wait(3)
            return 0,'ok',['mock']
        self.start()
        with patch.object(d.computer,'describe',side_effect=slow):
            self.send('pc 0')
            try:
                self.assertTrue(entered.wait(2))
                self.now+=5
                self.send('ping 0')
                self.assertEqual(self.frame()[0][11],'600')
                self.send('pc-close')
            finally:
                release.set()
            self.wait(lambda:self.desk.pending is None or
                      (self.desk.pending.done() and not (self.run/'pc').exists()))

    def test_photo_close_then_pc_does_not_leave_stale_image(self):
        entered=threading.Event()
        release=threading.Event()
        original=self.desk.gallery.command
        def slow(line):
            if line=='photo 0':
                entered.set()
                release.wait(3)
            return original(line)
        Image.new('RGB',(72,40),'blue').save(self.base/'common'/'test.jpg')
        with patch.object(self.desk.gallery,'command',side_effect=slow):
            self.send('photo 0')
            try:
                self.assertTrue(entered.wait(2))
                self.send('photo-close')
                self.send('pc 0')
            finally:
                release.set()
            self.wait(lambda:(self.run/'pc').exists())
            self.assertFalse((self.run/'photo').exists())
            self.assertFalse((self.run/'image').exists())


if __name__=='__main__':
    unittest.main()
