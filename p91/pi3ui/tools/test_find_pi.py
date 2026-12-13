"""Offline tests with synthetic machine records."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
TOOL=Path(__file__).with_name("find-pi.py")


class FindPi(unittest.TestCase):
    def invoke(self, obj, status=0):
        data=obj if isinstance(obj,bytes) else json.dumps(obj,ensure_ascii=False).encode()
        p=subprocess.run([sys.executable,"-B",str(TOOL)],input=data,capture_output=True)
        self.assertEqual(p.returncode,status)
        self.assertEqual(p.stderr,b'')
        self.assertNotIn(b"SECRET",p.stdout)
        self.assertNotIn(b"10.0.20.",p.stdout)
        return json.loads(p.stdout)

    def test_gateway(self):
        r=self.invoke([{"id":"a1","name":"Phòng khách","computer_name":"RaspBERRyPi",
                        "addresses":["10.0.20.8"],"enrollment":"SECRET"}])
        self.assertEqual(r,dict(status="candidate",candidates=[dict(id="a1",name="Phòng khách")]))

    def test_nested_model(self):
        uid='aa000000-0000-0000-0000-000000000001'
        r=self.invoke({"result":{"machines":[{"id":uid,"effective_name":"Màn hình",
            "info":{"hardware":{"model":"Raspberry Pi 3 Model B Plus Rev 1.3"}},"tunnel":{"online":True}}]}})
        self.assertEqual(r["candidates"],[dict(id=uid,name="Màn hình",online=True)])

    def test_multiple(self):
        r=self.invoke([{"name":"Pi3","id":1,"online":False},{"display_name":"RPI-3B+","machine_id":"p2","fleet_status":"normal"},
                       {"name":"RasPi","id":"p3"},{"name":"Raspbery pi 3","id":"p4"}])
        self.assertEqual(r["status"],"multiple")
        self.assertEqual(len(r["candidates"]),4)
        self.assertFalse(r["candidates"][0]["online"])
        self.assertTrue(r["candidates"][1]["online"])

    def test_exclusions(self):
        rows=[{"name":n} for n in ("Laptop","API3","Printer","Orange Pi","BananaPi","Spin","Xeon")]
        rows+=[{"name":"Pi","revoked":True},{"name":"Pi","archived_at":"today"},
               {"os":"Linux","department":"Pi","addresses":["10.0.20.1"]}]
        self.assertEqual(self.invoke({"machines":rows}),dict(status="none",candidates=[]))

    def test_redaction(self):
        names=["Pi SECRET","Pi 10.0.20.1","Pi token=SECRET","Pi\nSECRET","Pi SSH user@localhost",
               "Pi http://localhost/","Pi example.com","Pi mật khẩu SECRET"]
        r=self.invoke([{"name":n,"id":"sk-SECRET","info":{"password":"SECRET"}} for n in names])
        self.assertEqual(r["candidates"],[{"name":None,"id":None}]*len(names))

    def test_invalid_input(self):
        for blob in (b'SECRET bad JSON',b'{"password":"SECRET"}', b'\xff'):
            self.assertEqual(self.invoke(blob,2),dict(status="invalid_input",candidates=[]))


if __name__=="__main__":
    unittest.main()
