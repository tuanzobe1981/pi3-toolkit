"""Only local fixtures. Never run apt, smbd or rclone in these tests."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

spec=importlib.util.spec_from_file_location('deps',Path(__file__).with_name('share-deps.py'))
d=importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


def file(path,data=b'fixture'):
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_bytes(data)
    path.chmod(0o755)


def archive(names):
    raw=io.BytesIO()
    with tarfile.open(mode='w',fileobj=raw) as stream:
        for name in names:
            entry=tarfile.TarInfo(name)
            if isinstance(names[name],str):
                entry.type=tarfile.SYMTYPE
                entry.linkname=names[name]
                stream.addfile(entry)
            else:
                entry.size=len(names[name])
                stream.addfile(entry,io.BytesIO(names[name]))
    raw.seek(0)
    return raw


class Verify(unittest.TestCase):
    def stub(self,obj,key,value):
        p=patch.object(obj,key,value)
        p.start()
        self.addCleanup(p.stop)

    def setUp(self):
        out=contextlib.redirect_stdout(io.StringIO())
        out.__enter__()
        self.addCleanup(out.__exit__,None,None,None)
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.stub(d,'ROOT',self.root/'bundle')
        self.stub(d.v,'OWNER',os.geteuid())
        self.stub(d.v,'directory',lambda p:d.require(p.is_dir() and self.root in p.parents,'not staged'))
        self.stub(d.subprocess,'run',Mock(side_effect=AssertionError('live command attempted')))
        self.stub(d,'verified',Mock(return_value='ui1'))
        self.stub(d,'run',Mock(side_effect=AssertionError('unexpected utility')))
        self.elf=b'\x7fELF\x01\x01\x01'+b'\0'*11+b'\x28\0'+b'\0'*32

    def test_no_packages_when_available(self):
        self.stub(d,'inspect',Mock(return_value=('system','system')))
        for command in ('plan','apply'):
            self.assertEqual(d.update(command,'a','b'),0)
        self.assertFalse(d.ROOT.exists())

    def test_plan_never_stages(self):
        self.stub(d,'inspect',Mock(return_value=('missing','missing')))
        self.assertEqual(d.update('plan','a','b'),3)
        self.assertFalse(d.ROOT.exists())

    def test_isolated_apt_plan(self):
        self.stub(d,'run',Mock(return_value='Inst rclone (1.63.0-1 Debian:stable [armhf])\n'))
        self.assertEqual(d.packages(True),{'rclone':'1.63.0-1'})
        self.assertIn('-s',d.run.call_args.args[0])
        self.assertIn('--no-upgrade',d.run.call_args.args[0])
        for text in ('Inst rclone [1] (2 repo [armhf])','Remv core','Inst rclone (2 repo [amd64])'):
            d.run.return_value=text
            with self.assertRaises(d.Refused):
                d.packages(True)

    def test_authenticated_download_only(self):
        folder=self.root/'apt'
        path=folder/'a.deb'
        checked=self.root/'verified.deb'
        file(path)
        self.stub(d,'run',Mock(side_effect=['SHA256: '+d.v.digest(b'fixture'), '']))
        self.assertEqual(d.download(folder,'rclone','1',checked),checked)
        self.assertEqual(checked.read_bytes(),path.read_bytes())
        self.assertEqual(d.run.call_args.args[0][-2:],['download','rclone=1'])
        self.assertEqual(d.run.call_args.kwargs['account'],'_apt')
        self.stub(d,'run',Mock(side_effect=['SHA256: '+'0'*64, '']))
        with self.assertRaises(d.Refused):
            d.download(folder,'rclone','1',self.root/'wrong.deb')

    def test_filter_archive(self):
        name=d.LIB+'/samba/private.so.2'
        dest=d.ROOT
        d.unpack(archive({'./'+name:self.elf,d.SERVER[0]:self.elf,
                          'etc/samba/smb.conf':b'bad','usr/lib/systemd/system/smbd.service':b'bad',
                          '../other':b'bad',d.CLIENT:self.elf}),dest,False)
        self.assertEqual((dest/name).read_bytes(),self.elf)
        self.assertEqual((dest/d.SERVER[0]).stat().st_mode&0o777,0o755)
        self.assertEqual(len([p for p in dest.rglob('*') if p.is_file()]),2)
        for member in ({d.LIB+'/../evil.so':self.elf},{d.LIB+'/a.so':'/tmp/root'},
                       {d.SERVER[1]:b'not elf'}):
            with self.assertRaises(d.Refused):
                d.unpack(archive(member),dest,False)

    def test_help_only(self):
        for rel in (d.CLIENT,*d.SERVER):
            file(d.ROOT/rel)
        (d.ROOT/d.LIB/'samba').mkdir(parents=True)
        self.stub(d,'run',Mock(side_effect=['--smb-host --smb-user','Version 4.22','Version 4.22','']))
        self.assertTrue(d.usable(d.ROOT,True))
        self.assertTrue(d.usable(d.ROOT,False))
        commands=[call.args[0][1:] for call in d.run.call_args_list]
        self.assertEqual(commands,[['help','backend','smb'],['--version'],['--version'],['-h']])

    def test_additive_bundle(self):
        def stage(folder,client):
            for name in (d.CLIENT,) if client else d.SERVER:
                file(folder/name)
        self.stub(d,'stage',stage)
        self.stub(d,'inspect',Mock(side_effect=[('missing','missing'),('private','private')]))
        self.assertEqual(d.update('apply','a','b'),3)
        for name in (d.CLIENT,*d.SERVER):
            self.assertTrue((d.ROOT/name).is_file())

    def test_no_replace_and_no_changes_after_pin_mismatch(self):
        self.stub(d,'inspect',Mock(return_value=('missing','missing')))
        self.stub(d,'stage',Mock(side_effect=lambda folder,client:file(folder/d.CLIENT)))
        file(d.ROOT/'other')
        self.assertEqual(d.update('apply','a','b'),3)
        self.assertFalse(d.stage.called)
        self.assertTrue((d.ROOT/'other').is_file())
        (d.ROOT/'other').unlink()
        d.ROOT.rmdir()
        self.stub(d,'inspect',Mock(return_value=('missing','system')))
        self.stub(d,'verified',Mock(side_effect=['id1','id2']))
        with self.assertRaises(d.Refused):
            d.update('apply','a','b')
        self.assertFalse(d.ROOT.exists())


if __name__=='__main__':
    unittest.main()
