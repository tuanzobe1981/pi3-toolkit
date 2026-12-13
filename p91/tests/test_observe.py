"""Exercise observer accounting with a simulated clock and fabricated data only."""
from pathlib import Path
import csv
import importlib.util
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('p90_observe',Path(__file__).resolve().parents[1]/'observe.py')
M=importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

class Observe(unittest.TestCase):
    def setUp(self):
        box=tempfile.TemporaryDirectory();self.addCleanup(box.cleanup)
        self.dir=Path(box.name)/'obs'
        self.now=0.
    def sleep(self,delta):
        self.assertGreater(delta,0);self.now+=delta
    def reading(self):
        after=self.now>0
        return dict(cpu=(self.now*4+100,self.now+22),ram_available_mib=450,temp_c=52.5,
               undervoltage=0,under_seen=0,core_mib=58,
               usb={('PRIVATE',5)} if not after else {('PRIVATE',6)},
               links={'local-cable','company-SSID'} if not after else {'company-SSID'},
               routes={'192.168.1.110'} if not after else {'10.0.0.1'},
               states={k:'active' for k in M.UNITS},epochs={k:'hidden-epoch' for k in M.UNITS},
               restarts={k:0 for k in M.UNITS})
    def simulate(self,seconds=11,reader=None):
        return M.run(seconds,self.dir,clock=lambda:self.now,sleep=self.sleep,sample=reader or self.reading)
    def result(self):
        return json.loads((self.dir/'summary.json').read_text())
    def test_half_hour(self):
        self.assertEqual(self.simulate(1800),0)
        out=self.result()
        self.assertEqual(out['elapsed_s'],1800.)
        self.assertEqual(out['samples'],361)
        self.assertEqual(out['metrics']['cpu_pct']['average'],75.)
        self.assertEqual(out['metrics']['cpu_pct']['samples'],360)
        self.assertTrue(out['thirty_minute_window'])
        self.assertEqual(out['video_latency_ms'],'NOT_MEASURED')
        self.assertEqual(out['concurrent_user_workload'],'NOT_VERIFIED')
        self.assertEqual(out['actual_phone_disconnects'],'NOT_MEASURED')
        self.assertEqual(out['events'],dict(usb_added=1,usb_removed=1,links_up=0,links_down=1,default_changed=1))
        data=''.join(p.read_text() for p in self.dir.iterdir())
        for private in ('PRIVATE','local-cable','company-SSID','192.168.1.110','10.0.0.1','hidden-epoch'):
            self.assertNotIn(private,data)
    def test_short_window(self):
        self.assertEqual(self.simulate(),0)
        self.assertFalse(self.result()['thirty_minute_window'])
        with (self.dir/'samples.csv').open() as f:
            self.assertEqual([float(row['elapsed_s']) for row in csv.DictReader(f)],[0.,5.,10.,11.])
    def test_deadline_gap(self):
        def slow():
            row=self.reading()
            if self.now==0:self.now+=13
            return row
        self.assertEqual(self.simulate(30,slow),3)
        self.assertLess(self.result()['samples'],7)
    def test_no_status(self):
        def absent():
            row=self.reading();row['states']['core']='unexpected-credentials'
            row['undervoltage']=None;row['usb']=None
            return row
        self.assertEqual(self.simulate(20,absent),3)
        out=self.result()
        self.assertEqual(out['services']['core']['last'],'unknown')
        self.assertEqual(out['metrics']['usb_count']['samples'],0)
        self.assertIsNone(out['metrics']['undervoltage']['average'])
        self.assertNotIn('unexpected-credentials',str(out))
    def test_restart(self):
        def changed():
            row=self.reading()
            if self.now>0:row['epochs']['core']='new-epoch'
            return row
        self.assertEqual(self.simulate(10,changed),3)
        self.assertEqual(self.result()['services']['core']['session_changes'],1)
    def test_stop(self):
        def interrupt():
            if self.now>=10:raise KeyboardInterrupt
            return self.reading()
        self.assertEqual(self.simulate(120,interrupt),2)
        self.assertEqual(self.result()['samples'],2)
        self.assertEqual(self.result()['status'],'STOP')
    def test_no_overwrite(self):
        self.simulate(5);old=self.result()
        self.assertRaises(ValueError,self.simulate)
        self.assertEqual(self.result(),old)
    def test_bad_output(self):
        self.dir.mkdir();self.dir.chmod(0o755)
        self.assertRaises(ValueError,self.simulate)
        self.assertRaises(ValueError,self.simulate,0)
    def test_systemd_parse(self):
        fake='Id=pi-connect.service\nActiveState=active\nMemoryCurrent=10485760\nInvocationID='+'a'*32+'\nNRestarts=5\n\nId=pi3ui.service\nActiveState=failed\nNRestarts=not-integer'
        with patch.object(M,'_cmd',return_value=fake):
            s,r,j,mem=M._services()
            self.assertEqual((s['core'],s['tft'],r['core'],j['core'],mem),('active','failed',5,'a'*32,10))
            self.assertIsNone(r['tft'])
    def test_supply(self):
        with patch.object(M.os,'access',return_value=True),patch.object(M,'_cmd',return_value='throttled=0x10000'):
            self.assertEqual(M._supply(),(0,1))
    def test_cpu(self):
        with patch.object(M,'_read',return_value='cpu  10 20 30 40 8 0 1 2\ncpu0 1 2'):
            self.assertEqual(M._cpu(),(111,48))

if __name__=='__main__':unittest.main()
