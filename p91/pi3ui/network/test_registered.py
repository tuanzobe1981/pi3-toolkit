import unittest
from unittest.mock import Mock
import registered as r

class Integration(unittest.TestCase):
    def setUp(self):
        self.c={'MachineId':r.IDENTITY}
        self.a=Mock()
        self.a.post.return_value={'ok':True,'machine_id':r.IDENTITY}
        self.a.report.return_value={'machine_id':r.IDENTITY,'info':{'addresses':[
          {'interface':'wlan0','ip':'192.0.2.55'},{'interface':'eth0','ip':'192.0.2.45'},
          {'interface':'lo','ip':'127.0.0.1'},{'interface':'tmp','ip':'192.168.4.1'}]}}
        self.d={'version':1,'primary':{'interface':'eth0','address':'192.0.2.45'},'interfaces':[
           {'name':'wlan0','ipv4':['192.0.2.55']},{'name':'eth0','ipv4':['192.0.2.45']}]}
    def test_ordered(self):
        self.assertTrue(r.report(self.d,self.a,self.c))
        cfg,endpoint,doc=self.a.post.call_args.args
        self.assertIs(cfg,self.c);self.assertEqual(endpoint,'/api/report')
        self.assertEqual([k['interface'] for k in doc['info']['addresses']],['eth0','wlan0'])
    def test_negative_ack(self):
        for answer in ({'ok':False},{'ok':True,'machine_id':'other'},{'ok':True},{}):
            self.a.post.return_value=answer
            self.assertFalse(r.report(self.d,self.a,self.c))
    def test_changed(self):
        self.d['interfaces'][0]['ipv4']=['192.0.2.80']
        with self.assertRaises(ValueError):r.report(self.d,self.a,self.c)
        self.a.post.assert_not_called()
    def test_identity(self):
        with self.assertRaises(ValueError):r.report(self.d,self.a,{'MachineId':'other'})
        self.a.post.assert_not_called()
