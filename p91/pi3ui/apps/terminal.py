"""Local command line. Never parse model output, history or control sequences as commands."""
import os, re, subprocess, selectors, time, textwrap, shlex, signal, resource
COMMANDS = ('','','uptime','free -h','df -h /','ip -br addr','ip route','lsusb',
            'systemctl --failed --no-pager','uname -a','lsblk','date')
def classify(body,code):
    if code==124:return 5
    for k,pat in [(1,'permission denied|not permitted|access denied'),(2,'not found|no such file'),
                  (3,'no space left|disk full'),(4,'read-only file system'),(5,'timed out|interrupted'),
                  (6,'network is unreachable|name resolution|could not resolve|no route to host'),
                  (7,'input/output error|i/o error')]:
        if re.search(pat,body,re.I):return k
    return 0

def limits():
    for r,n in [(resource.RLIMIT_CORE,0),(resource.RLIMIT_NOFILE,128),(resource.RLIMIT_NPROC,32),
                (resource.RLIMIT_AS,192*1024*1024),(resource.RLIMIT_CPU,12),(resource.RLIMIT_FSIZE,8*1024*1024)]:
        _,hard=resource.getrlimit(r)
        if hard!=resource.RLIM_INFINITY:n=min(n,hard)
        resource.setrlimit(r,(n,n))

def execute(line,cwd):
    # Exec a program as the already unprivileged worker. No shell expansion, pipeline or sudo.
    try:argv=shlex.split(line)
    except ValueError:return 2,'Lỗi dấu nháy.',cwd
    if not argv:return 0,'',cwd
    if argv[0]=='cd' and len(argv)<=2:
        folder=os.path.realpath(os.path.join(cwd,argv[1] if len(argv)==2 else '/'))
        if os.path.isdir(folder) and os.access(folder,os.X_OK):return 0,folder,folder
        return 1,'No such file or permission denied',cwd
    try:
        p=subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,cwd=cwd,
                stdin=subprocess.DEVNULL,close_fds=True,preexec_fn=limits,env=dict(PATH='/usr/bin:/usr/sbin:/bin:/sbin',
                HOME='/nonexistent',LC_ALL='C.UTF-8',TERM='dumb',SYSTEMD_PAGER='cat',SYSTEMD_COLORS='0'))
    except FileNotFoundError:return 127,'Command not found',cwd
    except PermissionError:return 126,'Permission denied',cwd
    except OSError:return 1,'Không mở được chương trình.',cwd
    buf=bytearray();end=time.monotonic()+14
    with p.stdout,selectors.DefaultSelector() as sel:
        sel.register(p.stdout,selectors.EVENT_READ)
        try:
            while time.monotonic()<end:
                if not sel.select(0.1):continue
                chunk=os.read(p.stdout.fileno(),4096)
                if not chunk:
                    try:code=p.wait(timeout=max(0,end-time.monotonic()));break
                    except subprocess.TimeoutExpired:pass
                buf.extend(chunk)
                if len(buf)>24000:
                    buf=buf[:24000]+b'\n[output limited]';code=125;break
            else:code=124
        finally:
            if p.poll() is None:p.kill()
            p.wait()
    return min(255,code if code>=0 else 128-code),buf.decode('utf8','replace'),cwd

class App:
    def __init__(self):
        self.cmd,self.rc,self.issue,self.error=0,-1,0,False
        self.cwd='/';self.page=0;self.input=''
        self.rows=['Gõ lệnh và nhấn Enter hoặc chọn Lệnh mẫu.',
                   'Quyền hạn chế · Một lệnh mỗi lần.',
                   'AI giải thích lỗi và gợi ý bước kế tiếp.']
    def handle(self,a,s):
        if a=='samples':
            return [('pair',COMMANDS[i]+'|'+COMMANDS[i+1],'c'+str(i)+'|c'+str(i+1)) for i in range(2,12,2)]+[('button','Trở lại','resume')]
        if a.startswith('c') and a[1:].isdigit() and 2<=int(a[1:])<12:
            self.input=COMMANDS[int(a[1:])]
        if a=='clear':self.__init__()
        if a=='run' and s.strip():
            s=s.strip();self.input=s
            self.cmd=COMMANDS.index(s) if s in COMMANDS else 1
            self.rc,body,self.cwd=execute(s,self.cwd)
            self.error=self.rc!=0;self.issue=classify(body,self.rc)
            self.rows=[]
            for line in body.splitlines():
                line=re.sub(r'\x1b\[[0-9;?]*[A-Za-z]','',line.expandtabs(3))
                safe=''.join(c if c.isprintable() else ' ' for c in line)
                self.rows+=textwrap.wrap(safe,44,break_on_hyphens=False) or [' ']
                if len(self.rows)>640:
                    self.rows=self.rows[:639]+['Đã giới hạn kết quả.'];break
            if self.rc==124:self.rows.append('Hết thời gian chạy.')
            if not self.rows:self.rows=['Lệnh không trả về văn bản.']
            self.page=0
        if a in ('prev','next'):self.input=s
        n=max(1,(len(self.rows)+2)//3)
        self.page=max(0,min(n-1,self.page+(a=='next')-(a=='prev')))
        group=self.rows[3*self.page:3*self.page+3]
        return [('input',self.input,'run')]+[('text',x,'') for x in group+[' ']*(3-len(group))]+[
            ('triple','Trước|%d/%d · %s|Sau'%(self.page+1,n,'rc '+str(self.rc) if self.rc>=0 else 'Sẵn sàng'),'prev|resume|next'),
            ('triple','Lệnh mẫu|Xóa|Chạy','samples|clear|run')]
