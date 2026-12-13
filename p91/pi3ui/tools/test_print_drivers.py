"""No live system, package manager or printer queries in these tests."""
from contextlib import redirect_stdout
import importlib.util
import io
from pathlib import Path
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('drivers', Path(__file__).with_name('print-drivers.py'))
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


class Cache(dict):
    broken_count = 0
    dpkg_journal_dirty = False
    required_download = 100
    required_space = 200

    def __init__(self):
        self.commit = Mock(return_value=True)
        for name in d.CORE + d.DRIVERS + d.PPDS:
            c = Obj(version='1.2', architecture='armhf', origins=[Obj(trusted=True, origin='Raspbian')],
                    _cand=Obj(file_list=[(Obj(codename='trixie'), 0)]))
            self[name] = Obj(name=name, marked_install=True, is_installed=False, marked_delete=False,
                             candidate=c, mark_install=Mock())

    def get_changes(self):
        return [p for p in self.values() if p.mark_install.called]

    def simulation(self):
        return '\n'.join('Inst ' + name + ' (1.2 Raspbian:stable [armhf])' for name in d.select(self))


class TestDrivers(unittest.TestCase):
    def setUp(self):
        ctx = redirect_stdout(io.StringIO())
        ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        self.c = Cache()
        patches = patch.object(d, 'run', return_value=self.c.simulation())
        self.run_cmd = patches.start()
        self.addCleanup(patches.stop)

    def test_plan(self):
        d.prepare(self.c, False)
        argv = self.run_cmd.call_args.args
        for x in ('-s', '--no-upgrade', '--no-remove', '--no-install-recommends', 'printer-driver-gutenprint'):
            self.assertIn(x, argv)
        self.assertNotIn('cups-browsed', argv)
        self.c.commit.assert_not_called()

    def test_commit_only_signed(self):
        d.prepare(self.c, True)
        self.c.commit.assert_called_once_with(allow_unauthenticated=False)

    def test_wrong_target(self):
        with patch.object(d.os, 'geteuid', return_value=0), patch.object(Path, 'read_text', return_value='other'):
            with self.assertRaises(d.Refused):
                d.transaction(True)
        self.run_cmd.assert_not_called()

    def test_conflicts(self):
        for result in (None, 'Remv cups', 'Inst cups [0.1] (1.2 stable [armhf])', 'Inst cups (1.3 stable [armhf])'):
            self.run_cmd.return_value = result
            with self.assertRaises(d.Refused):
                d.prepare(self.c, True)
        self.c.commit.assert_not_called()

    def test_unavailable(self):
        del self.c[d.PPDS[0]], self.c[d.DRIVERS[1]]
        self.assertIn(d.PPDS[1], d.select(self.c))
        self.c['foomatic-db'] = Obj(is_installed=True)
        self.assertNotIn(d.PPDS[1], d.select(self.c))
        del self.c['cups']
        with self.assertRaises(d.Refused):
            d.select(self.c)

    def test_existing(self):
        for p in self.c.values():
            p.is_installed = True
        d.prepare(self.c, True)
        self.run_cmd.assert_not_called()
        self.c.commit.assert_not_called()

    def test_dependency_filters(self):
        for name in ('linux-image-v7', 'cups-browsed', 'raspi-firmware', 'network-manager'):
            p = Cache()['cups']
            p.name = name
            with self.assertRaises(d.Refused):
                d.validate(p)
        for field in ('marked_delete', 'is_installed'):
            p = Cache()['cups']
            setattr(p, field, True)
            with self.assertRaises(d.Refused):
                d.validate(p)

    def test_signatures(self):
        p = self.c['cups']
        v = p.candidate
        for obj, key, val in [(v, 'architecture', 'amd64'), (v.origins[0], 'trusted', False),
                              (v.origins[0], 'origin', 'other'), (v._cand.file_list[0][0], 'codename', 'sid')]:
            with patch.object(obj, key, val), self.assertRaises(d.Refused):
                d.prepare(self.c, True)
        self.c.commit.assert_not_called()

    def test_no_sharing(self):
        d.local_only('Listen localhost:631\nListen /run/cups/cups.sock\nBrowsing No', 'interface = loopback')
        for line in ('Listen 0.0.0.0:631', 'Port 631', 'Browsing Yes', 'DefaultShared On'):
            with self.assertRaises(d.Refused):
                d.local_only(line, '')
        with self.assertRaises(d.Refused):
            d.local_only('', 'interface = all')

    def test_verify(self):
        self.run_cmd.side_effect = lambda *a, **kw: ('installed 1.0' if a[0] == 'dpkg-query' else
                'm Canon LBP\nm Canon LBP\nn HP Laserjet' if a[0] == 'lpinfo' else 'audio lp')
        d.verify()
        self.assertEqual(self.run_cmd.call_args.args, ('lpinfo', '-h', '127.0.0.1:631', '-m'))
        self.assertEqual(d.counts('m Canon LBP\nm Canon LBP\nn HP Laserjet'), (2, 1))


if __name__ == '__main__':
    unittest.main()
