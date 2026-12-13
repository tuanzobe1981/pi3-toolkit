"""Synthetic snapshots and fake adapter. No agent access, dispatcher or network calls."""
import json
import subprocess
import unittest
from unittest.mock import patch
import report_ip as r


def dev(name, *values, up=True):
    return dict(ifname=name,flags=['UP','LOWER_UP'] if up else ['NO-CARRIER'],
                addr_info=[dict(family='inet',scope='global',local=x) for x in values])


def pack(items,routes=()):
    return r.payload(items,routes,kind=lambda n:{'eth0':'lan','wlan0':'wifi'}.get(n))


def route(name,metric):
    return dict(dst='default',metric=metric,dev=name)


wifi=dev('wlan0','192.168.12.20')
lan=dev('eth0','10.1.2.3')
both=pack([wifi,lan],[route('wlan0',600),route('eth0',100)])
wireless=pack([wifi],[route('wlan0',600)])
wired=pack([lan],[route('eth0',100)])


class AddressReport(unittest.TestCase):
    def setUp(self):
        self.r=r.Reporter()
        self.sent=[]
        self.ack=True

    def send(self,data):
        self.sent.append(data)
        return self.ack

    def tick(self,now,state=wireless):
        self.r.step(now,lambda:state,self.send)

    def test_dual_routes(self):
        self.assertEqual([d['name'] for d in both['interfaces']],['eth0','wlan0'])
        self.assertEqual(both['primary']['interface'],'eth0')
        self.tick(0,both)
        self.tick(16,pack([lan,wifi],[route('eth0',500),route('wlan0',200)]))
        self.assertEqual(self.sent[-1]['primary']['interface'],'wlan0')
        self.assertEqual(len(self.sent),2)

    def test_exclude_ap_aliases_and_link_local(self):
        items=[dev('lo','127.0.0.1'),dev('wlan0','192.168.4.1','169.254.9.9'),
               dev('tun0','10.2.3.4'),dev('eth0','10.1.1.1',up=False),
               dev('eth0','0.0.0.0','127.0.0.2','ff02::1','not-an-address','224.0.0.251')]
        self.assertEqual(pack(items)['interfaces'],[])
        self.tick(0,pack(items))
        self.assertFalse(self.sent)

    def test_boot_and_coalesce_same_ip(self):
        self.tick(0)
        self.tick(16)
        self.assertEqual(len(self.sent),1)
        self.r.event(18)
        self.r.event(18.2)
        self.tick(18.3)
        self.assertEqual(len(self.sent),1)
        self.tick(18.6)
        self.assertEqual(self.sent,[wireless,wireless])

    def test_no_starvation(self):
        for x in range(11):
            now=x/10
            self.r.event(now)
            self.tick(now)
        self.assertEqual(len(self.sent),1)

    def test_failure_backoff_and_new_event(self):
        self.ack=False
        self.tick(0)
        self.tick(1.9)
        self.tick(2)
        self.assertEqual(len(self.sent),2)
        self.tick(6)
        self.assertEqual(len(self.sent),2)
        self.ack=True
        self.r.event(6)
        self.tick(6.5,both)
        self.assertEqual(self.sent[-1],both)
        self.assertFalse(self.r.pending)

    def test_offline_reconnect(self):
        self.tick(0)
        self.r.event(1)
        self.tick(1.5,pack([]))
        self.assertTrue(self.r.pending)
        self.tick(4,pack([]))
        self.r.event(6)
        self.tick(6.4,wired)
        self.assertEqual(self.sent,[wireless,wired])
        self.assertFalse(self.r.pending)

    def test_lease_renew_no_dispatcher(self):
        self.tick(0)
        self.tick(16,pack([dev('wlan0','192.168.12.21')]))
        self.assertEqual(len(self.sent),2)
        self.tick(32,pack([dev('wlan0','192.168.12.21')]))
        self.assertEqual(len(self.sent),2)

    def test_snapshot_error(self):
        self.r.step(0,lambda:(_ for _ in ()).throw(OSError()),self.send)
        self.assertTrue(self.r.pending)
        self.assertFalse(self.sent)
        self.tick(2)
        self.assertEqual(self.sent,[wireless])

    def test_payload_is_minimal(self):
        obj=pack([dict(wifi,ssid='private',key='private',hostname='private')])
        self.assertNotIn('private',json.dumps(obj))
        self.assertEqual(set(obj),{'version','primary','interfaces'})
        self.assertIsNone(obj['primary'])

    def test_untrusted_adapter(self):
        with patch.object(r,'trusted_adapter',return_value=False),patch.object(subprocess,'Popen') as spawn:
            self.assertFalse(r.deliver(both))
            spawn.assert_not_called()

    def test_fixed_adapter_and_ack(self):
        with patch.object(r,'trusted_adapter',return_value=True),patch.object(subprocess,'Popen') as spawn:
            child=spawn.return_value.__enter__.return_value
            child.returncode=7
            self.assertFalse(r.deliver(both))
            child.returncode=0
            self.assertTrue(r.deliver(wired))
            self.assertEqual(spawn.call_args.args,(['/etc/pi3ui/report-ip-registered'],))
            self.assertEqual(json.loads(child.communicate.call_args.args[0]),wired)
            self.assertEqual(spawn.call_args.kwargs['stderr'],subprocess.DEVNULL)
            self.assertEqual(spawn.call_args.kwargs['stdout'],subprocess.DEVNULL)

    def test_timeout(self):
        with patch.object(r,'trusted_adapter',return_value=True),patch.object(subprocess,'Popen') as spawn,patch.object(r.os,'killpg') as cleanup:
            child=spawn.return_value.__enter__.return_value
            child.communicate.side_effect=subprocess.TimeoutExpired('fake',9)
            self.assertFalse(r.deliver(wired))
            cleanup.assert_called_once()
            child.wait.assert_called_once()


if __name__=='__main__':unittest.main()
