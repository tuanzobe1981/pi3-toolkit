"""Offline import and Windows export contract tests. No system calls to the PC."""
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
if __package__:
    from . import computer as pc
else:
    import computer as pc

FILE = 'PI-CHECK-20261212-164537-1FA2.json'
REPORT = dict(kind='PI-CHECK', schema=1, captured_at='2026-12-12T16:45:37+07:00',
              ref='1FA2', os='Windows 11', build=26100, bits=64, cpu_percent=38,
              logical_cpus=8, memory_free_mib=6144, memory_total_mib=8192,
              disk_free_mib=128*1024, disk_total_mib=256*1024, links_up=2)


class Report(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name).resolve()/'common'
        self.p.mkdir()
        self.report = self.p/FILE
        self.enterContext(patch.object(pc,'COMMON',self.p))

    def write(self, **change):
        self.report.write_text(json.dumps({**REPORT, **change}))

    def view(self, status, num=0, ask=0):
        i, result, rows = pc.describe(ask, self.p)
        self.assertEqual(result, status)
        self.assertEqual(i, num)
        self.assertEqual(len(rows), 6)
        for line in rows:
            self.assertLessEqual(len(line),38)
            self.assertLessEqual(len(line.encode()),92)
            self.assertTrue(line.isprintable())
        return rows

    def test_empty_and_filters(self):
        (self.p/'notes.json').write_text('private')
        (self.p/'PI-CHECK-FAKE.json').write_text('private')
        rows = self.view('warn')
        self.assertIn('Chạy Export-PiCheck trên Windows', rows)
        self.assertIn('Gửi PI-CHECK-*.json vào Chung', rows)

    def test_good_report(self):
        self.write()
        rows = self.view('ok', ask=222)
        self.assertIn('1/1 1FA2 · 12/12/26 16:45', rows[0])
        self.assertIn('Windows 11',rows[1])
        self.assertIn('38%',rows[2])
        self.assertIn('6,0/8,0 GiB',rows[3])
        self.assertIn('128,0/256,0 GiB',rows[4])
        self.assertIn('2 kết nối',rows[5])

    def test_full_os_build(self):
        self.write(os='Windows Server 2012 R2', build=123456)
        self.assertIn('123456', self.view('ok')[1])

    def test_newest_first(self):
        self.write()
        earlier = 'PI-CHECK-20261211-164537-1FA2.json'
        (self.p/earlier).write_text(json.dumps({**REPORT,'captured_at':'2026-12-11T16:45:37+07:00'}))
        self.assertIn('12/12/26', self.view('ok',ask=-1)[0])
        self.assertIn('11/12/26', self.view('ok',1,99)[0])

    def test_optional_and_limit_warnings(self):
        self.write(cpu_percent=None,disk_total_mib=None,disk_free_mib=None,links_up=None)
        self.assertIn('Chưa đo được', self.view('warn')[2])
        for key,value in (('links_up',0),('memory_free_mib',512),('disk_free_mib',256),('cpu_percent',95)):
            self.write(**{key:value})
            self.view('warn')

    def test_bad_schema_and_content(self):
        for key, value in (('schema',2),('schema',True),('bits',16),('build','23'),
                           ('captured_at','2026-11-46T17:15:49+05:00'), ('links_up',-1),
                           ('logical_cpus',1.5),('cpu_percent',101),('memory_free_mib',20000),
                           ('disk_total_mib',5),('disk_free_mib',None),('captured_at',None),
                           ('ref','ERROR'),('os','Windows 10\nPRIVATE'),('host','PRIVATE')):
            self.write(**{key:value})
            self.assertNotIn('PRIVATE',str(self.view('error')))

    def test_document_limits(self):
        for raw in (b'x'*17000, b'\xff', b'[', b'['*1024, b'[]',
                    b'{"kind":"x","kind":"y"}', b'{}'):
            self.report.write_bytes(raw)
            self.view('error')

    def test_refuse_special_or_linked_files(self):
        other = self.p.parent/'outside'
        other.write_text(json.dumps(REPORT))
        self.report.symlink_to(other)
        self.view('warn')
        self.report.unlink()
        os.mkfifo(self.report)
        self.view('warn')
        self.report.unlink()
        os.link(other,self.report)
        self.view('error')

    def test_confined_folder(self):
        self.write()
        self.assertEqual(pc.describe(0,self.p.parent)[1],'error')
        other = self.p.parent/'other'
        self.p.rename(other)
        self.p.symlink_to(other)
        self.view('error')

    def test_export_contract_only(self):
        # Static coverage. Run the two scripts on a Windows host for functional validation.
        directory = Path(__file__).resolve().parents[1]/'Windows'
        script = (directory/'Export-PiCheck.ps1').read_text(encoding='ascii')
        cmd = (directory/'Export-PiCheck.cmd').read_text(encoding='ascii')
        obj = script.split('$report = [ordered]@{',1)[1].split('}',1)[0]
        self.assertEqual(set(re.findall(r'(?m)^\s*([a-z_]+)\s*=',obj)),set(REPORT))
        self.assertIn('[System.IO.FileMode]::CreateNew', script)
        self.assertIn('Get-CimInstance', script)
        self.assertIn('%~dp0Export-PiCheck.ps1',cmd)
        self.assertNotRegex(script+cmd,r'(?i)bypass|invoke-webrequest|invoke-restmethod|-computername|-credential|runas|set-executionpolicy')


if __name__ == '__main__':
    unittest.main()
