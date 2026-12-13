"""Read packaged archives in temporary space. Simulate every install and printer operation."""
import contextlib, hashlib, importlib.util, io, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('vn', Path(__file__).with_name('canon-vn.py'))
d=importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)
class Canon(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len({m['model'] for m in d.MODELS}),48)
        self.assertEqual(sum(m['priority']==1 for m in d.MODELS),24)
        for v in d.MODELS:
            self.assertTrue(d.matches('Canon '+v['model'],v['model']))
    def test_suffix(self):
        for label,m in [('LBP2900B','LBP2900'),('LBP6030w','LBP6030'),('G3010','MF3010'),
                        ('iR 3300','LBP3300'),('BJC-3000','LBP3000'),('LBP3300','iR3300'),
                        ('G30100','G3010'),('LBP 2900','LBP2900B'),('MF3010AE','MF3010')]:
            self.assertFalse(d.matches('Canon '+label,m))
    def test_family(self):
        for label,m in [('Canon LBP-2900','LBP2900'),('Canon imageRUNNER 2425','iR2425'),
                        ('Canon PIXMA G3010','G3010'),('CANON MF 244dw','MF244dw')]:
            self.assertTrue(d.matches(label,m))
        self.assertFalse(d.matches('Other LBP2900','LBP2900'))
    def test_reject_unavailable(self):
        for text in ('','raw Raw queue','id Epson 2900'):
            with self.assertRaises(d.base.Refused):d.inventory(text)
    def test_archive_content(self):
        self.assertEqual(len(d.manifest(False)),1)
        self.assertEqual(len(d.manifest(True)),2)
        for p in d.manifest(True):
            with tempfile.TemporaryDirectory() as tmp:
                f=d.stage(p,Path(tmp))
                unpack=Path(tmp)/'unpack'
                d.command('/usr/bin/dpkg-deb','-x',f,str(unpack))
                files={'/'+str(x.relative_to(unpack)):hashlib.sha256(x.read_bytes()).hexdigest()
                       for x in unpack.rglob('*') if x.is_file()}
                self.assertEqual(files,p['verify'])
                binary=unpack/str(d.FILTER if p['name']=='pi3-capt-filter' else d.BJNP).lstrip('/')
                data=binary.read_bytes()
                self.assertEqual(data[:6],b'\x7fELF\x01\x01')
                self.assertEqual(data[18:20],b'\x28\0')
                self.assertEqual(int.from_bytes(data[36:40],'little')&0x600,0x400)
                if p['name']=='pi3-capt-filter':
                    ppds=list(unpack.rglob('*.ppd'))
                    self.assertEqual(len(ppds),2)
                    lines=[]
                    for ppd in ppds:
                        txt=ppd.read_text()
                        self.assertIn('1 rastertopi3capt"',txt)
                        label=next(x for x in txt.splitlines() if x.startswith('*NickName:'))
                        lines.append(ppd.name+' '+label)
                    inv=d.inventory('\n'.join(lines))
                    self.assertEqual({m for m,v in inv.items() if v},d.TWO|d.THREE)
    def test_reject_digest_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=dict(d.manifest(False)[0],sha256='a'*64)
            with self.assertRaises(d.base.Refused):d.stage(p,Path(tmp))
    def test_simulated_installs(self):
        desired={'pi3-capt-filter':'0.1.4.1-1pi3'}
        d.validate_simulation('Inst pi3-capt-filter (0.1.4.1-1pi3 local-deb [armhf])\nConf pi3-capt-filter (0.1.4.1-1pi3)',desired)
        for text in ['Inst other (1)','Remv cups','Purg cups','Inst pi3-capt-filter [1] (2)',
                     'Inst pi3-capt-filter (0.1.4.1-1pi3)\nConf other (1)','Inst pi3-capt-filter (0.1.4.1-1pi3)\nInst cups (4)']:
            with self.assertRaises(d.base.Refused):d.validate_simulation(text,desired)
    def test_pinned_machine(self):
        with patch.object(d.base,'target',side_effect=d.base.Refused('wrong')),patch.object(d,'command') as cmd:
            with self.assertRaises(d.base.Refused):d.install(True,True)
            cmd.assert_not_called()
    def test_busy_jobs(self):
        with patch.object(d.base,'target'),patch.object(d.base,'guard'),patch.object(d.base,'run',return_value='active'),patch.object(d,'command',return_value='job-1') as cmd:
            with self.assertRaises(d.base.Refused):d.install(True,True)
            self.assertEqual(len(cmd.call_args_list),1)
    def test_plan_and_apply(self):
        p=d.manifest(False)[0]
        real=d.command
        for apply in (False,True):
            events=[]
            def mock(*a):
                if a[0].endswith('/dpkg-deb'):return real(*a)
                events.append(a)
                if a[0].endswith('/lpstat'):return ''
                if a[0].endswith('/apt-get'):
                    assert '-s' in a and '--no-download' in a
                    return 'Inst '+p['name']+' ('+p['version']+' local-deb)'
                self.assertEqual(a[:2],('/usr/bin/dpkg','--install'))
                return ''
            with patch.object(d.base,'target'),patch.object(d.base,'guard'),patch.object(d.base,'run',return_value='active'),patch.object(d,'command',side_effect=mock),patch.object(d,'report') as report,patch.object(d,'installed',return_value=False),patch.object(d.os.path,'lexists',return_value=False),contextlib.redirect_stdout(io.StringIO()):
                d.install(apply,False)
                self.assertEqual(len(events),3 if apply else 2)
                self.assertEqual(report.called,apply)
    def test_no_replacement(self):
        info=d.manifest(False)[0]
        with patch.object(d,'status',return_value=['ii ','9.8','armhf']):
            with self.assertRaises(d.base.Refused):d.installed(info)
        with patch.object(d,'status',return_value=['ii ',info['version'],'armhf']):
            self.assertTrue(d.installed(info))
if __name__=='__main__':unittest.main()
