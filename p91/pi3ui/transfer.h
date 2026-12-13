#pragma once
#include <time.h>
#if defined(PI3_FIELD_TEST) && defined(PI3_FIELD_FAKE_CLOCK) && defined(PI3UI_FAKE_SPI)
static Ms testFieldClock=9000000;
static Ms fieldTime(){return testFieldClock;}
#else
static Ms fieldTime(){
 timespec ts{};clock_gettime(CLOCK_MONOTONIC,&ts);
 return Ms(ts.tv_sec)*1000+ts.tv_nsec/1000000;
}
#endif
static bool packetTo(const char*path,const char*msg){
 if(!msg||!*msg||strlen(msg)>399||illustrationOnly||entry.diagnostic)return false;
 sockaddr_un dest{};dest.sun_family=AF_UNIX;
 if(strlen(path)>=sizeof dest.sun_path)return false;
 strcpy(dest.sun_path,path);
 int fd=socket(AF_UNIX,SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);if(fd<0)return false;
 size_t n=strlen(msg);
 bool ok=sendto(fd,msg,n,MSG_NOSIGNAL|MSG_DONTWAIT,(sockaddr*)&dest,sizeof dest)==ssize_t(n);
 close(fd);return ok;
}
struct Transfer{
 struct Info{
  int space=0,ttl=0;
  char address[66]{},pin[12]{},reason[150]{};
  bool read(FILE*f,Ms now){
   // Pick only the upload fields from the existing P4 file-service envelope.
   unsigned long long stamp;
   char data[350]{};
   if(!fgets(data,sizeof data,f)||sscanf(data,"P4 %16llu %*8d %*8d %*10d %*10d %*1d %*1d %*1d %*8d %8d %4d",
    &stamp,&space,&ttl)!=3)return false;
   if(stamp>now+1000||now>stamp+10000||space<0||ttl<0||ttl>600)return false;
   auto row=[&](char*out,int n){
    if(!fgets(out,n,f))return false;
    auto k=strcspn(out,"\r\n");if(out[k]!='\n')return false;
    out[k]=0;return true;};
   if(!row(data,sizeof data)||!row(data,sizeof data)||!row(address,sizeof address)||
      !row(pin,sizeof pin)||!row(reason,sizeof reason))return false;
   if(ttl&&(strncmp(address,"http://",7)||strspn(address+7,"0123456789.:")!=strlen(address+7)||
            strlen(pin)!=8||strspn(pin,"0123456789")!=8))return false;
   if(!ttl)clearSensitive(pin,sizeof pin);
   return true;
  }
 };
 bool live=false,ok=false,failed=false;
 Ms check=0,pulse=0;
 Info info{};Network linkQR{};
 void clear(){
  ok=failed=false;check=pulse=0;
  clearSensitive(&info,sizeof info);clearSensitive(&linkQR,sizeof linkQR);
 }
 bool send(const char*op){
  if(!live||illustrationOnly||entry.diagnostic)return false;
#ifdef PI3_FILES_TEST
  extern bool catchMedia(const char*);
  failed=!catchMedia(op);
#else
  failed=!packetTo("/run/pi3media/control.sock",op);
#endif
  check=0;
  return !failed;
 }
 bool refresh(Ms now){
  Info tmp{};
  int fd=open("/run/pi3media/state",O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
  bool success=false;
  if(fd>=0){
   struct stat st{};
   if(!fstat(fd,&st)&&S_ISREG(st.st_mode)&&st.st_size<4096&&!(st.st_mode&0077)){
    FILE*f=fdopen(fd,"r");
    if(f){fd=-1;success=tmp.read(f,now);fclose(f);}
   }
   if(fd>=0)close(fd);
  }
  if(!success)tmp=Info{};
  if(!tmp.ttl)linkQR.n=0;
  else if(!linkQR.n||strcmp(info.address,tmp.address))linkQR.qr("/run/pi3media/receive.pbm");
  bool changed=ok!=success||memcmp(&tmp,&info,sizeof info);
  ok=success;info=tmp;clearSensitive(&tmp,sizeof tmp);
  return changed;
 }
};
static Transfer transfer;
