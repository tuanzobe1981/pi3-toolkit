"""File manager integration tests. Never use a real SD card or a network."""
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import files as mod


class FileTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.base=self.root/'storage';self.base.mkdir(mode=0o700)
        self.run_dir=self.root/'runtime';self.run_dir.mkdir(mode=0o700)
        self.state=self.run_dir/'files'
        self.source=self.base/'common'
        self.music=self.base/'music'
        self.delta=[]
        self.worker=mod.Files(self.base,self.run_dir,lambda:self.delta.append(1))
        self.addCleanup(self.worker.close)

    def result(self):
        lines=self.state.read_text().splitlines()
        self.assertTrue(2<=len(lines)<=5)
        self.assertEqual(self.state.stat().st_mode&0o777,0o600)
        self.assertEqual(lines[0].split()[0],'FM1')
        self.info=list(map(int,lines[0].split()[1:]))
        self.msg=lines[1]
        self.assertLessEqual(len(self.msg.encode()),90)
        self.rows=[s.split(' ',2) for s in lines[2:]]
        for token,size,name in self.rows:
            self.assertRegex(token,'^[0-9a-f]{16}$')
            self.assertGreaterEqual(int(size),0)
            self.assertLessEqual(len(name.encode()),240)
        return self.rows[0][0] if self.rows else ''

    def request(self,cmd):
        self.assertTrue(self.worker.command(cmd))
        deadline=time.monotonic()+3
        while self.worker.busy and time.monotonic()<deadline:time.sleep(.002)
        self.assertFalse(self.worker.busy)
        tok=self.result()
        self.assertEqual(self.info[3],0)
        return tok

    def add(self,name='my demo.mp3',data=b'hello'):
        (self.source/name).write_bytes(data)
        return self.request('fs list 0 0')

    def test_list_and_pages(self):
        for index,d in enumerate(mod.FOLDERS):
            self.assertEqual((self.base/d).stat().st_mode&0o777,0o700)
            self.request(f'fs list {index} 0')
            self.assertEqual(self.info,[index,0,0,0,0])
        for i in range(7):(self.source/f'Tệp số {i}.txt').touch()
        self.request('fs list 0 1')
        self.assertEqual([r[2] for r in self.rows],[f'Tệp số {i}.txt' for i in range(3,6)])
        tok=self.request('fs list 0 9999')
        self.assertEqual(self.info[:3],[0,2,7])
        self.request(f'fs delete {tok}')
        self.assertEqual(self.info[:3],[0,1,6])
        self.assertEqual(len(list(self.source.iterdir())),6)

    def test_no_special_files(self):
        (self.source/'dir').mkdir()
        (self.source/'symlink').symlink_to(self.root)
        (self.source/'.upload.mp3').touch();(self.source/'bad\nname').touch()
        os.mkfifo(self.source/'fifo')
        (self.source/'linked').touch()
        os.link(self.source/'linked',self.source/'other')
        self.add('Bản thảo mới.txt')
        self.assertEqual(self.info[2],1)
        self.assertEqual(self.rows[0][2],'Bản thảo mới.txt')

    def test_rename_copy_move_delete(self):
        data=b't'*int(mod.CHUNK*2+123)
        t=self.add('bài thử.MP3',data)
        t=self.request(f'fs rename {t} Cà phê buổi sáng')
        name='Cà phê buổi sáng.MP3'
        self.assertEqual(self.rows[0][2],name)
        with patch.object(mod,'available',return_value=len(data)+5):
            t=self.request(f'fs copy {t} 1')
        self.assertEqual((self.music/name).read_bytes(),data)
        self.assertNotEqual((self.music/name).stat().st_ino,(self.source/name).stat().st_ino)
        self.request(f'fs move {t} 3')
        self.assertEqual(self.info[:3],[0,0,0])
        self.assertFalse((self.source/name).exists())
        t=self.request('fs list 3 0')
        self.request('fs delete '+t)
        self.assertFalse((self.base/'pictures'/name).exists())
        self.assertTrue((self.music/name).exists())
        self.assertEqual(len(self.delta),4)

    def test_no_clobber(self):
        t=self.add()
        (self.music/'my demo.mp3').write_bytes(b'ORIGINAL')
        (self.source/'other.mp3').write_bytes(b'ORIGINAL')
        for op,arg in [('copy','1'),('move','1'),('rename','other')]:
            t=self.request(f'fs {op} {t} {arg}')
            self.assertIn('tồn tại',self.msg)
        self.assertEqual((self.music/'my demo.mp3').read_bytes(),b'ORIGINAL')
        self.assertEqual((self.source/'other.mp3').read_bytes(),b'ORIGINAL')
        self.assertFalse(self.delta)

    def test_bad_commands(self):
        t=self.add('safe.wav')
        for cmd in ['fs list 5 0','fs delete bad','fs copy * 4','fs delete '+'a'*16,
                    'fs rename TOKEN ../bad','fs rename TOKEN .hidden','fs rename TOKEN a/b',
                    'fs rename TOKEN x\ny','fs rename TOKEN '+('ê'*120),'fs move TOKEN 0']:
            t=self.request(cmd.replace('TOKEN',t))
            self.assertTrue(self.msg)
            self.assertEqual(self.info[-1],0)
        self.assertTrue((self.source/'safe.wav').exists())
        self.assertFalse(self.delta)

    def test_stale_or_late(self):
        t=self.add('draft.pdf')
        self.request('fs list 2 0')
        self.request(f'fs delete {t}')
        self.assertTrue((self.source/'draft.pdf').exists())
        t=self.request('fs list 0 0')
        (self.source/'draft.pdf').write_bytes(b'new contents')
        self.request(f'fs delete {t}')
        self.assertEqual((self.source/'draft.pdf').read_bytes(),b'new contents')
        self.assertFalse(self.delta)

    def test_source_substitution(self):
        t=self.add('x.wav')
        other=self.root/'elsewhere';other.write_bytes(b'original')
        (self.source/'x.wav').unlink()
        (self.source/'x.wav').symlink_to(other)
        self.request(f'fs delete {t}')
        self.assertTrue((self.source/'x.wav').is_symlink())
        self.assertEqual(other.read_bytes(),b'original')
        self.assertFalse(self.delta)

    def test_destination_substitution(self):
        t=self.add()
        self.music.rmdir()
        self.music.symlink_to(self.root)
        self.request(f'fs move {t} 1')
        self.assertFalse((self.root/'my demo.mp3').exists())
        self.assertTrue((self.source/'my demo.mp3').exists())
        self.assertFalse(self.delta)

    def test_mid_copy_changed_file(self):
        t=self.add('file.txt')
        def mutate(_):
            (self.source/'file.txt').write_bytes(b'new')
            return 10000
        with patch.object(mod,'available',side_effect=mutate):
            self.request(f'fs copy {t} 1')
        self.assertEqual(list(self.music.iterdir()),[])
        self.assertFalse(self.delta)

    def test_two_gib_reserved(self):
        self.assertEqual(mod.RESERVE,2*1024**3)
        t=self.add(data=b'x'*(mod.CHUNK+12))
        with patch.object(mod,'available',side_effect=[mod.CHUNK*2,mod.CHUNK*2,1]):
            self.request(f'fs copy {t} 1')
        self.assertIn('2 GiB',self.msg)
        self.assertEqual(list(self.music.iterdir()),[])
        self.assertFalse(self.delta)

    def test_busy_and_cancel(self):
        t=self.add(data=b'x'*(mod.CHUNK+12))
        started=threading.Event()
        def blocked(_):
            started.set()
            self.worker.cancel.wait(2)
            return mod.CHUNK*3
        with patch.object(mod,'available',side_effect=blocked):
            self.assertTrue(self.worker.command(f'fs copy {t} 1'))
            self.assertTrue(started.wait(1))
            self.result()
            self.assertEqual(self.info[3],1)
            self.assertFalse(self.worker.command(f'fs delete {t}'))
            self.worker.close()
        self.assertFalse(self.worker.busy)
        self.assertTrue((self.source/'my demo.mp3').exists())
        self.assertFalse(list(self.music.iterdir()))
        self.assertFalse(self.delta)
        self.assertFalse(self.worker.command('fs list 0 0'))


if __name__=='__main__':unittest.main()
