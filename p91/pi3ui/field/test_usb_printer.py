"""USB printer fixtures only. No access to real device nodes or print queues."""
import errno
import os
from pathlib import Path
import stat
import struct
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import usb_printer as p


class Printer(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for field in ('USB','MISC','NODES'):
            root=Path(tmp.name)/field
            root.mkdir()
            self.enterContext(patch.object(p,field,root))

    def fixture(self,name='1-1',number=0,model='Canon LBP2900',vid='04a9',klass='07',proto='02',ieee=''):
        dev=p.USB/name
        dev.mkdir(exist_ok=True)
        (dev/'product').write_text(model)
        (dev/'serial').write_text('never-show-serial')
        (dev/'idVendor').write_text(vid)
        interface=p.USB/(name+':1.'+str(number))
        interface.mkdir()
        for key,value in (('bInterfaceClass',klass),('bInterfaceSubClass','01'),
                          ('bInterfaceProtocol',proto),('ieee1284_id',ieee)):
            (interface/key).write_text(value)
        return interface

    def check(self,index=0,legacy_only=False):
        j,status,rows=p.describe(index,legacy_only=legacy_only)
        self.assertEqual(len(rows),6)
        self.assertLessEqual(max(map(len,rows)),36)
        self.assertNotIn('never-show',str(rows))
        return j,status,rows

    def test_absent(self):
        self.assertEqual(p.count(),0)
        self.assertEqual(self.check()[1],'warn')
        self.assertFalse(p.ipp_capable(0))

    def test_only_printers(self):
        self.fixture(model='Canon EOS camera',klass='ff')
        self.fixture('1-2',model='USB keyboard',klass='03',vid='ab12')
        self.fixture('1-3',model='USB scanner',klass='ff',vid='beef')
        self.assertEqual(p.count(),0)

    def test_dedup_canon_first_and_clamp(self):
        self.fixture('1-1',model='HP LaserJet',vid='03f0')
        self.fixture('1-2',number=0)
        self.fixture('1-2',number=1,ieee='MANUFACTURER:Canon;MODEL:LBP6000;SERN:never-show;')
        self.assertEqual(p.count(),2)
        with patch.object(p,'_status',return_value=(0x18,'')):
            self.assertIn('USB 1/2 · Canon LBP6000',self.check(-3)[2])
            self.assertIn('USB 2/2 · HP LaserJet',self.check(7)[2])

    def test_vendor_only_no_io(self):
        self.fixture(klass='ff',ieee='MFG:Canon;MDL:LBP2900;CMD:CAPT;SN:never-show;')
        with patch.object(p,'_status') as status:
            _,state,rows=self.check()
            self.assertEqual(state,'warn')
            self.assertIn('CAPT',str(rows))
            status.assert_not_called()

    def test_no_serial_or_command_string(self):
        self.fixture(ieee='MFG:Canon;MDL:LBP6030 S/N never-show;CMD:CAPT,never-show;'
                          'DES:never-show;SERIALNUMBER:never-show;')
        _,status,rows=self.check()
        self.assertEqual(status,'warn')
        self.assertIn('IEEE 1284',rows[1])
        self.assertIn('LBP6030',rows[0])
        self.assertIn('CAPT',str(rows))
        self.assertNotIn('hết giấy',str(rows))

    def test_ipp_protocol_active_and_alternate(self):
        self.fixture(proto='04')
        self.fixture('1-2',proto='02')
        self.fixture('1-3',proto='02')
        self.fixture('1-3',number=1,proto='04')
        self.fixture('1-4',proto='02')
        (p.USB/'1-2'/'descriptors').write_bytes(bytes([
            9,4,0,0,2,7,1,2,0,9,4,0,1,2,7,1,4,0]))
        self.assertEqual(p.count(),4)
        self.assertEqual(p.count(legacy_only=True),1)
        self.assertEqual([p.ipp_capable(i) for i in range(5)],[True,True,True,False,False])
        self.assertIn('IPP',str(self.check()[2]))
        self.assertTrue(self.check(9,True)[2][0].startswith('USB 1/1'))

    def test_cannot_infer_ipp_from_broken_descriptors(self):
        self.fixture()
        (p.USB/'1-1'/'descriptors').write_bytes(b'\0\x04\x07\x01\x04')
        self.assertFalse(p.ipp_capable(0))

    def test_basic_status_flags(self):
        self.fixture()
        for bits,status,text in ((0x18,'ok','Chưa thấy cờ lỗi'),
                                 (0x38,'warn','Có cờ hết giấy'),
                                 (0x08,'warn','ngoại tuyến'),
                                 (0x10,'warn','Có cờ lỗi chung')):
            with self.subTest(bits=bits),patch.object(p,'_read',return_value=bits):
                _,result,rows=self.check()
                self.assertEqual(result,status)
                self.assertIn(text,str(rows))

    def test_permission_and_busy(self):
        self.fixture()
        for err,word in ((PermissionError(),'nhóm lp'),(OSError(errno.EBUSY,'busy'),'đang bận')):
            with patch.object(p,'_read',side_effect=err):
                _,result,rows=self.check()
                self.assertEqual(result,'warn')
                self.assertIn(word,str(rows))

    def test_one_driver_query_only_when_bound(self):
        interface=self.fixture()
        driver=p.USB/'usblp'
        driver.mkdir()
        (interface/'driver').symlink_to(driver)
        entry=p.MISC/'lp3'
        entry.mkdir()
        (entry/'device').symlink_to(interface)
        (entry/'dev').write_text('180:3\n')
        self.assertEqual(p._node(interface),(p.NODES/'lp3',os.makedev(180,3)))
        (entry/'dev').write_text('6:3\n')
        with self.assertRaises(FileNotFoundError):
            p._node(interface)

    def test_regular_node_never_opened(self):
        path=p.NODES/'lp1'
        path.write_bytes(b'')
        with patch.object(p,'_node',return_value=(path,os.makedev(180,1))),patch.object(p.os,'open') as op:
            with self.assertRaises(FileNotFoundError):
                p._read(self.fixture())
            op.assert_not_called()

    def test_readonly_ioctl_and_close(self):
        iface=self.fixture()
        node=p.NODES/'lp0'
        num=os.makedev(180,0)
        meta=SimpleNamespace(st_mode=stat.S_IFCHR,st_rdev=num)
        def probe(fd,request,buf,mutate):
            self.assertEqual((fd,request,mutate),(12,0x060b,True))
            buf[:]=struct.pack('=i',24)
        with patch.object(p,'_node',return_value=(node,num)),patch.object(Path,'lstat',return_value=meta),\
                patch.object(p.os,'open',return_value=12) as op,patch.object(p.os,'fstat',return_value=meta),\
                patch.object(p.os,'close') as close,patch.object(p.fcntl,'ioctl',side_effect=probe) as ioctl:
            self.assertEqual(p._read(iface),24)
            self.assertEqual(op.call_args.args[1]&os.O_ACCMODE,os.O_RDONLY)
            self.assertTrue(op.call_args.args[1]&os.O_NONBLOCK)
            self.assertTrue(op.call_args.args[1]&os.O_NOFOLLOW)
            ioctl.assert_called_once()
            close.assert_called_once_with(12)

    def test_timeout_no_second_probe(self):
        iface=self.fixture()
        release=threading.Event()
        def wait(_):
            release.wait(1)
            return 0x18
        with patch.object(p,'_read',side_effect=wait) as raw,patch.object(p,'WAIT',.02):
            try:
                start=time.monotonic()
                self.assertIsNone(p._status(iface)[0])
                self.assertIsNone(p._status(iface)[0])
                self.assertLess(time.monotonic()-start,.5)
                raw.assert_called_once()
            finally:
                release.set()
                self.assertTrue(p._GATE.acquire(timeout=1))
                p._GATE.release()


if __name__=='__main__':
    unittest.main()
