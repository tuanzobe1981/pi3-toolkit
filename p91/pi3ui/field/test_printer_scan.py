"""Discovery fixtures only. No DNS, print jobs, hardware access or subprocesses."""
import asyncio
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import AsyncMock, call, mock_open, patch

import printer_scan as scan


def advert(nic='eth0', host='192.168.1.58', kind='_ipp._tcp', port=631,
           name=r'Canon\032iR-ADV', txt='"ty=Copier" "rp=ipp/print"', family='IPv4', domain='local'):
    return f'=;{nic};{family};{name};{kind};{domain};copier.local;{host};{port};{txt}'


LAN = advert()
USB = advert('lo','127.0.0.1',port=60000)
LEGACY = advert(kind='_printer._tcp',port=515)
RAW = advert(kind='_pdl-datastream._tcp',port=9100)
SECURE = advert(kind='_ipps._tcp',port=443,txt='"rp=/ipp/copier"')


class Records(unittest.TestCase):
    def test_lan_and_local_queues(self):
        for host in ('192.168.1.58','172.31.2.9','10.1.2.3','169.254.15.47'):
            self.assertTrue(scan.parse(advert(host=host)).ipp)
        row=scan.parse(LAN)
        self.assertEqual(row.name,'Canon iR-ADV')
        self.assertEqual(row.rp,'/ipp/print')
        self.assertFalse(row.local)
        self.assertTrue(scan.parse(USB).local)
        self.assertTrue(scan.parse(SECURE).ipp)
        self.assertEqual(scan.parse(SECURE).rp,'/ipp/copier')

    def test_discard_wifi_public_and_unrelated_advertisements(self):
        for line in [advert(nic='wlan0'), advert(nic='eth1'), advert(family='IPv6'),
                     advert(domain='example.org'),advert(kind='_http._tcp'),
                     advert(port=0),advert(port=65536),advert(port='xx'),LAN[1:],
                     '+;'+LAN[2:],'-;'+LAN[2:],LAN+'A'*4096, '=;eth0;IPv4;']:
            with self.subTest(line=line[:60]):self.assertIsNone(scan.parse(line))
        for addr in ('8.8.8.8','192.169.1.8','172.32.0.1','0.0.0.0','127.0.0.1',
                     '224.0.0.251','::1','printer.lan','10.0.0.999'):
            with self.subTest(host=addr):self.assertIsNone(scan.parse(advert(host=addr)))

    def test_no_other_loopback_or_local_path(self):
        for changes in ({'port':59999},{'port':631},{'kind':'_ipps._tcp'},
                        {'host':'127.0.0.2'},{'host':'10.0.0.2'},{'nic':'eth0'},
                        {'txt':'"rp=admin"'},{'txt':'"rp=../ipp/print"'}):
            args=dict(nic='lo',host='127.0.0.1',port=60000)
            args.update(changes)
            with self.subTest(**changes):self.assertIsNone(scan.parse(advert(**args)))

    def test_legacy_ports_and_bad_paths_are_not_ipp_sessions(self):
        for line in (RAW,LEGACY,advert(port=443),advert(port=8080),
                     advert(txt='"rp=http://example.org"'),advert(txt='"rp=../../admin"'),
                     advert(txt='"rp=print?job=1"'),advert(txt='"rp=ipp//print"')):
            row=scan.parse(line)
            self.assertFalse(row and row.ipp)


