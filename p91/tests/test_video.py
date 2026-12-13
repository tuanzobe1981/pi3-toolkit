"""Authenticated camera test double. Never opens a real network socket."""
import asyncio
import base64
import os
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from connect import files, video as v
from connect.state import Error

HOST = '192.168.4.20'
USER = 'demo-local'
PASS = 'test-fixture-90'
PHONE = '0123456789abcdef'
OTHER = '123456789abcdef0'
D = dict(ip=HOST,brand=0,stream='main',user=USER,password=PASS)
# Single 16x16 black MJPEG test pattern from FFmpeg.
JPEG = base64.b64decode("""
/9j/4AAQSkZJRgABAgAAAQABAAD//gAQTGF2YzYxLjE5LjEwMQD/2wBDAAgEBAQEBAUFBQUFBQYG
BgYGBgYGBgYGBgYHBwcICAgHBwcGBgcHCAgICAkJCQgICAgJCQoKCgwMCwsODg4RERT/xABLAAEB
AAAAAAAAAAAAAAAAAAAACAEBAAAAAAAAAAAAAAAAAAAAABABAAAAAAAAAAAAAAAAAAAAABEBAAAA
AAAAAAAAAAAAAAAAAP/AABEIABAAEAMBIgACEQADEQD/2gAMAwEAAhEDEQA/AJ/AB//Z
""")
OK = b'HTTP/1.1 200 OK\r\nContent-Type: image/jpeg\r\nContent-Length: '+str(len(JPEG)).encode()+b'\r\n\r\n'+JPEG
# Change only the JPEG comment, keeping dimensions and content length intact.
NEXT = JPEG.replace(b'Lavc', b'Mock', 1)
LAST = JPEG.replace(b'Lavc', b'Last', 1)
DIGEST = (b'HTTP/1.1 401 Unauthorized\r\nWWW-Authenticate: Digest realm="fixture",'
          b'nonce="testing", algorithm=SHA-256, qop="auth"\r\n\r\n')


