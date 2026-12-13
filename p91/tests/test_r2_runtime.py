"""Pi Connect restart and TFT inventory regressions. Loopback and synthetic inputs only."""
from pathlib import Path
import queue
import socket
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from connect import api, hardware, tft


def inventory():
    return dict(network=[dict(link=False, ipv4=['10.1.1.3/24']),
                         dict(link=True, ipv4=['192.168.1.2/24'], ap=True)],
                usb=[dict(kind='storage'), dict(kind='printer'), dict(kind='printer')])


class Runtime(unittest.TestCase):
    def test_restart_after_active_close_without_dns_or_port_sharing(self):
        with patch.object(socket, 'getfqdn', side_effect=AssertionError('DNS')):
            with api.Server(('127.0.0.1', 0), None, None) as first:
                addr = first.server_address
                self.assertEqual(first.server_port, addr[1])
                self.assertEqual(first.socket.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR), 1)
                if hasattr(socket, 'SO_REUSEPORT'):
                    self.assertEqual(first.socket.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT), 0)
                with self.assertRaises(OSError):
                    with api.Server(addr, None, None):
                        self.fail('listener unexpectedly shared')
                first.socket.settimeout(5)
                with socket.create_connection(addr, timeout=5) as peer:
                    channel, _ = first.socket.accept()
                    channel.close()
                    self.assertEqual(peer.recv(1), b'')
            with api.Server(addr, None, None) as second:
                self.assertEqual(second.server_address, addr)

    def setUp(self):
        self.now = 0
        self.reader = Mock(side_effect=inventory)
        self.cache = tft._PanelInventory(self.reader, lambda: self.now)
        self.values = ('192.168.1.2', 1, 2, 1)

    def test_idle_and_active_cadence_and_expired_display(self):
        self.cache.refresh()
        for active, age, pending in ((True, 1, False), (True, 2, True),
                                     (False, 14, False), (False, 15, True)):
            with self.subTest(active=active, age=age):
                self.cache.request.clear()
                self.now = age
                self.assertEqual(self.cache.current(active), self.values)
                self.assertEqual(self.cache.request.is_set(), pending)
        self.now = 30
        self.assertEqual(self.cache.current(False), self.cache.EMPTY)
        self.reader.assert_called_once_with()

    def test_event_during_probe_drops_outdated_results(self):
        with patch.multiple(hardware, _generation=0, _expires=0, _cache=None):
            self.cache.refresh()
            hardware.invalidate()
            self.assertEqual(self.cache.current(False), self.cache.EMPTY)
            self.assertTrue(self.cache.request.is_set())
            def changed():
                hardware.invalidate()
                return inventory()
            self.cache.request.clear()
            self.reader.side_effect = changed
            self.cache.refresh()
            self.assertEqual(self.cache.current(False), self.cache.EMPTY)
            self.assertTrue(self.cache.request.is_set())
            self.reader.side_effect = inventory
            self.cache.refresh()
            self.assertEqual(self.cache.current(False), self.values)

    def test_slow_inventory_keeps_ack_and_pairing_live(self):
        started, release = threading.Event(), threading.Event()
        def blocked():
            started.set()
            if not release.wait(12):
                raise TimeoutError
            return inventory()
        pair = SimpleNamespace(tag='F'*16, panel=Mock(return_value=(0, {}, [], 0)))
        probe = Mock(side_effect=blocked)
        screen = tft.Screen(pair, SimpleNamespace(active={}), probe, None)
        worker = threading.Thread(target=screen.inventory.run, daemon=True)
        worker.start()
        try:
            screen.panel()
            self.assertTrue(started.wait(5))
            pair.panel.return_value = (90, {}, [], 1)
            for _ in range(50):
                current = screen.panel()[0].decode().split('\t')
                self.assertEqual(current[2:], ['-', '1', '0', '0', '0', '90', '0'])
            screen.waiting['test'] = queue.Queue(1)
            screen.receive(b'ACK\ttest\tok')
            self.assertEqual(screen.waiting['test'].get_nowait(), ('ACK', 'ok', b''))
            probe.assert_called_once_with()
        finally:
            screen.inventory.close()
            release.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(screen.inventory.current(True), self.values)

    def test_probe_failure_clears_hints_then_recovers(self):
        self.cache.refresh()
        self.reader.side_effect = OSError('offline')
        self.cache.refresh()
        self.assertEqual(self.cache.current(False), self.cache.EMPTY)
        self.assertFalse(self.cache.request.is_set())
        self.now = 2
        self.assertEqual(self.cache.current(True), self.cache.EMPTY)
        self.assertTrue(self.cache.request.is_set())
        self.reader.side_effect = inventory
        self.cache.refresh()
        self.assertEqual(self.cache.current(True), self.values)


if __name__ == '__main__':
    unittest.main()
