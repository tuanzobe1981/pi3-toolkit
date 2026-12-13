"""No access to hardware. Every subprocess and ALSA identity is synthetic."""
import importlib.util
import contextlib
import io
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('speaker', Path(__file__).with_name('check-speaker.py'))
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class Speaker(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for p in (patch.object(s,'PROC',self.root),patch.object(s.subprocess,'run')):
            result = p.start()
            self.addCleanup(p.stop)
        self.run = result
        self.run.return_value = subprocess.CompletedProcess([],0,stderr=b'')
        self.out = io.StringIO()
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        for redirect in (contextlib.redirect_stdout,contextlib.redirect_stderr):
            stack.enter_context(redirect(self.out))
        self.card('Headphones','bcm2835 Headphones',0)
        self.card('vc4hdmi0','HDMI I2S',1)

    def card(self,name,kind,n):
        with (self.root/'cards').open('a') as f:
            f.write(f' {n} [{name:<15}]: audio - {kind}\n                       {kind}\n')
        d=self.root/f'card{n}'
        (d/'pcm0p').mkdir(parents=True)
        (d/'id').write_text(name+'\n')
        (d/'pcm0p'/'info').write_text(f'card: {n}\ndevice: 0\nstream: PLAYBACK\nid: {kind}\n')
        return d

    def test_listing(self):
        for n,name in enumerate(('voicehat','MAX98357A','AudioI2S','PCM5102'),2):
            self.card(name,name,n)
        self.card('USB','I2S',6)
        self.card('jack','VoiceHat',7)
        self.card('Unknown','Sound card',8)
        (self.card('AudioI2S2','I2S',9)/'usbid').touch()
        self.assertEqual(s.main([]),0)
        self.assertEqual(self.out.getvalue().splitlines(),
                         ['Headphones'])
        self.run.assert_not_called()

    def check(self,name):
        return s.main(['--card',name,'--device','0','--tone'])

    def test_block(self):
        for name in ('default','vc4hdmi0','NotFound','MAX98357A','Pi3Mic'):
            self.assertEqual(self.check(name),2)
        for args in (['--tone'],['--card','Headphones','--tone'],
                     ['--card','Headphones','--device','0'],
                     ['--card','0','--device','0','--tone']):
            with self.assertRaises(SystemExit):
                s.main(args)
        self.run.assert_not_called()

    def test_signal(self):
        self.assertEqual(self.check('Headphones'),0)
        args,kw=self.run.call_args
        cmd=args[0]
        for token in ('plughw:CARD=Headphones,DEV=0','48000','S16_LE','2'):
            self.assertIn(token,cmd)
        self.assertLess(kw['timeout'],10)
        samples=list(struct.iter_unpack('<hh',kw['input']))
        self.assertLess(len(samples),48000)
        self.assertTrue(all(l==r for l,r in samples))
        self.assertTrue(0<max(abs(l) for l,r in samples)<2**15*.026)
        self.assertTrue(all(not l for l,r in samples[:4800]+samples[-4800:]))
        first,second=samples[4800:20800],samples[25600:41600]
        for part in (first,second):
            self.assertEqual(part[0],(0,0))
            self.assertEqual(part[-1],(0,0))
        zeros=lambda part: sum(a[0]<0<=b[0] for a,b in zip(part,part[1:]))
        self.assertLess(zeros(first),zeros(second))

    def test_reject_wrong_model_or_usb(self):
        p = self.root/'card0'
        (p/'usbid').touch()
        self.assertEqual(s.candidates(),[])
        (p/'usbid').unlink()
        (self.root/'cards').write_text(' 0 [Headphones]: fake\n')
        (p/'pcm0p/info').write_text('card: 0\ndevice: 0\nstream: PLAYBACK\nid: fake\n')
        self.assertEqual(s.candidates(),[])

    def test_errors(self):
        self.run.return_value=subprocess.CompletedProcess([],1,stderr=b'Device or resource busy')
        self.assertEqual(self.check('Headphones'),1)
        self.run.side_effect=subprocess.TimeoutExpired('fake',6)
        self.assertEqual(self.check('Headphones'),1)


if __name__=='__main__':
    unittest.main()
