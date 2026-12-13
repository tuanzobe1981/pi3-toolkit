"""Synthetic sysfs only. This does not open a network socket."""
from pathlib import Path
import ipaddress
import tempfile
import unittest
import sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from connect import hardware as H

def write(folder,**fields):
    folder.mkdir(parents=True,exist_ok=True)
    for k,v in fields.items():(folder/k).write_text(str(v)+'\n')

class Sys(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.apply(patch.multiple(H,SYS=self.root,PROC=self.root/'proc',_cache=None,_last_cpu=None))
        self.apply(patch.object(H,'_query',return_value=''))
    def apply(self,x):self.addCleanup(x.stop);return x.start()
    def usb(self,port='1-1.2',kind='08',driver='uas',vid='12ff',pid='0022',name='SSD'):
        dev=self.root/'bus/usb/devices'/port
        write(dev,idVendor=vid,idProduct=pid,devnum=2,manufacturer='Mẫu',product=name,serial='test',bmAttributes='c0')
        iface=dev/(port+':1.0')
        write(iface,bInterfaceClass=kind,bInterfaceSubClass='01',bInterfaceProtocol='01')
        if driver:(iface/'driver').symlink_to('/drivers/'+driver)
        return iface
    def net(self,name,device,wifi=False):
        p=self.root/'class/net'/name
        write(p,carrier=1,type=1,address='02:00:00:00:00:01')
        if wifi:(p/'wireless').mkdir()
        (p/'device').symlink_to(device)
        return p
    def test_disk(self):
        usb=self.usb()
        disk=H.usb_inventory()[0]
        self.assertEqual([disk[k] for k in ('serial','port','kind','vid','pid','power','driver','app')],
                         ['test','1-1.2','storage','12ff','0022','self','uas','files'])
        write(usb.parent,authorized='0')
        self.assertEqual(H.usb_inventory()[0]['status'],'blocked')
        (usb.parent/'devnum').unlink()
        self.assertEqual(H.usb_inventory(),[])
    def test_wifi_and_lan_roles(self):
        pi=self.root/'platform/dev0';pi.mkdir(parents=True)
        self.net('radio7',pi,True)
        self.net('radio2',self.usb(kind='ff',driver='rtl8xxxu'),True)
        self.net('oldlan99',self.usb('1-1.1.1','ff','lan78xx','0424','7800','Ethernet'))
        self.net('spare22',self.usb('1-1.4','ff','asix'))
        self.net('usb9',self.usb('1-1.5','ff','rndis_host'))
        roles={i['ifname']:i['role'] for i in H.network_snapshot()['network']}
        self.assertEqual(roles,dict(radio7='builtin_wifi',radio2='usb_wifi',oldlan99='builtin_lan',
                                    spare22='usb_lan',usb9='tether'))
        self.assertEqual({i['kind'] for i in H.usb_inventory()},{'phone','wifi','ethernet'})
    def test_uart(self):
        p=self.usb(kind='ff',driver='cdc_acm',vid='303a')
        q=self.root/'class/tty/ttyACM7'
        q.mkdir(parents=True);(q/'device').symlink_to(p)
        item=H.usb_inventory()[0]
        self.assertEqual(item['serial_nodes'],['/dev/ttyACM7'])
        self.assertEqual(item['kind'],'serial')
    def test_composite(self):
        p=self.usb(kind='07',driver='usblp')
        write(p.parent/'1-1.2:1.1',bInterfaceClass='06',interface='Document scanner')
        item=H.usb_inventory()[0]
        self.assertEqual(item['kinds'],['printer','scanner'])
    def test_class(self):
        for name,cl,kind in [('Barcode Reader','03','hid'),('HP Laser','07','printer'),('Android MTP','06','phone'),
                              ('HD Camera','0e','webcam'),('Card Reader','08','storage'),('USB Mic','01','audio'),
                              ('unknown','ff','unknown'),('Hub','09','hub'),('Scanner','06','scanner')]:
            self.assertEqual(H._classify(name,'0000','0000',set(),[(cl,'01','01')],[],[])[0][0],kind)
    def test_unknown(self):
        self.usb(kind='ff',driver='',name='?')
        row=H.usb_inventory()[0]
        self.assertEqual(row['kind'],'unknown')
        self.assertEqual(row['status'],'detected')
        self.assertTrue(row['error'])
    def test_router_and_conflict(self):
        self.assertEqual(len(H.conflicts([dict(ifname='b',ipv4=['192.168.8.10/22']),dict(ifname='a',ipv4=['192.168.10.9/24'])])),1)
        self.assertEqual(H.conflicts([dict(ifname='b',ipv4=['10.0.0.3/24']),dict(ifname='a',ipv4=['10.1.0.3/24'])]),[])
    def test_metrics(self):
        proc=self.root/'proc'
        write(proc,stat='cpu  10 20 30 40 0 0 0 0',meminfo='MemAvailable: 512000 kB\nMemTotal: 900096 kB')
        write(self.root/'class/thermal/thermal_zone0',temp=49200)
        write(self.root/'class/hwmon/hwmon1',name='rpi_volt',in0_lcrit_alarm=1)
        s=H.system_stats()
        self.assertEqual(s['temp_c'],49.2)
        self.assertIsNone(s['cpu_pct'])
        self.assertEqual(s['ram_available_mib'],500)
        self.assertTrue(s['undervoltage'])
        write(proc,stat='cpu  20 20 30 50 0 0 0 0')
        self.assertEqual(H.system_stats()['cpu_pct'],50.)
    def test_cache(self):
        self.usb()
        first=H.snapshot();first['usb'].clear()
        self.assertEqual(len(H.snapshot()['usb']),1)
        H.invalidate();self.assertEqual(len(H.snapshot()['usb']),1)

class Camera(unittest.TestCase):
    def setUp(self):
        self.own=bytes.fromhex('020000000001')
        self.mac=bytes.fromhex('020000000002')
        self.a=H._Observation('board9',0)
        self.a.verify((self.own,set(),set()))
    def packet(self,ip='192.168.67.3',mac=None,target=None,iface='board9',direction=1):
        src=mac or self.mac
        addr=ipaddress.IPv4Address(ip).packed
        frame=bytes.fromhex('0001080006040001')+src+addr+bytes(6)+(ipaddress.IPv4Address(target).packed if target else addr)
        self.a.notice(frame,(iface,0x806,direction,1,src))
    def test_hint(self):
        self.packet()
        self.assertEqual(str(self.a.ip),'192.168.67.3')
        self.assertRaises(ValueError,self.a.verify,(self.own,{self.a.ip},set()))
    def test_foreign(self):
        self.packet(iface='radio7');self.packet(direction=4);self.packet(mac=self.own);self.packet(target='192.168.67.9')
        self.assertIsNone(self.a.ip)
    def test_multiple(self):
        self.packet()
        self.assertRaises(ValueError,self.packet,mac=bytes.fromhex('020000000003'))
    def test_change(self):
        self.packet();self.assertRaises(ValueError,self.packet,'192.168.67.4')
    def test_bad(self):
        self.assertRaises(ValueError,self.packet,'203.0.113.5')
if __name__=='__main__':unittest.main()
