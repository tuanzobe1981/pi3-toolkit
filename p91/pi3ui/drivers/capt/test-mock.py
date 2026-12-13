"""Offline CUPS protocol fixture with synthetic inputs only. GPL-3.0-only."""
import socket,subprocess,sys,struct,os,pathlib,time,select,tempfile
def require(test,msg):
    if not test: raise RuntimeError(msg)
def test(model,case,rows):
    side,lhs=socket.socketpair()
    back,rhs=socket.socketpair()
    side.settimeout(4.0)
    device=('MFG:Canon;MDL:'+model+';SERIALNUMBER:PRIVATE;').encode()
    src=subprocess.check_output([sys.argv[1],str(rows)])
    if case=='empty': src=b'RaS2'
    with tempfile.TemporaryFile() as raster, tempfile.TemporaryFile() as error:
        raster.write(src)
        raster.seek(0)
        launcher='import os,sys; a,b=map(int,sys.argv[1:3]); os.dup2(b,3); os.dup2(a,4); os.execvp(sys.argv[3],sys.argv[3:])'
        p=subprocess.Popen([sys.executable,'-I','-B','-c',launcher,str(lhs.fileno()),str(rhs.fileno()),*sys.argv[2:],'1','test','synthetic','1',''],pass_fds=(lhs.fileno(),rhs.fileno()),stdin=raster,stdout=subprocess.PIPE,stderr=error)
        lhs.close()
        rhs.close()
        frames=[]
        buf=b''
        end=time.monotonic()+20
        try:
            while time.monotonic()<end:
                ready=select.select([side,p.stdout],[],[],1)[0]
                if p.stdout in ready:
                    data=os.read(p.stdout.fileno(),65536)
                    if not data:break
                    buf+=data
                    while len(buf)>=4:
                        cmd,n=struct.unpack('<HH',buf[:4])
                        require(n>=4,'Invalid frame')
                        if len(buf)<n:break
                        buf=buf[n:]
                        frames.append(cmd)
                        if cmd not in (0xd0a9,0xc0a0,0xc0a4):
                            payload=bytes(40) if cmd in (0xe0a0,0xa0a8) else bytes(2)
                            if cmd==0xa2a0 and case!='short': payload=b'\x00\x00\x01\x00'
                            back.sendall(struct.pack('<HH',cmd,len(payload)+4)+payload)
                if side in ready:
                    msg=side.recv(4,socket.MSG_WAITALL)
                    if not msg: break
                    cmd,st,n=struct.unpack('>BBH',msg)
                    require(cmd in (2,4) and n==0,'Unexpected side channel command')
                    payload=device if cmd==4 else b''
                    side.sendall(struct.pack('>BBH',cmd,1,len(payload))+payload)
            status=p.wait(timeout=3)
            error.seek(0)
            log=error.read()
            require(b'PRIVATE' not in log, 'Logged a synthetic ID')
            if case=='ok':
                require(status==0 and frames[-1:]==[0xe0a9] and 0xe0a7 in frames and frames.count(0xc0a0)>=1, str(log[-700:]))
                require((b'experimental' in log)==(model=='LBP3000'),'Model classification')
            else:
                require(status==1 and 0xe0a7 not in frames and 0xc0a0 not in frames and b'ERROR:' in log,str(log[-400:]))
            print(f'PASS {model} {case} | filter status {status}, simulated data frames {frames.count(0xc0a0)}',flush=True)
        finally:
            if p.poll() is None:p.kill();p.wait()
            side.close()
            back.close()
            p.stdout.close()
if __name__=='__main__':
    require(len(sys.argv)>=3,'Usage: test-mock.py fixture [qemu-arm -L sysroot] path/to/rastertopi3capt')
    for m,s,n in [('LBP2900','ok',70),('LBP3000','ok',70),('LBP3010/LBP3018/LBP3050','ok',160),('UNKNOWN','unknown',70),('LBP2900','empty',70),('LBP2900','short',70),('LBP2900','malformed',0)]:
        test(m,s,n)
