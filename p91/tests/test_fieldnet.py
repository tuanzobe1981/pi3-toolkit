"""NM + DHCP transaction tests with a fake bus. No OS or network changes."""
from pathlib import Path
import sys
import unittest
import time
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from connect import fieldnet as N

def info(name,role,ip):
    return dict(ifname=name,role=role,mac='02:01:03:04:05:06',default=role=='usb_wifi',link=True,ipv4=[ip] if ip else [])

def state():
    return dict(network=[info('rf5','builtin_wifi',''),info('radio8','usb_wifi','192.168.1.6/24'),
                         info('onboard6','builtin_lan','192.168.50.5/24')],
                route='radio8',conflicts=[])

class Net(unittest.TestCase):
    def test_ap_ranges(self):
        self.assertEqual(N.subnet(state(),[]),'192.168.71.0/24')
        self.assertEqual(N.subnet(state(),[dict(dst='192.168.0.0/16')]),'172.27.98.0/24')
        self.assertRaises(N.Refuse,N.subnet,state(),[dict(dst='0.0.0.0/1'),dict(dst='128.0.0.0/1')])
    def test_roles(self):
        s=state()
        self.assertEqual(N.choose(s,'uplink')['ifname'],'radio8')
        self.assertRaises(N.Refuse,N.choose,s,'ap','radio8')
        s['network'].append(info('radio9','usb_wifi',''))
        self.assertRaises(N.Refuse,N.choose,s,'uplink')
        self.assertEqual(N.choose(s,'uplink','radio9')['ifname'],'radio9')
    def test_guard(self):
        for row in ('0 0 127.0.0.1:22 127.0.0.1:2100','0 0 a:123 b:222 users:(("sshd-session",pid=8,fd=5))','bad'):
            with patch.object(N,'run',return_value=row),patch.object(Path,'exists',return_value=False):
                self.assertRaises(N.Refuse,N._guard,state(),'ap','rf5','')
    def test_peer(self):
        with patch.object(N.hw,'ip_rows',return_value=[dict(dev='rf5')]),patch.object(Path,'exists',return_value=False):
            self.assertRaises(N.Refuse,N._guard,state(),'ap','rf5','192.168.2.1')
    def test_sharing(self):
        table='pc90_'+'1'*16
        data=N._filter('radio8','usb1',table,'192.168.50.0/24')
        for clause in ('iifname "radio8" drop','oifname "radio8" drop','ip saddr 192.168.50.0/24','172.16.0.0/12'):
            self.assertIn(clause,data)
        self.assertRaises(N.Refuse,N._filter,'wifi bad','usb0',table,'192.168.50.0/24')
    def test_scan(self):
        lines='52:WPA2:Acme:lab\n11:WPA2:Acme:lab\n50::abc\n80::\n1000::bad\n'
        with patch.object(N.hw,'network_snapshot',return_value=state()),patch.object(N,'run',return_value=lines):
            self.assertEqual([i['ssid'] for i in N.scan('')['networks']],['Acme:lab','abc'])

