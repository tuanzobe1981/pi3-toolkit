#include "light.h"
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <string.h>
#include <stdio.h>
namespace {
bool live=false;
#ifdef LIGHT_TEST
static const char *target=nullptr;
#else
static constexpr const char *target="/run/pi3light/control.sock";
#endif
}
int light_open(int argc,char**argv){
 live=false;
 for(int i=1;i<argc;i++){
  if(!strcmp(argv[i],"--spi-ili9488")||!strcmp(argv[i],"--fb"))live=true;
  if(!strcmp(argv[i],"--render")||!strcmp(argv[i],"--raw")||!strcmp(argv[i],"--self-test")){live=false;return 0;}
 }
 return 0; // LUT brightness; hardware PWM is reserved for the 3.5 mm jack.
}
int light_set(int){return -1;}
void light_power(bool on){
 if(!live)return;
 sockaddr_un addr{};addr.sun_family=AF_UNIX;
 strcpy(addr.sun_path,target);
 int fd=socket(AF_UNIX,SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);
 char cmd=on?'1':'0';
 if(fd<0||sendto(fd,&cmd,1,MSG_NOSIGNAL,(sockaddr*)&addr,sizeof addr)!=1)
  fprintf(stderr,"Backlight control not available\n");
 if(fd>=0)close(fd);
}
void light_close(){if(live)light_power(true);live=false;}
