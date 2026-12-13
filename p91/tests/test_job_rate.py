"""Rate is a volatile estimate for observed bytes, never a completion signal."""
import tempfile, unittest
from unittest.mock import patch
from connect.state import Store, Jobs, Handle

class Rate(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store=Store(tmp.name)
        self.addCleanup(store.db.close)
        self.jobs=Jobs(store)
        store.sql('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?)',('a','u','Copy','Pi',1,1,'queued',0,0,''))
        self.h=Handle(self.jobs,'a','u')
        self.jobs.active['a']=self.h
    def test_progress(self):
        with patch('connect.state.time.monotonic',return_value=100) as clock:
            self.h.progress(0,1024)
            self.assertNotIn('bps',self.jobs.read('u')[0])
            clock.return_value=102
            self.h.progress(256,1024)
            r=self.jobs.read('u')[0]
            self.assertEqual((r['bps'],r['eta']),(128,6))
            self.assertEqual(self.jobs.read('other'),[])
            clock.return_value=107
            self.assertNotIn('bps',self.jobs.read('u')[0])
    def test_done_not_running(self):
        with patch('connect.state.time.monotonic',return_value=10) as clock:
            self.h.progress(0,500)
            clock.return_value=12
            self.h.progress(300,500)
            self.h.log('paused','paused')
            self.assertNotIn('bps',self.jobs.read('u')[0])
            clock.return_value=15
            self.h.progress(500,500)
            self.assertNotIn('eta',self.jobs.read('u')[0])