class Discovery(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.rows=[]
        async def fixtures(kind):
            return [r for r in map(scan.parse,self.rows) if r and r.kind==kind]
        self.browse=self.enterContext(patch.object(scan,'browse',AsyncMock(side_effect=fixtures)))
        self.local=self.enterContext(patch.object(scan,'local_usb',AsyncMock(return_value=True)))
        self.link=self.enterContext(patch.object(scan.net,'physical',return_value=SimpleNamespace(link='up')))
        self.count=self.enterContext(patch.object(scan.usb,'count',return_value=0))
        self.capable=self.enterContext(patch.object(scan.usb,'ipp_capable',return_value=False))
        self.usb=self.enterContext(patch.object(scan.usb,'describe',return_value=(
             0,'warn',['USB 1/1 · Canon LBP','Chưa có trạng thái','','','',''])))
        self.ipp=self.enterContext(patch.object(scan.ipp,'describe_advertised',AsyncMock(return_value=(
             0,'ok',['LAN · Canon iR','IPP · Sẵn sàng','','','','']))))

    async def test_merge_services_query_only_selected(self):
        self.rows=[LEGACY,LAN,RAW,LAN,advert(name='Office',host='10.1.1.10'),
                   advert(nic='wlan0',host='10.1.2.1'),advert(host='8.8.8.8')]
        i,status,rows=await scan.select(-1,False)
        self.assertEqual((i,status),(0,'ok'))
        self.assertTrue(rows[0].startswith('1/2 LAN · Canon'))
        self.ipp.assert_awaited_once_with('192.168.1.58',631,'/ipp/print',False,False)
        self.link.assert_called_with('eth0')
        self.usb.assert_not_called()
        i,_,rows=await scan.select(500,False)
        self.assertEqual(i,1)
        self.assertIn('2/2 LAN',rows[0])
        self.assertEqual(self.ipp.await_args.args[0],'10.1.1.10')

    async def test_secure_and_legacy(self):
        self.rows=[SECURE]
        await scan.select(0,False)
        self.ipp.assert_awaited_once_with('192.168.1.58',443,'/ipp/copier',True,False)
        self.ipp.reset_mock()
        self.rows=[LEGACY,RAW]
        i,st,rows=await scan.select(0,False)
        self.assertEqual((i,st),(0,'warn'))
        self.assertIn('1/1 LAN',rows[0])
        self.assertIn('192.168.1.58',rows)
        self.ipp.assert_not_awaited()

    async def test_disable_lan_when_unplugged_or_usb_only(self):
        self.rows=[LAN,SECURE,LEGACY]
        self.link.return_value.link='down'
        self.assertEqual((await scan.select(0,False))[1],'warn')
        self.link.return_value.link='up'
        self.browse.reset_mock()
        self.assertEqual((await scan.select(0,True))[1],'warn')
        self.browse.assert_awaited_once_with('_ipp._tcp')
        self.ipp.assert_not_awaited()

    async def test_sysfs_legacy_without_avahi(self):
        self.browse.side_effect=FileNotFoundError()
        i,st,rows=await scan.select(0,False)
        self.assertEqual((i,st),(0,'warn'))
        self.assertIn('Avahi',' '.join(rows))
        self.count.return_value=1
        i,st,rows=await scan.select(0,True)
        self.assertEqual((i,st),(0,'warn'))
        self.usb.assert_called_once_with(0,legacy_only=False)
        self.assertEqual(rows[0],'USB 1/1 · Canon LBP')
        self.ipp.assert_not_awaited()

    async def test_usb_ipp_legacy_and_lan_count_once_each(self):
        self.rows=[USB,USB,LAN,RAW]
        self.count.side_effect=lambda legacy_only=False: 1 if legacy_only else 2
        self.capable.side_effect=lambda i: i==0
        self.ipp.return_value=0,'ok',['USB · Canon G','IPP · Sẵn sàng','127.0.0.1','','','']
        i,_,rows=await scan.select(0,False)
        self.assertEqual(rows[0],'1/3 USB · Canon LBP')
        self.usb.assert_called_once_with(0,legacy_only=True)
        i,_,rows=await scan.select(1,False)
        self.assertEqual(rows[0],'2/3 USB · Canon G')
        self.assertNotIn('127.0.0.1',' '.join(rows))
        self.ipp.assert_awaited_once_with('127.0.0.1',60000,'/ipp/print',False,True)
        self.local.assert_awaited_with(60000)
        i,_,rows=await scan.select(99,True)
        self.assertEqual((i,rows[0]),(1,'USB 2/2 · Canon G'))

    async def test_no_physical_ipp_usb_means_no_loopback(self):
        self.rows=[USB]
        self.assertEqual((await scan.select(0,True))[1],'warn')
        self.count.return_value=1
        await scan.select(0,False)
        self.usb.assert_called_once_with(0,legacy_only=False)
        self.ipp.assert_not_awaited()

    async def test_partial_ipp_usb_publication_never_duplicates(self):
        self.rows=[USB]
        self.count.return_value=2
        self.capable.return_value=True
        _,_,rows=await scan.select(0,False)
        self.assertIn('1/2 USB',rows[0])
        self.usb.assert_called_once_with(0,legacy_only=False)
        self.ipp.assert_not_awaited()

    async def test_jam_keeps_reported_model_and_service_error_shows_advertisement(self):
        self.rows=[LAN]
        self.ipp.return_value=0,'error',['LAN · Canon C3326','Kẹt giấy','','','','']
        _,status,rows=await scan.select(0,False)
        self.assertEqual(status,'error')
        self.assertIn('Canon C3326',rows[0])
        self.assertIn('Kẹt giấy',rows)
        self.ipp.return_value=0,'error',['LAN · Máy in IPP','Không kết nối','','','','']
        _,status,rows=await scan.select(0,False)
        self.assertEqual(status,'error')
        self.assertIn('Canon iR-ADV',rows[0])

    async def test_selection_cap_and_title_width(self):
        self.rows=[advert(host=f'192.168.1.{v}') for v in range(1,106)]
        self.ipp.return_value=0,'ok',['LAN · Canon '+('A'*40),'','','','','']
        i,_,rows=await scan.select(108,False)
        self.assertEqual(i,99)
        self.assertIn('100/100 LAN',rows[0])
        self.assertLessEqual(len(rows[0]),36)
        self.ipp.assert_awaited_once()

    async def test_reject_unverified_ipp_usb_listener(self):
        self.rows=[USB]
        self.count.return_value=1
        self.capable.return_value=True
        self.local.return_value=False
        await scan.select(0,True)
        self.usb.assert_called_once_with(0,legacy_only=False)
        self.ipp.assert_not_awaited()

    async def test_watch_drops_stale_status_and_resets_on_unplug(self):
        # Disconnect after the selected device was queried, before its result is published.
        before=(('1-1',),'1','1')
        after=((),'0','2')
        publication=[]
        def publish(status,i,rows):
            publication.append((status,i,rows))
            if status!='busy':raise asyncio.CancelledError()
        async def select(i,only):
            if i:return i,'ok',['stale']
            return 0,'warn',['empty']
        with patch.object(scan,'fingerprint',side_effect=[before,after,after,after]), \
             patch.object(scan,'select',AsyncMock(side_effect=select)) as check:
            with self.assertRaises(asyncio.CancelledError):await scan.watch(2,False,publish)
        self.assertEqual(check.await_args_list,[call(2,False),call(0,False)])
        self.assertEqual(publication[-1],('warn',0,['empty']))
        self.assertNotIn('stale',str(publication))

    async def test_watch_detects_change_while_idle(self):
        before=(('1-2',),'1','5')
        after=((),'1','5')
        state=[before]
        published=[]
        def publish(status,i,rows):
            if status!='busy':
                published.append(i)
                if len(published)==2:raise asyncio.CancelledError()
        async def unplug(delay):
            state[0]=after
        async def select(i,only):return i,'ok',['active']
        with patch.object(scan,'fingerprint',side_effect=lambda:state[0]), \
             patch.object(scan,'select',side_effect=select),patch.object(scan.asyncio,'sleep',side_effect=unplug):
            with self.assertRaises(asyncio.CancelledError):await scan.watch(3,True,publish)
        self.assertEqual(published,[3,0])


class Adapter(unittest.IsolatedAsyncioTestCase):
    async def test_ipp_usb_requires_running_daemon_root_listener_and_matching_port(self):
        def record(addr='0100007F',port=60000,state='0A',uid=0):
            return f'0: {addr}:{port:04X} 00000000:0000 {state} 00:00 00:00 00 {uid} 0 4873\n'
        with patch.object(scan.net,'command',return_value='active\n') as active:
            self.assertFalse(await scan.local_usb(631))
            active.assert_not_awaited()
            for row in (record(uid=1000),record(state='01'),record(port=60001),
                        record(addr='00000000'),record(addr='0200007F'),'invalid line'):
                with patch.object(Path,'open',mock_open(read_data=row)):
                    self.assertFalse(await scan.local_usb(60000))
            with patch.object(Path,'open',mock_open(read_data=record())):
                self.assertTrue(await scan.local_usb(60000))
                active.return_value='inactive'
                self.assertFalse(await scan.local_usb(60000))
            active.assert_awaited_with('/usr/bin/systemctl','is-active','ipp-usb.service')

    async def test_browse_reads_only_resolved_matching_records(self):
        stream=asyncio.StreamReader()
        stream.feed_data(('\n'.join([LAN,RAW,advert(nic='wlan0'),'+;eth0;',advert(host='8.8.8.8')])+'\n').encode())
        stream.feed_eof()
        proc=SimpleNamespace(stdout=stream,returncode=0,wait=AsyncMock(return_value=0))
        with patch.object(scan.asyncio,'create_subprocess_exec',return_value=proc) as start:
            self.assertEqual(await scan.browse('_ipp._tcp'),[scan.parse(LAN)])
        self.assertEqual(start.await_args.args[0],'/usr/bin/avahi-browse')
        self.assertIn('_ipp._tcp',start.await_args.args)

    async def test_fingerprint_tracks_usb_and_carrier(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            (path/'eth0').mkdir()
            carrier=path/'eth0'/'carrier'
            carrier.write_text('0')
            with patch.object(scan,'SYS',path),patch.object(scan.net,'SYS',path):
                a=scan.fingerprint()
                (path/'1-2').mkdir()
                b=scan.fingerprint()
                self.assertNotEqual(a,b)
                carrier.write_text('1')
                self.assertNotEqual(b,scan.fingerprint())


if __name__=='__main__':
    unittest.main()
