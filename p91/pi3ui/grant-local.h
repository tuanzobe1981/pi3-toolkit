#pragma once
#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <grp.h>
#include <pwd.h>
#include <signal.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

// Local TFT only. Keep the running R2 server and its temporary sessions.
// Pairing.check reads control from the database on every request.
namespace phonegrant {
static constexpr char update[] = R"PY(
import os,re,sqlite3,stat,sys
home='/var/lib/pi-connect'
path=home+'/events.db'
uid=os.getuid()
device=sys.argv[1]
if not uid or not re.fullmatch('[0-9a-f]{16}',device):
    sys.exit(1)
for name,kind in ((home,stat.S_ISDIR),(path,stat.S_ISREG)):
    info=os.lstat(name)
    if info.st_uid!=uid or not kind(info.st_mode) or info.st_mode&0o077:
        sys.exit(1)
db=sqlite3.connect('file:'+path+'?mode=rw',uri=True,timeout=1.0,isolation_level=None)
db.execute('PRAGMA trusted_schema=OFF')
changed=db.execute('UPDATE devices SET control=1 WHERE id=? AND control=0',(device,)).rowcount
db.close()
sys.exit(0 if changed==1 else 1)
)PY";
static pid_t child=-1;
static time_t deadline=0;
inline bool valid(const char*id){
 return id&&strlen(id)==16&&strspn(id,"0123456789abcdef")==16;
}
inline bool start(const char*id){
#if defined(PI3UI_FAKE_SPI) || defined(PI3_FIELD_TEST)
 (void)id;return false;
#else
 timespec now{};
 if(child>0||!valid(id)||getuid()||geteuid()||clock_gettime(CLOCK_MONOTONIC,&now))return false;
 pid_t parent=getpid();
 child=fork();
 if(child!=0){deadline=now.tv_sec+6;return child>0;}
 alarm(5);
 auto*user=getpwnam("pi3media");
 if(!user||!user->pw_uid||!user->pw_gid||chdir("/")||prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0))_exit(126);
 int fd=open("/dev/null",O_RDWR|O_CLOEXEC);
 if(fd<3||dup2(fd,0)<0||dup2(fd,1)<0||dup2(fd,2)<0)_exit(126);
#ifdef SYS_close_range
 if(syscall(SYS_close_range,3u,~0u,0u)<0)
#endif
 {
  long end=sysconf(_SC_OPEN_MAX);
  if(end<0)_exit(126);
  for(long n=3;n<end;++n)close(int(n));
 }
 umask(0077);
 if(setgroups(0,nullptr)||setgid(user->pw_gid)||setuid(user->pw_uid)||
    getuid()!=user->pw_uid||geteuid()!=user->pw_uid||
    prctl(PR_SET_PDEATHSIG,SIGKILL)||getppid()!=parent)_exit(126);
 char lang[]="LC_ALL=C.UTF-8",home[]="HOME=/nonexistent";
 char*env[]={lang,home,nullptr};
 execle("/usr/bin/python3","python3","-I","-B","-S","-c",update,id,(char*)nullptr,env);
 _exit(127);
#endif
}
inline int poll(){
 if(child<=0)return 0;
 int status=0;
 pid_t done=waitpid(child,&status,WNOHANG);
 if(done<0&&errno==EINTR)return 0;
 if(!done){
  timespec now{};
  if(clock_gettime(CLOCK_MONOTONIC,&now)||now.tv_sec>=deadline)kill(child,SIGKILL);
  return 0;
 }
 child=-1;
 return done>0&&WIFEXITED(status)&&WEXITSTATUS(status)==0?1:-1;
}
}
