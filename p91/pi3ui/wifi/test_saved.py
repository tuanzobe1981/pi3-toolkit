"""Tests with synthetic profiles. No live NetworkManager, files, sockets or radios."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
import uuid
import nm_backend as nm
from test_wifi import FakeNM,FakePortal,HOME
from wifi import GRACE,Service,parse_command

def dummy(i,name='Tên mạng',kind='wpa-psk',auto=True):
    obj={'connection':{'uuid':str(uuid.UUID(int=i)),'type':'802-11-wireless','autoconnect':auto},
         '802-11-wireless':{'ssid':name.encode()}}
    if kind!='open':obj['802-11-wireless-security']={'key-mgmt':kind}
    return obj

class Profiles(unittest.TestCase):
    def setUp(self):
        self.n=nm.Network.__new__(nm.Network)
        self.a=nm.profile(dummy(42),True)
        self.b=nm.profile(dummy(43))
        self.c=nm.profile(dummy(44,kind='open',auto=False))
        self.items=[self.a,self.b,self.c]
        self.n.profiles=lambda:self.items

    def test_filters(self):
        for key,value in [('interface-name','wlan1'),('type','bridge'),('controller','bridge0'),
                          ('permissions',['user:other:']),('uuid','bad')]:
            d=dummy(1);d['connection'][key]=value
            self.assertIsNone(nm.profile(d))
        for key,value in [('mode','ap'),('mode','mesh'),('mode','adhoc'),('ssid',b'x'*33),
                          ('ssid',b'a\nb'),('ssid',b'\xff'),('ssid',b''),('mac-address',bytes(6))]:
            d=dummy(1);d['802-11-wireless'][key]=value
            self.assertIsNone(nm.profile(d))
        self.assertEqual(nm.profile(dummy(1,' x ')).ssid,' x ')

    def test_persisted_only(self):
        n=nm.Network.__new__(nm.Network);n.device='/device'
        n.prop=Mock(side_effect=['/active','/saved','00:11:22:33:44:55'])
        obj={name:Mock() for name in ('/saved','/volatile','/unsaved','/run','/ap')}
        settings=Mock();settings.ListConnections.return_value=list(obj)
        for name,x in obj.items():
            x.GetAll.return_value=dict(Unsaved=name=='/unsaved',Flags=4 if name=='/volatile' else 0,
                                        Filename=('/run/' if name=='/run' else '/etc/')+'net')
            x.GetSettings.return_value=dummy(1)
        obj['/ap'].GetSettings.return_value['802-11-wireless']['mode']='ap'
        n.api=lambda path,_:settings if path==nm.ROOT+'/Settings' else obj[path]
        self.assertEqual(n.profiles(),[nm.profile(dummy(1),True)])
        for p in ('/volatile','/run','/unsaved'):obj[p].GetSettings.assert_not_called()

    def test_grouping(self):
        rows=self.n.remembered()
        self.assertEqual(rows,[[self.a,self.b],[self.c]])

    def test_defaults_and_preference(self):
        self.assertTrue(nm.desired_autoconnect(dummy(10),[]))
        self.assertFalse(nm.desired_autoconnect(dummy(11,kind='open'),[]))
        self.assertFalse(nm.desired_autoconnect(dummy(12),[replace(self.a,auto=False)]))
        self.assertTrue(nm.desired_autoconnect(dummy(13,kind='open'),[replace(self.c,auto=True)]))
        self.assertTrue(nm.desired_autoconnect(dummy(14),[self.c]))

    def test_update_all_matches(self):
        def apply(uid,auto):
            self.items=[replace(x,auto=auto) if x.uid==uid else x for x in self.items]
        with patch.object(nm,'set_auto',side_effect=apply) as cmd:
            self.n.update_auto(self.a.uid,False)
            self.assertEqual(cmd.call_count,2)
            self.assertFalse(any(x.auto for x in self.items))
            self.n.update_auto(self.c.uid,True)
            self.assertEqual([x.auto for x in self.items],[False,False,True])
            self.assertTrue(self.items[0].active)

    def test_no_unlisted_uuid(self):
        with patch.object(nm,'command') as run:
            for unsafe in ('-x',self.b.uid,str(uuid.UUID(int=250))):
                with self.assertRaises(ValueError):self.n.update_auto(unsafe,True)
            run.assert_not_called()

    def test_verification_and_rollback(self):
        with patch.object(nm,'command') as run:
            with self.assertRaises(RuntimeError):self.n.update_auto(self.a.uid,False)
            self.assertEqual(run.call_count,4)
            for call,uid,flag in zip(run.call_args_list,[self.a.uid,self.b.uid,self.b.uid,self.a.uid],
                                      ['no','no','yes','yes']):
                self.assertEqual(call.args[0],['nmcli','--wait','3','connection','modify','uuid',uid,
                                                'connection.autoconnect',flag])

    def test_commit_prior_off(self):
        self.n.profiles=lambda:[replace(self.a,auto=False)]
        d=Mock();d.Boolean=bool;d.Int32=d.UInt32=int;d.Dictionary=lambda val,**kw:val
        self.n.d=d
        self.n.api=Mock()
        obj=nm.Owned('/trial','/active',dummy(20))
        self.n.commit(obj)
        self.assertFalse(obj.data['connection']['autoconnect'])
        self.n.api.assert_called_once_with('/trial',nm.CONN)
        self.n.api.return_value.Update2.assert_called_once()


class SavedService(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder=Path(d.name)
        self.net=FakeNM();self.local=Mock();self.t=0
        self.s=Service(self.net,FakePortal,self.folder,lambda _: '',lambda:[],lambda *_:b'QR',
                       lambda:self.t,self.local)
        self.item=nm.profile(dummy(12,' X ',kind='open',auto=False),True)
        self.net.profiles=lambda:[self.item]
        self.net.remembered=lambda:nm.groups(self.net.profiles())
        self.path=self.folder/'saved'

    def tick(self,data=b'',wait=1):
        self.t+=wait
        self.local.poll.return_value=parse_command(data)
        self.s.step()

    def test_packet(self):
        self.assertEqual(parse_command(b'saved'),('saved',None))
        uid=self.item.uid
        self.assertEqual(parse_command(('auto '+uid+' 1').encode()),('auto',(uid,True)))
        for s in ['saved ','auto '+uid+' 2','auto '+uid.upper()+' 0','auto '+uid+' 0\n',
                  'auto bad 0','auto '+uid+'  1','auto '+uid+' 1 extra']:
            self.assertIsNone(parse_command(s.encode()))

    def test_file_preserves_spaces(self):
        self.tick()
        self.assertFalse(self.path.exists())
        self.tick(b'saved')
        self.assertEqual(self.path.read_text(),'ready\n'+self.item.uid+' 0 1 1  X \n')
        self.assertEqual(self.path.stat().st_mode&0o777,0o600)
        self.net.update_auto=Mock(return_value=[[replace(self.item,auto=True)]])
        self.tick(('auto '+self.item.uid+' 1').encode())
        self.net.update_auto.assert_called_once_with(self.item.uid,True)
        self.assertEqual(self.path.read_text(),'updated\n'+self.item.uid+' 1 1 1  X \n')
        self.assertEqual(self.net.current,HOME)
        self.assertEqual(self.net.log,[])

    def test_cap_and_error(self):
        self.net.profiles=lambda:[nm.profile(dummy(i,str(i)),i==112) for i in range(1,115)]
        self.tick(b'saved')
        rows=self.path.read_text().splitlines()
        self.assertEqual(len(rows),97)
        self.assertTrue(rows[1].endswith(' 1 1 0 112'))
        self.net.remembered=Mock(side_effect=OSError('private'))
        self.tick(b'saved')
        self.assertEqual(self.path.read_text(),'error\n')

    def test_no_automatic_ap_with_remembered_auto_but_manual_allowed(self):
        self.net.current=nm.Link(True)
        self.net.profiles=lambda:[replace(self.item,auto=True)]
        self.tick();self.tick(wait=GRACE+2)
        self.assertEqual(self.net.log,[])
        (self.folder/'request').write_text('start\n')
        self.tick()
        self.assertEqual(self.net.log,['/ap'])

    def test_automatic_ap_with_auto_off(self):
        self.net.current=nm.Link(True)
        self.tick();self.tick(wait=GRACE+2)
        self.assertEqual(self.net.log,['/ap'])

    def test_failure_to_read_profile_does_not_seize_network(self):
        self.net.current=nm.Link(True)
        self.net.profiles=Mock(side_effect=RuntimeError)
        self.tick();self.tick(wait=GRACE+2)
        self.assertEqual(self.net.log,[])

    def test_commit_failure_restores_previous(self):
        self.net.commit=Mock(side_effect=OSError('private'))
        self.tick(b'join\ntest\n12345678');self.tick();self.tick()
        self.assertEqual(self.net.current,HOME)
        self.assertEqual(self.net.saved,[])
        self.assertEqual(self.s.state,'error')


if __name__=='__main__':unittest.main()
