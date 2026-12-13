#pragma once
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#include <fcntl.h>
#include <string.h>
// One root-owned helper bound to a confirmed on-screen direct-camera operation.
// The child gets a numeric IP and an anonymous lifetime pipe. No credentials.
static pid_t cableChild=-1;
static int cableWrite=-1;
static void cableEnd(){
 if(cableWrite!=-1){close(cableWrite);cableWrite=-1;}
 if(cableChild>0&&waitpid(cableChild,nullptr,WNOHANG)!=0)cableChild=-1;
}
static bool cableBegin(const char*ip){
 cableEnd();
#if defined(PI3UI_FAKE_SPI)
 (void)ip;return false;
#else
 if(cableChild>0||!ip||strlen(ip)>15||strspn(ip,"0123456789.")!=strlen(ip))return false;
 int fds[2];
 if(pipe2(fds,O_CLOEXEC))return false;
 auto pid=fork();
 if(!pid){
  close(fds[1]);
  if(dup2(fds[0],0)<0)_exit(127);
  if(fds[0]!=0)close(fds[0]);else fcntl(0,F_SETFD,0);
  execl("/usr/bin/python3","python3","-I","-B","/opt/pi3ui/field/cable.py",ip,(char*)nullptr);
  _exit(127);
 }
 close(fds[0]);
 if(pid<0){close(fds[1]);return false;}
 cableChild=pid;cableWrite=fds[1];return true;
#endif
}
