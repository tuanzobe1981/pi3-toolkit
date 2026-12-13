"""Real temporary local data, synthetic removable media. Never use system mounts."""
import contextlib,hashlib,io,os,stat,sys,tempfile,time,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from connect import files as F
from connect.state import Error,Jobs,Store

class Work:
    cancel_fn=None
    def __init__(self):self.done=self.total=0;self.stop=False;self.history=[]
    def check(self):
        if self.stop:raise Error('stop')
    def progress(self,done,total):
        self.done,self.total=done,total;self.history.append((done,total));self.check()
class Immediate:
    def submit(self,owner,title,device,worker):
        self.task=Work()
        return worker(self.task)

class Data(unittest.TestCase):
    def setUp(self):
        box=tempfile.TemporaryDirectory();self.addCleanup(box.cleanup)
        self.root=Path(box.name);self.pi=self.root/'pi';self.usb=self.root/'usb'
        self.pi.mkdir();self.usb.mkdir()
        self.map={'pi':(str(self.pi),None),'usb2':(str(self.usb),None)}
        m=patch.object(F,'roots',side_effect=lambda:dict(self.map));m.start();self.addCleanup(m.stop)
        self.jobs=Immediate();self.api=F.Files(self.jobs)
        self.payload=bytes(range(256))*1830
        (self.pi/'file.bin').write_bytes(self.payload)
    def files(self,side='pi',**kw):
        d=self.api.listing('phone',dict(root=side,**kw))
        return {row['name']:row for row in d['files']}
    def item(self,name='file.bin',side='pi'):
        return dict(path=name,version=self.files(side)[name]['version'])
    def act(self,op='copy',items=None,**kw):
        d=dict(op=op,root='pi',dest='usb2',items=[self.item()] if items is None else items)
        return self.api.transfer('phone',dict(d,**kw))
    def test_copy(self):
        self.assertIn('SHA-256',self.act())
        self.assertEqual((self.usb/'file.bin').read_bytes(),self.payload)
        self.assertEqual(self.jobs.task.done,len(self.payload))
        self.assertGreater(len(self.jobs.task.history),4)
        self.assertRaises(Error,self.act)
        self.assertEqual((self.usb/'file.bin').read_bytes(),self.payload)
        self.assertEqual((self.pi/'file.bin').read_bytes(),self.payload)
    def test_move(self):
        self.assertRaises(Error,self.act,'move')
        self.act('move',confirm=True)
        self.assertFalse((self.pi/'file.bin').exists())
        self.assertEqual((self.usb/'file.bin').read_bytes(),self.payload)
    def test_conflict_batch(self):
        (self.pi/'z').write_bytes(b'new');(self.usb/'Z').write_bytes(b'old')
        self.assertRaises(Error,self.act,'move',[self.item(),self.item('z')],confirm=True)
        self.assertEqual([f.name for f in self.usb.iterdir()],['Z'])
        self.assertTrue((self.pi/'file.bin').exists())
    def test_hash_guard(self):
        original=F.Disk._digest
        def fault(db,side,*args):
            digest=original(db,side,*args)
            return b'wrong' if side=='usb2' else digest
        with patch.object(F.Disk,'_digest',fault):
            self.assertRaises(Error,self.act,'move',confirm=True)
        self.assertTrue((self.pi/'file.bin').exists())
    def test_mkdir_rename_delete(self):
        self.api.change('phone',dict(op='mkdir',root='pi',name='New'))
        self.assertTrue((self.pi/'New').is_dir())
        self.api.change('phone',dict(op='rename',root='pi',name='new-file',**self.item()))
        item=dict(op='delete',root='pi',**self.item('new-file'))
        self.assertRaises(Error,self.api.change,'phone',item)
        self.api.change('phone',dict(item,confirm=True))
        self.assertFalse((self.pi/'new-file').exists())
    def test_version(self):
        old=self.item();(self.pi/'file.bin').write_bytes(b'new')
        self.assertRaises(Error,self.act,'move',[old],confirm=True)
        with self.assertRaises(Error):
            with self.api.download('phone',dict(root='pi',**old)):pass
        self.assertEqual((self.pi/'file.bin').read_bytes(),b'new')
    def test_upload(self):
        args=dict(root='usb2',path='',name='new')
        sha=self.api.upload('phone',args,io.BytesIO(self.payload),len(self.payload),lambda:None)
        self.assertEqual(sha,dict(bytes=len(self.payload),sha256=hashlib.sha256(self.payload).hexdigest()))
        with self.api.download('phone',dict(root='usb2',**self.item('new','usb2'))) as (fd,size):
            self.assertEqual(os.read(fd,size),self.payload)
        self.assertRaises(F.s.StoreError,self.api.upload,'phone',args,io.BytesIO(b''),0,lambda:None)
        self.assertEqual((self.usb/'new').read_bytes(),self.payload)
    def test_interrupted(self):
        for length in (4,-1,1<<36):
            self.assertRaises(Error,self.api.upload,'phone',dict(root='usb2',name='new'),io.BytesIO(b'a'),length,lambda:None)
        def revoked():raise Error('revoked')
        self.assertRaises(Error,self.api.upload,'phone',dict(root='usb2',name='new'),io.BytesIO(b'a'),1,revoked)
        self.assertFalse(list(self.usb.iterdir()))
    def test_no_replacement(self):
        with self.assertRaises(OSError):
            with F.atomic(self.api.open('phone'),'usb2',('d',)) as stream:
                stream.write(b'ab');(self.usb/'d').write_bytes(b'existing')
        self.assertEqual((self.usb/'d').read_bytes(),b'existing')
        self.assertEqual(len(list(self.usb.iterdir())),1)
    def test_hot_removal(self):
        with self.assertRaises(Error):
            with F.atomic(self.api.open('phone'),'usb2',('d',)) as stream:
                stream.write(b'new')
                self.map.pop('usb2')
        self.assertFalse(list(self.usb.iterdir()))
    def test_no_links(self):
        path=self.pi/'alias';path.symlink_to(self.pi/'file.bin')
        self.assertNotIn('alias',self.files())
        with self.assertRaises(F.s.StoreError):
            with self.api.download('phone',dict(root='pi',path='alias')):pass
        self.assertRaises(F.s.StoreError,F.parts,'../x')
        self.assertRaises(F.s.StoreError,F.parts,'a/../b')
        self.assertRaises(F.s.StoreError,F.parts,'/etc/name')
    def test_zip_unzip(self):
        (self.pi/'empty').touch()
        self.act('zip',[self.item(),self.item('empty')],name='out.zip')
        (self.pi/'unzip').mkdir()
        self.act('unzip',[self.item('out.zip','usb2')],root='usb2',dest='pi',folder='unzip')
        self.assertEqual((self.pi/'unzip/file.bin').read_bytes(),self.payload)
        self.assertEqual((self.pi/'unzip/empty').read_bytes(),b'')
        self.assertEqual(self.jobs.task.done,len(self.payload))
    def archive(self,names):
        with zipfile.ZipFile(self.pi/'bad.zip','w') as z:
            for n in names:z.writestr(n,b'example data')
    def test_reject_alias_and_paths_in_zip(self):
        link=zipfile.ZipInfo('link');link.external_attr=(stat.S_IFLNK|0o777)<<16
        for names in [('z','x/../bad'),('a','A'),('prefix',link),('/bad',),('z','tmp/'),('foo','..')]:
            self.archive(names)
            self.assertRaises(Error,self.act,'unzip',[self.item('bad.zip')])
            self.assertFalse(list(self.usb.iterdir()))
    def test_zip_collision(self):
        (self.usb/'present').write_bytes(b'original')
        self.archive(['a','present'])
        self.assertRaises(Error,self.act,'unzip',[self.item('bad.zip')])
        self.assertFalse((self.usb/'a').exists())
        self.assertEqual((self.usb/'present').read_bytes(),b'original')
    def test_zip_crc(self):
        self.archive(['one'])
        p=self.pi/'bad.zip';p.write_bytes(p.read_bytes().replace(b'example data',b'changed data'))
        self.assertRaises(Error,self.act,'unzip',[self.item('bad.zip')])
        self.assertFalse(list(self.usb.iterdir()))
    def test_broken_zip(self):
        for payload in [b'',b'PK\x05\x06',b'A'*200000+b'PK\x05\x06'+bytes(21)]:
            (self.pi/'bad.zip').write_bytes(payload)
            self.assertRaises(Error,self.act,'unzip',[self.item('bad.zip')])
        self.assertFalse(list(self.usb.iterdir()))
    def test_files_without_remote(self):
        self.assertRaises(Error,self.api.open('phone')._remote,'Net')
        self.assertRaises(Error,self.act,'copy',dest='Net')
    def test_remote_receive_progress(self):
        disk=self.api.open('phone');disk.task=Work();disk.task.total=len(self.payload);disk.tracking=True
        def fake(args,**kw):
            for i in range(0,len(self.payload),65536):kw['output'](self.payload[i:i+65536])
        with patch.object(disk,'_run',side_effect=fake),patch.object(disk,'_confirm'):
            digest=disk._digest('Net',('remote',),(len(self.payload),),None)
        self.assertEqual(digest,hashlib.sha256(self.payload).digest())
        self.assertEqual(disk.task.done,len(self.payload))
        self.assertGreater(len(disk.task.history),1)
    def test_smb_credentials_not_forwarded_after_route_change(self):
        disk=F.Disk(('SMB','pistore:',{'RCLONE_CONFIG_PISTORE_TYPE':'smb','RCLONE_CONFIG_PISTORE_HOST':'192.168.23.2'}))
        with patch('pi3ui.field.camera._direct',return_value=False),patch.object(F.s.Store,'_run') as invoke:
            self.assertRaises(Error,disk._run,['lsjson'])
            invoke.assert_not_called()
    def test_server_staging_alias(self):
        d=F.Disk(('SMB','pistore:base/',{}))
        self.assertRaises(Error,d._mount,'Pi')
        def stage(self_db,*args):
            self.assertEqual(self_db._mount('Pi'),self.map['pi'])
            return b'fake-digest'
        with patch.object(F.s.Store,'_to_remote',stage):
            self.assertEqual(d._to_remote('Net',('a',),(1,),None,('b',)),b'fake-digest')
        self.assertRaises(Error,d._mount,'Pi')
    def test_preflight_space(self):
        with patch.object(F.Disk,'_space',side_effect=F.s.StoreError('no space')):
            self.assertRaises(Error,self.act,'move',confirm=True)
        self.assertFalse(list(self.usb.iterdir()))
        self.assertTrue((self.pi/'file.bin').exists())
    def test_file_filter(self):
        (self.pi/'åä').write_bytes(b'x')
        self.assertEqual(set(self.files(q='Å')),{'åä'})
    def test_background_cancel_and_pause(self):
        import threading
        store=Store(self.root/'db')
        self.jobs=Jobs(store)
        self.api=F.Files(self.jobs)
        wait=threading.Event();release=threading.Event()
        orig=F.Disk._digest
        def hold(d,*args):
            wait.set();release.wait(2);return orig(d,*args)
        def until(query):
            deadline=time.monotonic()+3
            while not query() and time.monotonic()<deadline:time.sleep(.02)
            self.assertTrue(query())
        try:
            with patch.object(F.Disk,'_digest',hold):
                jid=self.act('move',confirm=True)['job']
                self.assertTrue(wait.wait(2))
                self.assertRaises(Error,self.jobs.change,'other',jid,'cancel')
                self.jobs.change('phone',jid,'pause');release.set()
                until(lambda:self.jobs.read('phone')[0]['state']=='paused')
                self.jobs.change('phone',jid,'cancel')
                until(lambda:not self.jobs.active)
                self.assertEqual(self.jobs.read('phone')[0]['state'],'cancelled')
            self.assertFalse(list(self.usb.iterdir()))
            self.assertTrue((self.pi/'file.bin').exists())
            self.act()
            until(lambda:not self.jobs.active)
            self.assertEqual(self.jobs.read('phone')[0]['state'],'done')
            self.assertEqual((self.usb/'file.bin').read_bytes(),self.payload)
        finally:
            release.set()
            if not self.jobs.active:store.close()

if __name__=='__main__':unittest.main()
