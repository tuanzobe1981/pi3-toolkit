#!/usr/bin/env python3
"""Off-Pi R3 test. Run as an ordinary user with python3 -I -B test_grant.py."""
from pathlib import Path
import os, subprocess, sys, tempfile, time, unittest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'p91'))
from connect.state import Store, Pairing, Error

CPP = r"""
#include "grant-local.h"
#include <cstdio>
#include <cassert>
static void reap(int code){
    pid_t other=fork();
    assert(other>=0);
    if(!other)_exit(42);
    phonegrant::child=fork();
    assert(phonegrant::child>=0);
    if(!phonegrant::child){if(code<0)sleep(5);_exit(code);}
    phonegrant::deadline=code<0?0:time(nullptr);
    int got=0;
    for(int i=0;i<1000&&!got;i++){got=phonegrant::poll();usleep(1000);}
    assert(got==(code==0?1:-1)&&!phonegrant::poll()&&phonegrant::child<0);
    int status;
    assert(waitpid(other,&status,0)==other&&WIFEXITED(status)&&WEXITSTATUS(status)==42);
}
int main(){
    const char*id="abcdef0123456789";
    assert(phonegrant::valid(id));
    assert(!phonegrant::valid(nullptr)&&!phonegrant::valid("abc")&&!phonegrant::valid("ABCDEF0123456789"));
    assert(!phonegrant::start("bad"));
    if(geteuid()!=0)assert(!phonegrant::start(id));
    reap(0);reap(1);reap(-1);
    fputs(phonegrant::update,stdout);
}
"""

class Grant(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.getuid():
            raise RuntimeError('Run tests as a non-root account')
        with tempfile.TemporaryDirectory() as folder:
            out = str(Path(folder)/'test')
            subprocess.run(['g++','-I',str(ROOT/'p91/pi3ui'),'-std=c++17','-O2','-Wall','-Wextra',
                            '-Werror','-fno-rtti','-fno-exceptions','-x','c++','-','-o',out],
                            input=CPP,text=True,check=True)
            cls.script = subprocess.check_output([out],text=True,timeout=8)
            assert cls.script.count("home='/var/lib/pi-connect'")==1

    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home=Path(folder.name)
        self.path=self.home/'events.db'
        self.code=self.script.replace("home='/var/lib/pi-connect'",'home='+repr(str(self.home)))
        self.assertNotIn('/var/lib/pi-connect',self.code)
        old=os.umask(0o077)
        self.addCleanup(os.umask,old)
        self.store=Store(self.home)
        self.addCleanup(self.store.close)
        self.pair=Pairing(self.store,'0123456789abcdef')

    def pair_old(self,saved):
        self.pair.arm()
        addr='192.0.2.42'
        item=self.pair.start({'name':'Phone'},addr)
        uid=item['id']
        self.pair.approve(uid,saved,saved,False)
        token=self.pair.finish(dict(id=uid,code=self.pair.pending['code']),addr)['token']
        self.assertEqual((uid,False),self.pair.check(token))
        with self.assertRaises(Error) as failure:
            self.pair.check(token,True)
        self.assertEqual(403,failure.exception.status)
        return uid,token

    def grant(self,uid):
        run=subprocess.run(['/usr/bin/python3','-I','-B','-S','-c',self.code,uid],
                           capture_output=True,timeout=4)
        self.assertEqual(b'',run.stdout)
        return run.returncode==0

    def test_live_acl_and_restart(self):
        uid,token=self.pair_old(False)
        other,key=self.pair_old(True)  # same name, different id
        self.assertTrue(self.grant(uid))
        self.assertEqual((uid,True),self.pair.check(token,True))
        self.assertEqual((other,False),self.pair.check(key))
        self.assertFalse(self.grant(uid))
        self.assertTrue(self.grant(other))
        self.assertEqual([0,1],[item['saved'] for item in self.pair.list()])
        self.store.close()
        fresh=Store(self.home)
        self.addCleanup(fresh.close)
        paired=Pairing(fresh,'0123456789abcdef')
        self.assertEqual((other,True),paired.check(key,True))
        with self.assertRaises(Error): paired.check(token)

    def test_revocation_and_input(self):
        uid,token=self.pair_old(True)
        for bad in ('',uid+'0',uid+'\n',"' OR 1=1 --",uid[:-1]+'G'):
            self.assertFalse(self.grant(bad))
        self.assertEqual((uid,False),self.pair.check(token))
        self.pair.revoke(uid)
        self.assertFalse(self.grant(uid))
        self.assertEqual([],self.pair.list())

    def test_locked_database(self):
        uid,token=self.pair_old(False)
        self.store.sql('BEGIN IMMEDIATE')
        try:self.assertFalse(self.grant(uid))
        finally:self.store.sql('ROLLBACK')
        self.assertEqual((uid,False),self.pair.check(token))

    def test_path_guards(self):
        uid,token=self.pair_old(True)
        self.path.chmod(0o644)
        self.assertFalse(self.grant(uid))
        self.path.chmod(0o600)
        self.store.close()
        self.path.rename(self.home/'live.db')
        self.assertFalse(self.grant(uid))
        self.assertFalse(self.path.exists())
        self.path.symlink_to(self.home/'live.db')
        self.assertFalse(self.grant(uid))

if __name__=='__main__':
    unittest.main(verbosity=2)
