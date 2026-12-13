"""No live DNS, HTTP, credentials or printer/network access."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import threading
import unittest
from unittest.mock import patch, MagicMock

import provider as p


class ProviderTest(unittest.TestCase):
    def use(self, target, name, *args, **kwargs):
        change = patch.object(target, name, *args, **kwargs)
        self.addCleanup(change.stop)
        return change.start()

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.key = self.home / 'openai.key'
        self.key.write_text('sk-proj-synthetic-test-key\n')
        self.key.chmod(0o640)
        self.use(p, '_KEY', self.key)
        self.use(p.grp, 'getgrnam', return_value=SimpleNamespace(gr_gid=1200))
        self.owner, self.group = 0, 1200
        real_stat = os.fstat

        def fake_stat(fd):
            attrs = list(real_stat(fd))
            attrs[4], attrs[5] = self.owner, self.group
            return os.stat_result(attrs)

        self.use(p.os, 'fstat', side_effect=fake_stat)
        self.use(p.socket, 'getaddrinfo', side_effect=AssertionError('No DNS'))
        self.tls = self.use(p.http.client, 'HTTPSConnection')
        self.conn = MagicMock()
        self.tls.return_value = self.conn
        self.reply = self.conn.getresponse.return_value.__enter__.return_value
        self.reply.status = 200
        self.headers = {}
        self.reply.getheader.side_effect = self.headers.get
        self.answer({'output_text': 'Đã nhận'})

    def answer(self, obj):
        self.reply.read.return_value = json.dumps(obj, ensure_ascii=False).encode()

    def client(self):
        return p.Client('openai')

    def error(self, code, action, *args):
        with self.assertRaises(p.ProviderError) as ctx:
            action(*args)
        self.assertEqual((ctx.exception.code, str(ctx.exception)), (code, code))
        self.assertIsNone(ctx.exception.__cause__)

    def test_direct(self):
        self.answer({'output': [{'type': 'reasoning'}, {'type': 'message', 'role': 'assistant',
                     'content': [{'type': 'output_text', 'text': 'Một '}, {'text': 'máy in'}]}]})
        with patch.dict(os.environ, HTTPS_PROXY='https://proxy.invalid',
                        OPENAI_BASE_URL='https://proxy.invalid', OPENAI_API_KEY='env-key'):
            result = self.client().ask('gpt-4.1-mini', 'Hỗ trợ', {'n': 2, 'input': 'Mực'})
        self.assertEqual(result, 'Một máy in')
        self.assertEqual(self.tls.call_args.args, ('api.openai.com', 443))
        context = self.tls.call_args.kwargs['context']
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, p.ssl.CERT_REQUIRED)
        method, path = self.conn.request.call_args.args
        self.assertEqual((method, path), ('POST', '/v1/responses'))
        args = self.conn.request.call_args.kwargs
        self.assertEqual(args['headers']['Authorization'], 'Bearer sk-proj-synthetic-test-key')
        req = json.loads(args['body'])
        self.assertEqual(json.loads(req['input']), {'n': 2, 'input': 'Mực'})
        self.assertEqual(req['instructions'], 'Hỗ trợ')
        self.assertFalse(req['stream'] or req['store'])
        self.assertLessEqual(req['max_output_tokens'], 1024)
        self.assertNotIn('tools', req)
        self.conn.close.assert_called_once()

    def test_model_filter(self):
        ids = ('gpt-4o', 'gpt-4.1-mini', 'gpt-5-nano', 'gpt-5.4', 'gpt-6.3-astra',
               'gpt-4o-mini-2024-07-18', 'gpt-5.2-pro')
        blocked = ('gpt-image-1', 'gpt-4o-audio-preview', 'gpt-realtime', 'gpt-4o-transcribe',
                   'text-embedding-3-small', 'gpt-4o-mini-tts', 'gpt-5-codex', 'gpt-5.6-cyber',
                   'gpt-4o-mini-search-preview', 'gpt-4o-realtime-preview', 'o3', 'not-gpt-5',
                   'gpt-5\n', 'gpt-5/other', 'gpt-5:token', '', None, 2)
        c = self.client()
        for name in ids:
            self.assertIs(p.allowed_model(name), True)
        for name in blocked:
            self.assertIs(p.allowed_model(name), False)
            self.error('model', c.ask, name, 'test', {})
        self.error('config', p.Client, 'invalid')
        self.conn.connect.assert_not_called()
        self.answer({'data': [{'id': name} for name in ids + blocked + ids]})
        self.assertEqual(c.models(), list(ids))
        self.assertEqual(self.tls.call_args.args, ('api.openai.com', 443))
        args = self.conn.request.call_args
        self.assertEqual(args.args, ('GET', '/v1/models'))
        self.assertIsNone(args.kwargs['body'])
        self.answer({'data': [{'id': 'gpt-image-1'}]})
        self.assertEqual(c.models(), [])
        self.answer({'output_text': 'OK'})
        self.assertEqual(c.ask('gpt-5', 'Kiểm tra', {}), 'OK')

    def test_key_ready(self):
        self.assertTrue(p.key_ready())
        self.key.chmod(0o644)
        self.assertFalse(p.key_ready())
        self.key.chmod(0o640)
        self.key.write_text('invalid\nline')
        self.assertFalse(p.key_ready())
        self.key.unlink()
        self.assertFalse(p.key_ready())
        self.conn.connect.assert_not_called()

    def test_protected_files(self):
        c = self.client()
        self.owner = 1
        self.error('key', c.models)
        self.owner, self.group = 0, 1000
        self.error('key', c.models)
        self.group = 1200
        self.home.chmod(0o777)
        self.error('key', c.models)
        self.home.chmod(0o700)
        for mode in (0o644, 0o660, 0o600, 0o740):
            self.key.chmod(mode)
            self.error('key', c.models)
        self.key.chmod(0o640)
        self.key.write_text('token-value\r\nInjected: secret')
        self.error('key', c.models)
        saved = self.home / 'saved'
        self.key.rename(saved)
        self.key.symlink_to(saved)
        self.error('key', c.models)
        self.key.unlink()
        self.error('key', c.models)
        saved.write_text('sk-proj-synthetic-test-key')
        self.key.hardlink_to(saved)
        self.error('key', c.models)
        self.conn.connect.assert_not_called()

    def test_no_redirect_retry_or_fallback(self):
        for status, code in ((301, 'upstream'), (307, 'upstream'), (401, 'auth'), (403, 'auth'),
                             (429, 'ratelimit'), (500, 'upstream'), (504, 'timeout')):
            self.conn.reset_mock()
            self.reply.status = status
            self.headers['Location'] = 'https://other.invalid/'
            self.error(code, self.client().models)
            self.conn.request.assert_called_once()
            self.reply.read.assert_not_called()
        self.conn.connect.side_effect = OSError('token must not appear')
        self.error('network', self.client().models)
        self.conn.connect.side_effect = TimeoutError('token must not appear')
        self.error('timeout', self.client().models)

    def test_bounds_and_sensitive_data(self):
        c = self.client()
        self.error('model', c.ask, 'bad\nmodel', 'text', {})
        for data in ({'token': 'sk-proj-synthetic-test-key'}, {'n': float('nan')}, {'x': 'x' * 33000}):
            self.error('payload', c.ask, 'gpt-5', 'text', data)
        self.conn.request.assert_not_called()
        for obj in ({'output_text': 'sk-proj-synthetic-test-key'}, {'output_text': 'Bearer private'},
                    {'output_text': 'x' * 16385}, {'status': 'incomplete', 'output_text': 'partial'},
                    {'output': [{'type': 'function_call', 'text': 'unsafe'}]}, {}, []):
            self.answer(obj)
            self.error('response', c.ask, 'gpt-5', 'text', {})
        for raw in (b'not json', b'\xff', b'x' * (p._LIMIT + 1)):
            self.reply.read.return_value = raw
            self.error('response', c.models)
        self.headers['Content-Length'] = str(p._LIMIT + 1)
        self.reply.read.reset_mock()
        self.error('response', c.models)
        self.reply.read.assert_not_called()

    def test_real_wall_deadline(self):
        c = self.client()
        gate = threading.Event()
        closed = threading.Event()
        self.conn.connect.side_effect = lambda: gate.wait(2)
        self.conn.close.side_effect = closed.set
        try:
            self.error('timeout', c._request, 'models', None, .05)
        finally:
            gate.set()
        self.assertTrue(closed.wait(2))
        self.conn.request.assert_not_called()

    def test_cancel_before_start(self):
        cancel = threading.Event()
        c = p.Client('openai', cancel=cancel)
        cancel.set()
        self.key.unlink()
        self.error('canceled', c.models)
        self.error('canceled', c.ask, 'gpt-5', 'test', {})
        self.tls.assert_not_called()

    def test_cancel_during_resolution(self):
        cancel = threading.Event()
        c = p.Client('openai', cancel=cancel)
        gate = threading.Event()
        closed = threading.Event()

        def connect():
            cancel.set()
            gate.wait(2)

        self.conn.connect.side_effect = connect
        self.conn.close.side_effect = closed.set
        try:
            self.error('canceled', c.models)
            self.assertFalse(closed.is_set())
            cancel.clear()  # An abandoned worker must not send after a new task starts.
        finally:
            gate.set()
        self.assertTrue(closed.wait(2))
        self.conn.request.assert_not_called()

    def test_cancel_before_send(self):
        cancel = threading.Event()
        c = p.Client('openai', cancel=cancel)
        self.conn.sock.settimeout.side_effect = lambda _: cancel.set()
        self.error('canceled', c.ask, 'gpt-5', 'test', {})
        self.conn.request.assert_not_called()
        self.conn.close.assert_called_once()

    def test_cancel_while_waiting_for_response(self):
        cancel = threading.Event()
        c = p.Client('openai', cancel=cancel)
        interrupted = threading.Event()
        closed = threading.Event()

        def read(_):
            cancel.set()
            interrupted.wait(2)
            raise OSError('do not log this')

        self.reply.read.side_effect = read
        self.conn.sock.shutdown.side_effect = lambda _: interrupted.set()
        self.conn.close.side_effect = closed.set
        self.error('canceled', c.ask, 'gpt-5', 'test', {})
        self.assertTrue(closed.wait(2))
        self.conn.sock.shutdown.assert_called_once_with(p.socket.SHUT_RDWR)
        self.conn.sock.close.assert_called_once()
        self.error('canceled', c.models)
        self.conn.request.assert_called_once()


if __name__ == '__main__':
    unittest.main()
