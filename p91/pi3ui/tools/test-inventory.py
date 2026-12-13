"""Offline tests in isolated directories using synthetic records."""
import contextlib
import csv
import importlib.util
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('inventory', Path(__file__).with_name('import-inventory.py'))
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)
ROW = ['02-a1-B2-00-01-c3', 'Tên máy', 'Máy tính', 'Hãng', 'Hệ điều hành', 'SSH 22, HTTP 80', '2024-02-29 12:00']


def data(*rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(d.HEADER)
    w.writerows(rows)
    return buf.getvalue().encode()


class Parse(unittest.TestCase):
    def test_formats(self):
        for value in ['02-a1-B2-00-01-c3', '02:a1:b2:00:01:c3', '02a1b20001c3', '02a1.b200.01c3']:
            self.assertEqual(d.mac(value), '02:A1:B2:00:01:C3')
        for value in ['FF:FF:FF:FF:FF:FF','00:00:00:00:00:00','01000000000a','02:04-00:00:ab:80','02:00:00:00:00:zz','']:
            with self.assertRaises(d.Invalid):
                d.mac(value)

    def test_roundtrip(self):
        raw = data([ROW[0], '  Te\u0302n máy   ',ROW[2], '', 'UNKNOWN', ROW[5], ROW[6]])
        out = d.render(b'\xef\xbb\xbf' + raw)
        self.assertEqual(out.decode(), '02:A1:B2:00:01:C3\tTên máy\tMáy tính\t\t\tSSH 22, HTTP 80\t2024-02-29 12:00\n')

    def test_duplicates(self):
        with self.assertRaises(d.Invalid):
            d.render(data(ROW, ['02a1.b200.01c3']+ROW[1:]))

    def test_controls(self):
        for ch in ['\n','\r','\x00','\t','\x7f','\x81','\u202e','\u2028']:
            with self.assertRaises(d.Invalid):
                d.render(data([ROW[0],ch+'X']+ROW[2:]))

    def test_dates(self):
        for date in ['2023-02-29 12:00','2024-02-29 24:00','2024-02-29 02:60','2024-1-31 14:00','']:
            with self.assertRaises(d.Invalid):
                d.render(data(ROW[:-1]+[date]))

    def test_byte_limits(self):
        row = [ROW[0]]+['a'*n for n in d.LIMITS[1:-1]]+[ROW[-1]]
        self.assertEqual(len(d.render(data(row))),419)
        for i in range(1,6):
            bad = row.copy()
            bad[i] += 'ệ'
            with self.assertRaises(d.Invalid):
                d.render(data(bad))

    def test_count(self):
        rows = [[f'02000000{i:04x}']+ROW[1:] for i in range(257)]
        self.assertEqual(d.render(data(*rows[:-1])).count(b'\n'),256)
        with self.assertRaises(d.Invalid):
            d.render(data(*rows))

    def test_bad_csv(self):
        for raw in [data(), b'', b'\xff', data(ROW[1:]),data(ROW+['x']),data()+b'"open', b'A' * (d.MAX_BYTES+1)]:
            with self.assertRaises(d.Invalid):
                d.render(raw)


class SafeWrite(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.file = base / 'list.csv'
        self.file.write_bytes(data(ROW))
        self.tsv = d.render(self.file.read_bytes())
        self.pin = d.sha(self.tsv)
        self.out = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(patch.multiple(d, TARGET=base/'inventory.tsv', BACKUPS=base/'backup',
                                       OWNER=(os.geteuid(),os.getegid())))
        self.check = self.enterContext(patch.object(d, 'check_pi'))
        self.enterContext(patch.object(d, 'check_dir'))
        d.BACKUPS.mkdir()

    def test_default_plan(self):
        d.main([str(self.file)])
        d.main(['plan', str(self.file)])
        self.check.assert_not_called()
        self.assertIn(self.pin,self.out.getvalue())
        self.assertNotIn(ROW[1],self.out.getvalue())
        self.assertFalse(d.TARGET.exists())

    def test_example(self):
        lines=d.render(Path(__file__).with_name('inventory-example.csv').read_bytes()).decode().splitlines()
        self.assertEqual(len(lines),5)
        for raw,kind,token in zip(lines[2:],('Camera IP','Máy in','Máy chấm công'),('CAM 1','IPP 631','CHAMCONG 5001')):
            row=raw.split('\t')
            self.assertEqual(row[2],kind)
            self.assertIn(token,row[5].split(', '))

    def test_pin_and_identity(self):
        with self.assertRaises(d.Invalid):
            d.apply(self.tsv,'a'*64)
        self.check.side_effect=d.Invalid('wrong board')
        with self.assertRaises(d.Invalid):
            d.apply(self.tsv,self.pin)
        self.assertFalse(d.TARGET.exists())

    def test_backup_and_repeat(self):
        d.main(['apply', str(self.file), '--sha256', self.pin])
        self.assertEqual(d.TARGET.stat().st_mode & 0o777,0o600)
        self.assertEqual(d.current(),self.tsv)
        d.apply(self.tsv,self.pin)
        self.assertEqual(list(d.BACKUPS.iterdir()),[])
        changed=self.tsv.replace(b'SSH',b'Example')
        d.apply(changed,d.sha(changed))
        self.assertEqual(d.current(),changed)
        backup,=d.BACKUPS.iterdir()
        self.assertEqual(d.read_file(backup,True),self.tsv)

    def test_links(self):
        d.TARGET.symlink_to(self.file)
        with self.assertRaises(d.Invalid):
            d.apply(self.tsv,self.pin)
        d.TARGET.unlink()
        os.link(self.file,d.TARGET)
        with self.assertRaises(d.Invalid):
            d.apply(self.tsv,self.pin)
        self.assertEqual(self.file.read_bytes(),data(ROW))

    def test_unexpected_mode(self):
        d.TARGET.write_bytes(b'old')
        d.TARGET.chmod(0o644)
        with self.assertRaises(d.Invalid):
            d.apply(self.tsv,self.pin)

    def test_failed_replace(self):
        d.apply(self.tsv,self.pin)
        changed=self.tsv.replace(b'SSH',b'Example')
        with patch.object(d.os,'replace',side_effect=OSError()),self.assertRaises(OSError):
            d.apply(changed,d.sha(changed))
        self.assertEqual(d.current(),self.tsv)
        self.assertEqual(list(d.TARGET.parent.glob('.inventory-*')),[])


if __name__=='__main__':
    unittest.main()
