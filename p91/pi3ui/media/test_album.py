"""Album tests using only temporary directories and generated pixel patterns."""
import os
from pathlib import Path
import stat
import tempfile
from unittest.mock import patch
import unittest
from PIL import Image
import album


def pixel(raw,x=240,y=160):
    start = 2*(480*y+x)
    return int.from_bytes(raw[start:start+2],'little')


def pic(path,color='red',dims=(100,100),**kw):
    Image.new('RGB',dims,color).save(path,**kw)
    return path


class Gallery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.run=self.root/'run'
        self.base=self.root/'media'
        self.common=self.base/'common'
        self.pictures=self.base/'pictures'
        self.wall=self.base/album.WALL
        self.img=self.run/'image'
        for path in (self.run,self.base,self.common,self.pictures):
            path.mkdir(mode=0o700)
        self.ui=album.Album(self.base,self.run)

    def cmd(self,line,status='ok',index=0):
        self.assertIsNone(self.ui.command(line))
        path=self.run/'photo'
        self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
        header,*lines=path.read_text().splitlines()
        self.assertEqual(len(lines),6)
        self.assertTrue(all(len(s.encode())<=90 for s in lines))
        self.assertRegex(header,rf'^F6 [0-9]+ photo {status} {index}$')
        if status=='ok':
            self.assertEqual(self.img.stat().st_size,307200)
            self.assertEqual(stat.S_IMODE(self.img.stat().st_mode),0o600)
        else:
            self.assertFalse(self.img.exists())
        return lines

    def test_rgb565_preview_and_cover(self):
        source=pic(self.common/'red.png')
        original=source.read_bytes()
        lines=self.cmd('photo 0')
        self.assertEqual(lines,['Ảnh 1 / 1','red.png','100 × 100','Chung','Xem ảnh','1'])
        self.assertEqual(pixel(self.img.read_bytes()),0xf800)
        self.assertNotEqual(pixel(self.img.read_bytes(),0,0),0xf800)
        self.cmd('wall 0')
        self.assertEqual(self.wall.read_bytes(),b'\x00\xf8'*(480*320))
        self.assertEqual(stat.S_IMODE(self.wall.stat().st_mode),0o600)
        self.ui.command('photo-close')
        self.assertFalse(self.img.exists())
        self.assertFalse((self.run/'photo').exists())
        self.assertTrue(self.wall.is_file())
        self.assertEqual(source.read_bytes(),original)

    def test_formats_and_colors(self):
        for suffix,options in [('jpeg',{}),('JPG',{}),('png',{}),('webp',{}),('webp',{'lossless':True})]:
            f=pic(self.pictures/('Tết.'+suffix),'blue',**options)
            self.assertEqual(self.cmd('photo 0')[3],'Hình ảnh')
            self.assertGreaterEqual(pixel(self.img.read_bytes())&31,30)
            f.unlink()

    def test_exif(self):
        meta=Image.Exif()
        meta[274]=6
        frame=Image.new('RGB',(120,60),'blue')
        frame.paste('red',(0,0,60,60))
        frame.save(self.common/'rotate.jpg',exif=meta,quality=98)
        self.assertEqual(self.cmd('photo 0')[2],'60 × 120')
        p=self.img.read_bytes()
        self.assertGreater(pixel(p,240,60)>>11,28)
        self.assertGreater(pixel(p,240,260)&31,28)

    def test_clamp_and_top_hundred(self):
        for i in range(102):
            f=pic((self.common if i%2 else self.pictures)/f'pic-{i}.png')
            os.utime(f,(1700000000+i,)*2)
        first=self.cmd('photo 0')
        self.assertEqual(first[1],'pic-101.png')
        self.assertEqual(first[5],'100')
        self.assertEqual(self.cmd('photo 100',index=99)[1],'pic-2.png')

    def test_empty_reset(self):
        self.wall.write_bytes(bytes(307200))
        self.cmd('wall-reset','warn')
        self.assertFalse(self.wall.exists())

    def test_reset_at_current_index(self):
        pic(self.common/'alpha.jpg')
        pic(self.common/'bravo.png')
        self.cmd('photo 1',index=1)
        self.cmd('wall 1',index=1)
        self.assertTrue(self.wall.exists())
        self.cmd('wall-reset',index=1)
        self.assertFalse(self.wall.exists())

    def test_bad_data_and_size(self):
        target=self.pictures/'broken.png'
        target.write_bytes(b'broken image')
        self.cmd('photo 0','error')
        with target.open('wb') as f:
            f.truncate(24*1024**2+1)
        with patch.object(album.Image,'open') as decoder:
            self.cmd('photo 0','error')
            decoder.assert_not_called()
        pic(target)
        with patch.object(album,'MAX_PIXELS',9999):
            self.cmd('photo 0','error')
        with patch.object(album.Image,'MAX_IMAGE_PIXELS',40):
            self.cmd('photo 0','error')
        target.write_bytes(target.read_bytes()[:-16])
        self.cmd('photo 0','error')

    def test_webp_dimensions_before_decode(self):
        target=pic(self.pictures/'image.webp')
        d=bytearray(target.read_bytes())
        self.assertEqual(d[12:16],b'VP8 ')
        d[26:30]=b'\xff\x3f\xff\x3f'
        target.write_bytes(d)
        with patch.object(album.Image,'open') as decode:
            self.cmd('photo 0','error')
            decode.assert_not_called()

    def test_only_regular_files_top_level(self):
        external=pic(self.root/'outside.png')
        (self.common/'link.png').symlink_to(external)
        os.link(external,self.pictures/'hard.png')
        os.mkfifo(self.pictures/'pipe.png')
        (self.common/'internal').mkdir()
        pic(self.common/'internal'/'nested.png')
        pic(self.common/'.hidden.jpg')
        pic(self.base/'outside.webp')
        self.cmd('photo 0','warn')
        self.ui.command('photo-close')
        self.assertTrue(external.exists())

    def test_no_symlink_directory_or_wallpaper(self):
        self.pictures.rmdir()
        self.pictures.symlink_to(self.root)
        external=pic(self.root/'external.jpg')
        self.cmd('photo 0','warn')
        self.wall.symlink_to(external)
        original=external.read_bytes()
        self.cmd('wall-reset','error')
        pic(self.common/'real.png')
        self.cmd('photo 0')
        self.cmd('wall 0','error')
        self.assertEqual(external.read_bytes(),original)
        self.wall.unlink()
        self.wall.mkdir()
        self.cmd('wall-reset','error')
        self.assertTrue(self.wall.is_dir())

    def test_requires_seen_current_file(self):
        f=pic(self.common/'test.png')
        self.cmd('wall 0','error')
        self.cmd('photo 0')
        self.cmd('wall 0')
        old=self.wall.read_bytes()
        other=pic(self.common/'new.png','blue')
        os.replace(other,f)
        self.cmd('wall 0','error')
        self.assertEqual(self.wall.read_bytes(),old)

    def test_order_change_requires_reselection(self):
        f=pic(self.common/'first.jpg')
        os.utime(f,(1234,1234))
        self.cmd('photo 0')
        pic(self.pictures/'second.jpg')
        self.cmd('wall 0','error')
        self.assertFalse(self.wall.exists())

    def test_race_during_wallpaper_generation(self):
        target=pic(self.common/'race.png')
        self.cmd('photo 0')
        original=album._decode
        def exchange(*args):
            layout=original(*args)
            target.unlink()
            pic(target,'green')
            return layout
        with patch.object(album,'_decode',side_effect=exchange):
            self.cmd('wall 0','error')
        self.assertFalse(self.wall.exists())

    def test_unknown_commands_no_effect(self):
        for cmd in ('wall-reset ','photo ../1','photo -1','wall 0\n','photo 9999999',''):
            self.ui.command(cmd)
        self.assertEqual(list(self.run.iterdir()),[])


if __name__=='__main__':
    unittest.main()
