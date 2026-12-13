"""Real disk, generated image and simulated CUPS/SANE transports only."""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from connect import paper as P
from connect import files as F
from connect.state import Error

class Task:
    def check(self):pass

class Submit:
    def submit(self,uid,title,device,worker):return worker(Task())

class TestPaper(unittest.TestCase):
    def stub(self,m,n,**args):
        p=patch.object(m,n,**args)
        self.addCleanup(p.stop);return p.start()
    def setUp(self):
        box=tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.root=Path(box.name)
        self.stub(F,'roots',return_value={'pi':(box.name,None)})
        self.stub(P,'_cups',side_effect=self.cups)
        self.stub(P,'_scanner',return_value='genesys:libusb:001:001')
        self.stub(P,'_read_scan',side_effect=self.scan)
        own=patch.object(P,'_owners',{});own.start();self.addCleanup(own.stop)
        self.jobs=Submit()
        self.files=F.Files(self.jobs)
        self.calls=[]
        self.a=b''
    def scan(self,device,dpi,color,tmp,h):
        with Image.new('RGB',(140,170),'red') as im:im.save(tmp,'PNG')
    def cups(self,argv,fd=None):
        self.calls.append(argv)
        if argv[0]==P.LIST:
            if argv[1]=='-p':return 'printer HP-Lab is idle.  enabled since now\nprinter Office disabled since now\nprinter -x is idle\n'
            return 'HP-Lab-5 user 420 date\nHP-Lab-3 another 9000 date\n'
        if argv[0]==P.LP and fd is not None:
            self.a=os.read(fd,16)
            return 'request id is HP-Lab-5 (1 file(s))\n'
        return ''
    def invoke(self,op,who='one',**kw):
        data=dict(op=op,printer='HP-Lab',confirm=True)
        return P.run(who,dict(data,**kw),self.files,self.jobs)
    def prepare(self,good=True):
        (self.root/'photo.any').write_bytes(b'%PDF-test' if good else b'not a document')
        version=self.files.listing('one',{'root':'pi'})['files'][0]['version']
        return {'root':'pi','path':'photo.any','version':version}
    def test_bounded_config(self):
        for good in ('genesys:libusb:001:012','pixma:04A12345_ABCD','epson2:libusb:002:010'):
            self.assertTrue(P._usb_name(good))
        for bad in ('airscan:abc','net:foo','test','--help','genesys:libusb:0:12','genesys:libusb:001:011;id','pixma:abc/URL'):
            self.assertFalse(P._usb_name(bad))
    def test_print(self):
        result=self.invoke('print',**self.prepare(),copies=2,duplex=True,paper='Letter',color=True)
        self.assertIn('HP-Lab-5',result)
        self.assertTrue(self.a.startswith(b'%PDF-'))
        self.assertIn('media=Letter',self.calls[1])
        self.assertIn('hold',self.calls[1])
        self.assertIn('sides=two-sided-long-edge',self.calls[1])
        self.assertEqual(self.calls[2],[P.LP,'-i','HP-Lab-5','-H','resume'])
        self.assertNotIn('photo.any',str(self.calls))
    def test_held_fail(self):
        def changed(*a):raise Error('Đã thay đổi.')
        d=self.prepare()
        self.stub(F.Disk,'_confirm',side_effect=changed)
        self.assertRaises(Error,self.invoke,'print',**d)
        self.assertIn([P.CANCEL,'HP-Lab-5'],self.calls)
        self.assertNotIn('resume',repr(self.calls))
    def test_bad_header(self):
        self.assertRaises(Error,self.invoke,'print',**self.prepare(False))
        self.assertNotIn('hold',repr(self.calls))
    def test_stale(self):
        d=self.prepare()
        (self.root/'photo.any').write_bytes(b'%PDF-test replacement')
        self.assertRaises(Error,self.invoke,'print',**d)
        self.assertNotIn('hold',repr(self.calls))
    def test_unsafe(self):
        for kwargs in (dict(printer='-a'),dict(printer='A;B'),dict(copies=11),dict(copies=True),dict(color='yes'),
                       dict(duplex=1),dict(paper='invalid'),dict(confirm=False),dict(root='Net')):
            self.assertRaises(Error,self.invoke,'test',**kwargs)
        for kwargs in (dict(format='tiff'),dict(dpi=1200),dict(root='Net')):
            self.assertRaises(Error,self.invoke,'scan',**kwargs)
        self.assertEqual(self.calls,[])
    def test_deny_disabled(self):
        self.assertRaises(Error,self.invoke,'test',printer='Office')
        self.assertRaises(Error,self.invoke,'test',printer='Alien')
        self.assertNotIn('hold',repr(self.calls))
    def test_print_page(self):
        self.assertIn('CUPS',self.invoke('test'))
        self.assertTrue(self.a.startswith(b'%PDF-'))
        self.assertEqual(len(P.status()['printers']),2)
        self.assertEqual(P.status()['jobs'],[])
        self.assertEqual(P.status('one')['jobs'][0]['id'],'HP-Lab-5')
    def test_cancel(self):
        self.invoke('test')
        self.assertRaises(Error,self.invoke,'cancel',job='HP-Lab-3')
        self.assertRaises(Error,self.invoke,'cancel',who='two',job='HP-Lab-5')
        self.assertEqual(self.invoke('cancel',job='HP-Lab-5')['status'],'cancel_requested')
        self.assertRaises(Error,self.invoke,'cancel',job='HP-Lab-5')
    def test_scan(self):
        for fmt,sig in [('png',b'\x89PNG'),('jpeg',b'\xff\xd8'),('pdf',b'%PDF')]:
            result=self.invoke('scan',format=fmt,dpi=150)
            dest=self.root/result.rsplit(' ',1)[-1]
            self.assertTrue(dest.read_bytes().startswith(sig))
        self.assertEqual(len(list(self.root.iterdir())),3)
        self.assertEqual(self.calls,[])
    def test_scan_error(self):
        P._read_scan.side_effect=lambda dev,dpi,color,tmp,h:tmp.write(b'broken')
        self.assertRaises(Error,self.invoke,'scan')
        self.assertFalse(list(self.root.iterdir()))
    def test_absent(self):
        P._scanner.return_value=''
        P._cups.side_effect=Error('no hardware')
        s=P.status('test')
        self.assertFalse(s['cups'] or s['scanner'])
        self.assertRaises(Error,self.invoke,'scan')

if __name__=='__main__':unittest.main()
