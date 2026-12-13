"""Only synthetic data and mocked GPT. No live keys, remote calls or real devices."""
import io,json,os,socket,struct,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import core, service
from provider import ProviderError

class Remote:
    def __init__(self):
        self.calls=[];self.answers=[];self.ids=['gpt-4.1-mini','unrelated','gpt-4o','gpt-4o']
    def models(self):return self.ids
    def ask(self,model,instructions,payload):
        self.calls.append(payload)
        answer=self.answers.pop(0)
        if isinstance(answer,Exception):raise answer
        return json.dumps(answer) if isinstance(answer,dict) else answer
class Suite(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory();self.addCleanup(work.cleanup)
        self.p=Path(work.name)
        self.ready=True;self.remote=Remote();self.measured=[]
        self.s=self.make()
    def make(self):
        return service.Service(self.p,self.p,lambda name:self.remote,self.probe,lambda:self.ready)
    def probe(self,k):
        self.measured.append(k)
        return {k+'_test':1,'invalid-key':'data','message':'sensitive'}
    def state(self):return (self.p/'state').read_text()
    def submit(self,cmd):self.s.handle(cmd.encode())
    def send(self):self.submit('diagnose\topenai\tgpt-4.1-mini\tprinter\twarn\tpaper_out=1')
    def case(self):
        self.remote.answers=[{'answer':'Kiểm tra khay giấy.','title':'Kiểm tra giấy','code':"'Kiểm tra giấy' if paper_out else 'Xem đèn báo'"}]
        self.send()
        return [x.stem for x in self.p.glob('*.json') if len(x.stem)==32][0]
    def test_default_no_request(self):
        self.assertIn('selected\topenai\tgpt-4.1-mini',self.state());self.assertFalse(self.remote.calls)
        self.assertEqual((self.p/'state').stat().st_mode&0o777,0o600)
    def test_refresh_choice(self):
        self.submit('refresh\topenai')
        self.assertEqual(self.s.rows,['gpt-4.1-mini','gpt-4o'])
        self.submit('select\topenai\tgpt-4o')
        self.assertEqual(self.make().selected,'gpt-4o')
        self.send();self.assertFalse(self.remote.calls)
        self.assertIn('status\terror',self.state())
    def test_offline(self):
        self.submit('select\topenai\t-')
        self.s=self.make();self.submit('refresh\topenai');self.assertEqual(self.s.selected,'')
        for app in core.APPS:
            self.submit(f'diagnose\topenai\t-\t{app}\tunknown\t-')
            self.assertIn('status\tdone',self.state())
        self.assertFalse(self.remote.calls)
    def test_missing_key(self):
        self.ready=False;self.s=self.make()
        self.assertEqual(self.s.selected,'')
        self.submit('diagnose\topenai\t-\tusbinfo\twarn\tdriver=0')
        self.assertIn('driver',self.state());self.assertFalse(self.remote.calls)
    def test_more_data(self):
        self.remote.answers=[{'need':['usb','storage','/etc/passwd']},{'answer':'Xem khay.'}]
        self.send();self.assertEqual(self.measured,['usb','printing','system','storage'])
        self.assertIn('storage_test',self.remote.calls[-1]['facts']);self.assertNotIn('sensitive',repr(self.remote.calls))
        self.assertIn('Xem khay',self.state())
    def test_repeated_request(self):
        self.remote.answers=[{'need':['usb']}];self.send()
        self.assertEqual(len(self.remote.calls),1);self.assertIn('dừng',self.state())
    def test_budget(self):
        self.remote.answers=[{'need':['lan']},{'need':['storage']},{'need':['wifi']}]
        self.send();self.assertEqual(len(self.remote.calls),3);self.assertNotIn('wifi',self.measured)
    def test_bad_input(self):
        for text in ('ip=10.0.0.1','passwd=1','unknown=1','jam=2,jam=2','link_up=1\n','driver=secret','paper_out=1234567890'):
            self.submit('diagnose\topenai\tgpt-4.1-mini\tprinter\terror\t'+text)
            self.assertIn('status\terror',self.state())
        for cmd in ('refresh\telse','select\topenai\tfoo','shell\topenai\tid','diagnose\topenai\tgpt-4.1-mini\tbogus\tok\t-'):
            self.submit(cmd);self.assertIn('status\terror',self.state())
        self.assertFalse(self.remote.calls)
    def test_failed_service(self):
        for err in (ProviderError('timeout'),ProviderError('network'),ProviderError('auth'),'not json'):
            self.remote.answers=[err];self.send();self.assertIn('Chẩn đoán cục bộ',self.state())
    def test_skill_cycle(self):
        key=self.case();self.assertIn(key[:8],self.state())
        self.assertEqual(service.review(self.p,'review',key[:8])['status'],'proposed')
        with self.assertRaises(PermissionError):service.review(self.p,'approve',key)
        with self.assertRaises(PermissionError):service.review(self.p,'approve',key[:8],True)
        self.assertEqual(service.review(self.p,'approve',key,True)['status'],'pending')
        self.assertEqual(service.review(self.p,'pass',key,True)['status'],'verified')
        self.submit('diagnose\topenai\t-\tprinter\twarn\tpaper_out=1')
        self.assertIn('đã kiểm chứng',self.state())
        self.assertEqual(service.review(self.p,'rollback',key,True)['status'],'rolled_back')
        self.submit('diagnose\topenai\t-\tprinter\twarn\tpaper_out=1')
        self.assertNotIn('đã kiểm chứng',self.state())
    def test_failure_memory(self):
        key=self.case();service.review(self.p,'approve',key,True)
        service.review(self.p,'fail',key,True);self.s=self.make();self.case()
        self.assertTrue(self.remote.calls[-1]['failed_hashes']);self.assertIn('Bỏ qua',self.state())
    def test_reject_code(self):
        self.remote.answers=[{'answer':'Không chạy.','code':'open("abc")','title':'Không chấp thuận'}]
        self.send();self.assertIn('Bỏ qua',self.state());self.assertNotIn('abc',self.state())
    def test_peer(self):
        for uid,flags in ((105,0),(0,socket.MSG_TRUNC),(0,socket.MSG_CTRUNC)):
            class Fake:
                def recvmsg(self,*a):
                    return b'refresh\topenai',[(socket.SOL_SOCKET,socket.SCM_CREDENTIALS,struct.pack('3i',12,uid,42))],flags,None
            with patch('service.threading.Thread') as thread:
                self.s.receive(Fake());thread.assert_not_called()
    def test_unknown_probe(self):self.assertEqual(core.gather('arbitrary'),{})