class Camera(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        # Control only the video module. asyncio, timers and real file I/O
        # must keep their own clocks even on a slow storage device.
        self.now_ms = 0
        clock = SimpleNamespace(monotonic=lambda: self.now_ms / 1000,
                                strftime=v.time.strftime)
        self.enterContext(patch.object(v, 'time', clock))
        self.video = v.Video(self.home)
        self.addCleanup(self.video.close,PHONE)
        self.peer = HOST
        self.sent = []
        self.replies = [DIGEST, OK]
        self.direct = self.enterContext(patch.object(v.cam,'_direct',return_value=True))
        self.enterContext(patch.object(asyncio,'open_connection', self.connect))

    async def connect(self, host, port, **kwargs):
        reader = asyncio.StreamReader()
        response = self.replies.pop(0)
        if isinstance(response, Exception):
            raise response
        reader.feed_data(response)
        reader.feed_eof()
        return reader,self

    def get_extra_info(self, key):
        return ('192.168.4.10',80) if key == 'sockname' else (self.peer,80)

    def write(self, data):
        self.sent.append(data)

    async def drain(self):
        pass

    def close(self):
        pass

    def test_digest_raw_dimensions_and_cadence(self):
        meta = self.video.open(PHONE,D)
        self.assertEqual(meta,dict(codec='JPEG',width=16,height=16,maxFps=4,stream='main',brand=0,remember=False))
        self.assertEqual(self.video.jpeg(PHONE), JPEG)
        self.assertEqual(len(self.sent),2)
        self.assertNotIn(b'Authorization:',self.sent[0])
        self.assertIn(b'Authorization: Digest ',self.sent[1])
        self.assertNotIn(PASS.encode(),self.sent[1])
        self.assertFalse(list(self.home.iterdir()))
        self.replies.append(OK)
        self.now_ms += 1000
        self.assertEqual(self.video.jpeg(PHONE), JPEG)
        self.assertIn(b'Authorization: Digest ',self.sent[2])

    def test_frame_cache_boundary(self):
        self.assertNotEqual(NEXT, JPEG)
        for start, (ms, refresh) in enumerate(((249, False), (250, True), (251, True))):
            with self.subTest(ms=ms):
                self.now_ms = start * 1000
                self.sent.clear()
                self.replies = [DIGEST, OK, OK.replace(JPEG, NEXT)]
                self.video.open(PHONE,D)
                self.now_ms += ms
                expected = NEXT if refresh else JPEG
                self.assertEqual(self.video.jpeg(PHONE), expected)
                # An immediate repeat must not fetch another frame.
                self.assertEqual(self.video.jpeg(PHONE), expected)
                self.assertEqual(len(self.sent), 3 if refresh else 2)
                self.assertEqual(len(self.replies), 0 if refresh else 1)
                self.video.close(PHONE)

    def test_reject_bad_hosts_commands_credentials(self):
        for change in (dict(ip='8.8.8.8'),dict(ip='localhost'),dict(ip='127.0.0.1'),
                       dict(ip='192.168.04.1'),dict(ip='10.10.1.10:444'),
                       dict(url='other'),dict(stream='secondary'),dict(password='a\nb'),
                       dict(brand=True),dict(brand=3),dict(user=''),dict(remember=1)):
            self.assertRaises(Error,self.video.open,PHONE,dict(D,**change))
        self.direct.return_value=False
        self.assertRaises(Error,self.video.open,PHONE,D)
        self.assertFalse(self.sent)

    def test_changed_route_no_send(self):
        self.direct.side_effect = [True,True,False]
        self.assertRaises(Error,self.video.open,PHONE,D)
        self.assertFalse(self.sent)

    def test_peer_change(self):
        self.peer='192.168.4.21'
        self.assertRaises(Error,self.video.open,PHONE,D)
        self.assertFalse(self.sent)

    def test_reject_unverified_redirect_or_malformed(self):
        for raw in ([OK],[DIGEST,DIGEST],[DIGEST,OK[:-2]+b'xx'],[DIGEST,b'HTTP/1.1 302 Redirect\r\n\r\n'],
                    [DIGEST,OK.replace(b'image/jpeg',b'text/plain')],
                    [DIGEST,OK.replace(b'\x00\x10\x00\x10',b'\xfe\xff\xfe\xff')]):
            self.replies=list(raw)
            with self.assertRaises(Error) as caught:
                self.video.open(PHONE,dict(D,remember=True))
            self.assertNotIn(PASS,str(caught.exception))
            self.assertFalse(self.video.feed)
            self.assertFalse(self.video.profiles(PHONE))

    def test_fixed_sub_profiles(self):
        for brand in range(3):
            self.replies = [DIGEST,OK]
            self.video.open(PHONE,dict(D,brand=brand,stream='sub'))
            self.assertTrue(self.sent[-1].startswith(b'GET '+v._SUB[brand].encode()+b' HTTP/'))

    def test_transient_retry_after_backoff(self):
        self.video.open(PHONE,D)
        feed = self.video.feed
        feed.age -= 1
        self.replies = [TimeoutError(),OK]
        for _ in range(2):
            with self.assertRaises(Error) as err:
                self.video.jpeg(PHONE)
            self.assertEqual(err.exception.status,503)
        self.assertEqual(len(self.replies),1)
        feed.retry -= 2
        self.assertEqual(self.video.jpeg(PHONE),JPEG)
        self.assertEqual(feed.errors,0)

    def test_repeated_disconnect_ends_session(self):
        self.video.open(PHONE,D)
        feed = self.video.feed
        feed.age -= 1
        self.replies=[ConnectionResetError() for _ in range(4)]
        for _ in range(4):
            self.assertRaises(Error,self.video.jpeg,PHONE)
            feed.retry = 0
        self.assertIsNone(self.video.feed)

    def test_ownership_expiry(self):
        self.video.open(PHONE,D)
        self.assertRaises(Error,self.video.open,OTHER,D)
        self.assertRaises(Error,self.video.jpeg,OTHER)
        self.video.close(OTHER)
        self.assertEqual(self.video.jpeg(PHONE),JPEG)
        self.video.feed.expires-=60
        self.assertRaises(Error,self.video.jpeg,PHONE)
        self.assertIsNone(self.video.feed)

    def test_close_during_network(self):
        self.video.open(PHONE,D)
        self.video.feed.age -= 1
        async def interrupted():
            self.video.close(PHONE)
            return JPEG
        with patch.object(self.video.feed.client,'jpeg',interrupted):
            self.assertRaises(Error,self.video.jpeg,PHONE)
        self.assertIsNone(self.video.feed)

    def test_opt_in_encryption_ownership_deletion(self):
        self.video.open(PHONE,dict(D,remember=True))
        self.video.close(PHONE)
        listing = v.Video(self.home).profiles(PHONE)
        key = listing[0]['id']
        self.assertEqual(listing,[dict(id=key,ip=HOST,stream='main',brand=0)])
        for f in (self.home/'camera').iterdir():
            self.assertEqual(f.stat().st_mode & 0o777,0o600)
            for word in (HOST,USER,PASS):
                self.assertNotIn(word.encode(),f.read_bytes())
        self.assertFalse(self.video.profiles(OTHER))
        self.assertRaises(Error,self.video.open,OTHER,dict(id=key))
        self.assertRaises(Error,self.video.open,PHONE,dict(id=key,ip='10.0.0.1'))
        self.replies = [DIGEST,OK]
        self.video.open(PHONE,dict(id=key,stream='sub'))
        self.video.revoke(PHONE)
        self.assertFalse(self.video.profiles(PHONE))
        self.assertFalse(self.video.feed)

    def test_tamper_or_mode_rejected(self):
        self.video.open(PHONE,dict(D,remember=True))
        item = self.video.vault.path(PHONE)
        item.chmod(0o644)
        self.assertRaises(Error,self.video.profiles,PHONE)
        item.chmod(0o600)
        self.video.vault.path(OTHER).write_bytes(item.read_bytes())
        self.video.vault.path(OTHER).chmod(0o600)
        self.assertRaises(Error,self.video.profiles,OTHER)
        item.write_bytes(item.read_bytes()[:-1])
        self.assertRaises(Error,self.video.profiles,PHONE)

    def test_restricted_atomic_photo(self):
        self._save_photos((JPEG, JPEG, JPEG))
        self.assertEqual(len(self.sent), 2)
        self.assertFalse(self.replies)

    def test_photo_refresh_after_slow_fsync(self):
        # Simulate delays after actual file syncs. Do not skip file or
        # directory fsync, patch process-wide os.fsync, or sleep in the test.
        delays = []
        def sync(fd):
            os.fsync(fd)
            if stat.S_ISREG(os.fstat(fd).st_mode):
                delay = (250, 251, 500)[len(delays)]
                delays.append(delay)
                self.now_ms += delay
        disk_os = SimpleNamespace(**vars(os))
        disk_os.fsync = sync
        self.replies.extend([OK.replace(JPEG, NEXT), OK.replace(JPEG, LAST)])
        with patch.object(files, 'os', disk_os):
            self._save_photos((JPEG, NEXT, LAST))
        self.assertEqual(delays, [250, 251, 500])
        self.assertEqual(len(self.sent), 4)
        self.assertFalse(self.replies)

    def _save_photos(self, frames):
        self.video.open(PHONE,D)
        storage = files.Files(None)
        with patch.object(files,'roots',return_value={'pi':(str(self.home),None)}):
            self.assertRaises(Error,self.video.save,PHONE,dict(label='../x'),storage)
            self.assertRaises(Error,self.video.save,OTHER,dict(label='photo'),storage)
            self.assertFalse(list(self.home.iterdir()))
            for label, frame in zip(('before','after','photo'), frames, strict=True):
                out = self.video.save(PHONE,dict(label=label),storage)['name']
                self.assertTrue(out.endswith('.jpg'))
                self.assertIn('-'+label+'-',out)
                self.assertEqual((self.home/out).read_bytes(), frame)
            self.assertEqual(len(list(self.home.iterdir())),3)


if __name__ == '__main__':
    unittest.main()

