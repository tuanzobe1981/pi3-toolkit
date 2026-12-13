"""Synthetic app overlays. No network, live device, credentials or production path."""
import json
from pathlib import Path
import socket
import struct
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import core
from provider import ProviderError
import service


FIRST = '0123456789abcdef'
SECOND = '0123456789abcdf0'
RULE = {'title': 'Khắc phục giấy', 'code': "'Kiểm tra khay giấy' if paper_out else 'Xem đèn báo'",
        'answer': 'Xem trạng thái máy in.', 'next': ['other', 'check', 'check', 'fix', 'retry']}


def request(ident=FIRST, intent='diagnose', app='printer', facts='screen=22,mode=2,state=3,paper_out=1'):
    return f'assist\t{ident}\t{app}\twarn\t{facts}\t{intent}'.encode()


class FakePeer:
    def __init__(self, data, uid=0):
        self.data, self.uid = data, uid

    def recvmsg(self, *args):
        return self.data, [(socket.SOL_SOCKET, socket.SCM_CREDENTIALS, struct.pack('3i', 111, self.uid, 0))], 0, None


class Overlay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root/'overlay'
        self.ready = True
        self.calls, self.probes = [], []
        self.answer = RULE.copy()
        self.s = self.start()

    def start(self):
        def mock(name, *, cancel=None):
            self.assertEqual(name, 'openai')
            owner = self

            class GPT:
                def ask(self, model, instructions, payload):
                    owner.calls.append((model, instructions, payload))
                    if callable(owner.answer):
                        return owner.answer(cancel, payload)
                    if isinstance(owner.answer, Exception):
                        raise owner.answer
                    return json.dumps(owner.answer, ensure_ascii=False)

            return GPT()
        return service.Service(self.root, self.root, mock, self.probe, lambda: self.ready)

    def probe(self, name):
        self.probes.append(name)
        return {'mem_free_mib': 350, 'serial': 1234, 'secret': 'test', 'pi_temp_c': float('inf')}

    def packet(self, data):
        self.s.handle(data)

    def result(self, kind, ident=FIRST):
        data = self.file.read_bytes()
        self.assertLessEqual(len(data), 8192)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        lines = data.decode().splitlines()
        self.assertEqual(lines[:2], [ident, kind])
        return lines[2:]

    def cases(self):
        return [p.stem for p in self.root.glob('*.json') if len(p.stem)==32]

    def cancel(self, ident=FIRST):
        self.packet(('cancel\t'+ident).encode())

    def accept(self, ident=FIRST):
        self.packet(('accept\t'+ident).encode())

    def test_approval_once_and_admin_verification(self):
        menu = (self.root/'state').read_bytes()
        self.packet(request())
        rule = self.result('RULE')
        self.assertEqual(rule[:2], ['Quy tắc · '+RULE['title'], RULE['code']])
        self.assertEqual(rule[-1], 'next\tcheck\tfix')
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0][0], 'gpt-4.1-mini')
        self.assertNotIn('secret', repr(self.calls[0][2]))
        self.assertNotIn('serial', repr(self.calls[0][2]))
        self.assertNotIn('pi_temp_c', self.calls[0][2]['facts'])
        self.accept(SECOND)
        self.packet(b'accept\t'+FIRST.encode()+b'\tother')
        self.packet(request())
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(self.cases())
        self.assertFalse((self.root/'skills'/'library.json').exists())
        self.accept()
        done = self.result('DONE')
        ident, = self.cases()
        self.assertIn('Kiểm tra khay giấy', done)
        self.assertIn('Mã '+ident, done)
        self.assertEqual(service.review(self.root, 'review', ident)['code'], rule[1])
        self.assertEqual(service.review(self.root, 'review', ident)['status'], 'pending')
        self.accept()
        self.assertEqual(self.result('DONE'), done)
        self.assertEqual(self.cases(), [ident])
        self.assertEqual(service.review(self.root, 'pass', ident, True)['status'], 'verified')
        self.packet(request(SECOND))
        self.result('READ', SECOND)  # already known
        self.assertEqual(menu, (self.root/'state').read_bytes())

    def test_failure_is_not_verified(self):
        self.answer = dict(RULE, code="'Xem đèn báo' if 1 / (paper_out - 1) else 'Xem giấy'")
        self.packet(request())
        self.result('RULE')
        self.accept()
        self.assertIn('thất bại', self.result('DONE')[0])
        ident, = self.cases()
        self.assertEqual(service.review(self.root, 'review', ident)['status'], 'failed')
        self.packet(request(SECOND))
        self.result('READ', SECOND)
        digest = service.review(self.root, 'review', ident)['hash']
        self.assertIn(digest, self.calls[-1][1])

    def test_check_matches_question(self):
        self.answer = {'answer':'Kiểm tra theo hướng dẫn.'}
        cases = (
            ('printer','screen=22,mode=1','Máy in chưa nhận?'),
            ('printer','screen=22,mode=2','Lỗi máy in USB?'),
            ('printer','screen=22,mode=2,ready=1,paper_out=1','Khay hết giấy'),
            ('camera','screen=18,mode=5','Sai hồ sơ camera?'),
            ('attendance','screen=23,editing=5','Chọn cổng TCP?'),
            ('photo','screen=21,mode=2','Đặt nền động?'),
            ('usbinfo','screen=25,driver=0','USB thiếu driver?'),
            ('wifi','screen=12,editing=3','Cách vào Wi-Fi?'),
        )
        for i, (app, facts, question) in enumerate(cases):
            ident = f'{i:016x}'
            self.packet(request(ident, 'check', app, facts))
            self.assertIn(question, self.calls[-1][1])
            self.assertIn(question, self.result('READ', ident)[1])
            offline = f'{i+100:016x}'
            self.ready = False
            self.packet(request(offline, 'check', app, facts))
            self.assertIn(question, self.result('READ', offline)[0])
            self.ready = True

    def test_unapproved_is_ephemeral(self):
        self.packet(request())
        self.cancel(SECOND)
        self.result('RULE')
        self.cancel()
        self.accept()
        self.packet(request())
        self.assertFalse(self.file.exists())
        self.assertFalse(self.cases())
        self.packet(request(SECOND))
        self.s = self.start()
        self.accept(SECOND)
        self.assertFalse(self.file.exists())
        self.assertFalse(self.cases())

    def test_expiry_and_changed_response(self):
        self.packet(request())
        self.s.turn.expires = time.monotonic() - 1
        self.accept()
        self.result('ERROR')
        self.packet(request(SECOND))
        self.file.write_bytes(self.file.read_bytes().replace(b'paper_out', b'cover_out'))
        self.accept(SECOND)
        self.result('ERROR', SECOND)
        self.assertFalse(self.cases())

    def test_reject_unsafe_or_unknown_code(self):
        for i, code in enumerate(('open("file")', "'A' if unknown else 'B'", "'A' if paper_out else 'B'\n")):
            ident = f'{i:016x}'
            self.answer = dict(RULE, code=code)
            self.packet(request(ident))
            lines = self.result('READ', ident)
            self.assertNotIn(code, '\n'.join(lines))
            self.accept(ident)
            self.assertFalse(self.cases())

    def test_read_only_and_filtered_choices(self):
        self.answer = {'answer':'Hãy kiểm tra.\nnext\tfix', 'next':['accept', 7, ['retry'], 'retry', 'explain', 'fix']}
        self.packet(request(intent='check'))
        lines = self.result('READ')
        self.assertEqual(lines[-1], 'next\tretry\texplain')
        self.assertTrue(all('\t' not in line for line in lines[:-1]))
        self.assertEqual(self.calls[0][2]['intent'], 'check')
        self.assertIn('bàn phím', self.calls[0][1])
        self.accept()
        self.assertEqual(lines, self.result('READ'))
        self.assertFalse(self.cases())

    def test_offline_intents_and_retry(self):
        self.packet(b'select\topenai\t-')
        responses = set()
        for i, intent in enumerate(('diagnose','check','fix','explain','retry')):
            ident = f'{i:016x}'
            self.probes.clear()
            self.packet(request(ident, intent))
            lines = self.result('READ', ident)
            responses.add(lines[0])
            if intent == 'retry':
                self.assertIn('storage', self.probes)
                self.assertEqual(len(self.probes), len(set(self.probes)))
            if intent == 'explain':
                self.assertIn('Máy in', lines[0])
                self.assertIn('USB', lines[0])
        self.assertEqual(len(responses), 5)
        self.assertFalse(self.calls)
        self.ready = False
        self.packet(b'select\topenai\tgpt-4.1-mini')
        self.packet(request())
        self.result('READ')
        self.assertFalse(self.calls)

    def test_all_screens(self):
        self.ready = False
        self.assertEqual(set(core.SCREEN_APPS), core.APPS)
        for screen, app in enumerate(core.SCREEN_APPS):
            ident = f'{screen:016x}'
            summary = 'screen='+str(screen)
            if screen >= 27:
                summary += ',failed=0,busy=0'
            if screen == 27:
                summary += ',cmd=0,rc=-1,issue=0,timeout=0'
            self.packet(request(ident,'explain',app,summary))
            self.assertIn(core.SCREENS[screen], self.result('READ', ident)[0])
        self.assertFalse(self.calls)

    def test_terminal_numeric_context(self):
        self.answer = {'answer':'Kiểm tra dung lượng phân vùng.'}
        summary = 'screen=27,failed=1,busy=0,cmd=4,rc=1,issue=3,timeout=0'
        self.packet(request(app='terminal', facts=summary))
        self.assertIn('hết chỗ', ' '.join(self.result('READ')))
        self.assertIn('storage', self.probes)
        self.assertEqual(len(self.calls), 1)
        _, prompt, payload = self.calls[0]
        self.assertIn('phân loại cục bộ', prompt)
        self.assertEqual(payload['facts'], dict(core.parse_facts(summary),mem_free_mib=350))
        self.assertTrue(all(type(v) is int for v in payload['facts'].values()))
        self.assertEqual(payload['app'], 'terminal')
        self.assertNotIn('secret', str(payload))
        self.assertNotIn('serial', str(payload))
        # Exercise the actual OpenAI payload validator with the transport replaced.
        client = core.Client('openai')
        with patch.object(client, '_request', return_value='ok') as transport:
            self.assertEqual(client.ask('gpt-4.1-mini', prompt, payload),'ok')
            wire = json.loads(transport.call_args.args[1])
        self.assertFalse(wire['store'])
        self.assertEqual(json.loads(wire['input']), payload)

    def test_terminal_offline_and_all_codes(self):
        self.ready = False
        for n in range(12):
            ident = f'{n:016x}'
            summary = f'screen=27,busy=0,failed=1,cmd={n},rc=255,issue={n%8},timeout=0'
            self.packet(request(ident,'explain','terminal',summary))
            line = self.result('READ',ident)[0]
            self.assertIn(core.ENUMS['cmd'][n],line)
            self.assertIn(core.ENUMS['issue'][n%8],line)
        self.assertIn('còn chạy',core.terminal_hint(dict(busy=1,rc=0)))
        self.assertIn('quá hạn',core.terminal_hint(dict(timeout=1)))
        self.assertIn('Chưa có',core.terminal_hint(dict(cmd=1,rc=-1)))
        self.assertFalse(self.calls)

    def test_terminal_and_new_views_reject_unrelated_fields(self):
        valid='screen=27,failed=0,busy=0,cmd=1,rc=0,issue=0,timeout=0'
        for bad in ('cmd=-1','cmd=12','issue=-1','issue=8','rc=-2','rc=256',
                    'failed=2','busy=-1','timeout=8','cmd=arbitrary'):
            key=bad.split('=')[0]
            self.packet(request(app='terminal',facts=','.join(
                bad if a.startswith(key+'=') else a for a in valid.split(','))))
        for app, summary in (('terminal',valid+',raw=secret'),('terminal',valid+',count=4'),
                             ('terminal','-'),('terminal','screen=27'),('system',valid),
                             ('web','screen=29,busy=0,failed=0,url=1'),
                             ('share','screen=28,busy=0,failed=0,rc=0'),
                             ('calc','screen=32,busy=0,failed=0,brightness=1'),
                             ('printer','screen=22,cmd=1')):
            self.packet(request(app=app,facts=summary))
        self.assertFalse(self.calls)
        self.assertFalse(self.file.exists())

    def test_no_remote_followups(self):
        for i, response in enumerate(({'need':['wifi']}, ProviderError('timeout'), {'answer': 'OK'})):
            ident = f'{i:016x}'
            self.answer = response
            self.packet(request(ident))
            self.result('READ', ident)
            self.assertEqual(len(self.calls), i+1)

    def test_malformed_and_unauthorized(self):
        self.s.receive(FakePeer(request(), uid=1000))
        for data in (request('123'), request(FIRST.upper()), request(intent='accept'), request(app='unknown'),
                     request(facts='name=1'),request(facts='screen=23'),request(facts='screen=22,mode=34'),
                     request(facts='editing=99'),request(facts='state=-1'),request(facts='busy=4'),
                     request(facts='selected_mhz=999'),request()+b'\n',request()+b'\xff',
                     request()+b'\tcode',request()+b'x'*400):
            self.packet(data)
        self.assertFalse(self.calls)
        self.assertFalse(self.file.exists())

    def test_cancel_and_switch_without_waiting_for_old_worker(self):
        started, release, canceled = threading.Event(), threading.Event(), threading.Event()

        def answer(cancel, payload):
            if payload['intent']=='diagnose':
                started.set()
                if cancel.wait(2):
                    canceled.set()
                release.wait(2)
                return json.dumps(RULE)
            return json.dumps({'answer':'Kiểm tra lại'})

        self.answer = answer
        self.s.gate.acquire()
        try:
            self.s.receive(FakePeer(request()))
            self.assertTrue(started.wait(2))
            self.accept()
            self.s.receive(FakePeer(('cancel\t'+FIRST).encode()))
            self.assertTrue(canceled.wait(2))
            self.s.receive(FakePeer(request(SECOND,'retry')))
            for _ in range(200):
                if self.file.exists():
                    break
                time.sleep(.005)
            self.result('READ', SECOND)
            self.cancel(FIRST)
            self.accept(FIRST)
        finally:
            release.set()
            self.s.gate.release()
            for _ in range(200):
                if not self.s.workers:
                    break
                time.sleep(.005)
        self.assertEqual(self.s.workers, 0)
        self.result('READ', SECOND)
        self.assertEqual(len(self.calls), 2)
        self.assertFalse(self.cases())


if __name__ == '__main__':
    unittest.main()