class Transaction(unittest.TestCase):
    def mocked(self,mod,name,**kw):
        p=patch.object(mod,name,**kw);self.addCleanup(p.stop);return p.start()
    def setUp(self):
        self.snap=state()
        self.mocked(N.os,'geteuid',return_value=0)
        self.mocked(N.os,'access',return_value=True)
        self.mocked(N,'saved',return_value={})
        self.save=self.mocked(N,'save')
        self.mocked(N,'_guard')
        self.mocked(N.hw,'ip_rows',return_value=[])
        self.mocked(N.hw,'network_snapshot',return_value=self.snap)
        self.mocked(N.hw,'read',return_value='0')
        self.run=self.mocked(N,'run',return_value='')
        self.bus=self.mocked(N,'Bus').return_value
        self.bus.create.return_value=('object',{})
        self.bus.current.return_value=True
        self.dns=self.mocked(N,'_dns_start')
        self.stop=self.mocked(N,'_dns_stop')
        for name,v in [('_plans',{}),('_live',{}),('_pending',None),('_dns',{})]:
            p=patch.object(N,name,v);p.start();self.addCleanup(p.stop)
    def api(self,op,**data):return N.handle(dict(op=op,**data))
    def join(self,**kw):
        return self.api('plan',mode='uplink',ssid='Home',password='Fake-example-012',**kw)
    def test_credentials(self):
        self.assertRaises(ValueError,self.api,'plan',mode='uplink',ssid='X',password='s')
        self.assertRaises(ValueError,self.api,'plan',mode='uplink',ssid='\nTest',password='password')
        self.assertRaises(ValueError,self.api,'plan',mode='ap',share=True,remember=True)
        a=self.api('plan',mode='ap')
        self.assertTrue(a['ssid'].startswith('PI3-TOOL-'))
        self.assertGreater(len(a['password']),8)
        self.assertNotIn(a['password'],a['summary'])
        self.assertNotIn('Fake-example',repr(self.join()))
        self.bus.create.assert_not_called()
    def test_replay(self):
        plan=self.join()['plan']
        p=self.api('apply',plan=plan)
        self.assertRaises(ValueError,self.api,'apply',plan=plan)
        self.assertRaises(ValueError,self.api,'confirm',pending='wrong')
        self.bus.finish.assert_not_called()
        self.api('confirm',pending=p['pending'])
        self.assertRaises(ValueError,self.api,'apply',plan=plan)
        self.bus.finish.assert_called_once()
        self.bus.persist.assert_not_called()
        self.assertFalse(self.save.called)
    def test_stale(self):
        plan=self.join()['plan']
        self.snap['network'][1]['mac']='02:00:00:00:00:01'
        self.assertRaises(ValueError,self.api,'apply',plan=plan)
        self.bus.create.assert_not_called()
    def test_guard_rollback(self):
        uid=self.join()['plan']
        self.bus.create.side_effect=RuntimeError
        self.assertRaises(ValueError,self.api,'apply',plan=uid)
        self.bus.rollback.assert_called_once()
        self.bus.finish.assert_not_called()
    def test_confirm_persist(self):
        p=self.api('apply',plan=self.join(remember=True)['plan'])
        self.api('confirm',pending=p['pending'])
        self.bus.persist.assert_called_once()
        self.save.assert_called_once()
        self.assertNotIn('Fake-example',repr(self.save.call_args))
        self.assertNotIn('password',repr(self.save.call_args))
    def test_volatile_wifi_replug(self):
        p=self.api('apply',plan=self.join()['plan'])
        self.api('confirm',pending=p['pending'])
        self.assertRaises(ValueError,self.join)
        self.bus.current.return_value=False
        N._tick()
        self.assertTrue(self.join()['plan'])
        self.bus.remove.assert_not_called()
    def test_timeout(self):
        self.api('apply',plan=self.join()['plan'])
        N._pending['until']=time.monotonic()-2
        N._tick()
        self.bus.rollback.assert_called_once()
        self.assertIsNone(N._pending)
    def test_cable_overlap_after_dhcp(self):
        def connect(*args):
            self.snap['conflicts']=['duplicate']
            return ('a',{})
        self.bus.create.side_effect=connect
        self.assertRaises(ValueError,self.api,'apply',plan=self.join()['plan'])
        self.bus.rollback.assert_called_once()
    def test_explicit_cancel(self):
        p=self.api('apply',plan=self.join()['plan'])
        self.api('rollback',pending=p['pending'])
        self.bus.rollback.assert_called_once()
    def test_ap(self):
        def create(r,uid):
            self.snap['network'][0]['ipv4']=['192.168.71.1/24'];return ('a',{})
        self.bus.create.side_effect=create
        p=self.api('apply',plan=self.api('plan',mode='ap')['plan'])
        self.dns.assert_called_once()
        self.run.assert_not_called()
        self.api('rollback',pending=p['pending'])
        self.stop.assert_called_once()
    def test_no_edits_non_owned(self):
        self.assertRaises(ValueError,self.api,'stop',mode='ap',ifname='rf5')
        self.bus.remove.assert_not_called()

if __name__=='__main__':unittest.main()
