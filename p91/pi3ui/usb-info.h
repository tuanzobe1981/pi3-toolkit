#pragma once
#include <stdint.h>
#include <sys/stat.h>
#include "usb-plug.h"

// Only the physical USB entry and its own interface descriptors are consulted.
// No device nodes, serial attributes, mounts, driver loading or network calls.
namespace usbinfo {
enum Kind {Unknown,Storage,Wifi,Ethernet,Camera,Audio,Keyboard,Mouse,Hid,Serial,Bluetooth,Phone,Composite,Printer};
struct Info{
 Kind kind=Unknown;
 char model[80]{},maker[64]{},vidpid[12]{},driver[48]{},iface[24]{},speed[20]{},port[48]{};
 int number=0;
 uint64_t bytes=0;
};
namespace detail {
template<size_t N> inline bool get(int dir,const char*key,char(&out)[N]){
 out[0]=0;
 int fd=openat(dir,key,O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
 if(fd<0)return false;
 struct stat st{};
 ssize_t n=(!fstat(fd,&st)&&S_ISREG(st.st_mode))?::read(fd,out,N):-1;
 close(fd);
 if(n<=0||n>=ssize_t(N)||memchr(out,0,n)){out[0]=0;return false;}
 if(out[n-1]=='\n')--n;
 out[n]=0;return n>0;
}
inline bool number(const char*s,uint64_t&v){
 if(!*s)return false;
 v=0;
 for(;*s;s++){
  if(*s<'0'||*s>'9')return false;
  unsigned digit=unsigned(*s-'0');
  if(v>(UINT64_MAX-digit)/10)return false;
  v=v*10+digit;
 }
 return true;
}
inline bool identity(int dir,const usbplug::Device&dev){
 char buf[12];uint64_t n;
 return get(dir,"devnum",buf)&&number(buf,n)&&n==uint64_t(dev.number);
}
inline bool hex(const char*s,size_t n){
 return strlen(s)==n&&strspn(s,"0123456789abcdefABCDEF")==n;
}
template<size_t N> inline void label(int dir,const char*key,char(&out)[N]){
 char raw[1025];
 if(!get(dir,key,raw))return;
 size_t used=0;bool space=false;
 for(const unsigned char*p=(const unsigned char*)raw;*p;){
  // Stop at common extended tags rather than displaying trailing identifiers.
  if(*p=='#'||*p==';'||!strncasecmp((const char*)p,"serial:",7)||
     !strncasecmp((const char*)p,"serial=",7)||!strncasecmp((const char*)p,"S/N:",4))break;
  unsigned c=*p;size_t len=c<128?1:c>=194&&c<=223?2:c>=224&&c<=239?3:c>=240&&c<=244?4:0;
  if(len>1)c&=0x7f>>len;
  for(size_t i=1;i<len;i++){
   if((p[i]&0xc0)!=0x80){len=0;break;}
   c=(c<<6)|(p[i]&63);
  }
  if(!len){++p;space=true;continue;}
  if(c<=32||(c>=127&&c<=160)||(len==3&&c<2048)||(len==4&&c<65536)||
     (c>=0xd800&&c<=0xdfff)||c>0x10ffff||(c>=0x200b&&c<=0x200f)||
     (c>=0x2028&&c<=0x202e)||(c>=0x2060&&c<=0x206f)||c==0xfeff){
   p+=len;space=true;continue;
  }
  if(used+len+(space&&used)>=N)break;
  if(space&&used)out[used++]=' ';
  memcpy(out+used,p,len);used+=len;p+=len;space=false;
 }
 out[used]=0;
}
inline bool simple(const char*s,size_t limit){
 return *s&&*s!='.'&&strlen(s)<limit&&strspn(s,"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.+")==strlen(s);
}
inline void driverName(int dir,char(&name)[48]){
 char path[512];
 ssize_t n=readlinkat(dir,"driver",path,sizeof path);
 if(n<=0||n>=ssize_t(sizeof path))return;
 path[n]=0;const char*leaf=strrchr(path,'/');leaf=leaf?leaf+1:path;
 if(simple(leaf,sizeof name))strcpy(name,leaf);
}
inline DIR* sub(int dir,const char*name){
 int fd=openat(dir,name,O_DIRECTORY|O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
 if(fd<0)return nullptr;
 DIR*d=fdopendir(fd);if(!d)close(fd);
 return d;
}
// Restrict traversal to the SCSI disk hierarchy and whole disks only.
// Never add partition sizes or guess which of several LUNs was intended.
struct Capacity{
 int budget=256,disks=0;
 uint64_t bytes=0;
 static bool component(const char*s,int level){
  if(level==0)return !strncmp(s,"host",4)&&s[4]&&strspn(s+4,"0123456789")==strlen(s+4);
  if(level==3)return !strcmp(s,"block");
  if(level==4)return simple(s,32);
  if(level==1){if(strncmp(s,"target",6))return false;s+=6;}
  if(!usbplug::digits(s))return false;
  for(int i=0;i<=level;i++){if(*s!=':')return false;++s;if(!usbplug::digits(s))return false;}
  return !*s;
 }
 void scan(int fd,int level=0){
  DIR*d=sub(fd,".");if(!d)return;
  while(disks<2&&budget>0){
   dirent*e=readdir(d);if(!e)break;
   --budget;
   if(!component(e->d_name,level))continue;
   int child=openat(fd,e->d_name,O_DIRECTORY|O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
   if(child<0)continue;
   if(level==4){
    ++disks;
    char raw[32];uint64_t sectors;
    if(get(child,"size",raw)&&number(raw,sectors)&&sectors<=UINT64_MAX/512)bytes=sectors*512;
   }else scan(child,level+1);
   close(child);
  }
  closedir(d);
 }
};
inline bool oneOf(const char*name,const char*const*names){
 for(;*names;names++)if(!strcmp(name,*names))return true;
 return false;
}
inline Kind network(int fd,const char*driver,Info&info){
 static const char*const wifi[]={"rtl8xxxu","rtl8192cu","rtl8821cu","8192cu","8188eu","rtl8188eu","r8188eu",
 "ath9k_htc","ath6kl_usb","carl9170","brcmfmac","mt7601u","mt76x0u","mt76x2u","mt7921u","rt2800usb",
 "rt73usb","rt2500usb","rtw_8822bu","rtw_8821cu","88x2bu","8821cu","8812au",nullptr};
 static const char*const wired[]={"r8152","asix","ax88179_178a","cdc_ether","cdc_ncm","smsc95xx","lan78xx",nullptr};
 Kind result=oneOf(driver,wifi)?Wifi:oneOf(driver,wired)?Ethernet:Unknown;
 DIR*d=sub(fd,"net");if(!d)return result;
 while(dirent*e=readdir(d)){
  const char*n=e->d_name;
  if(!simple(n,sizeof info.iface))continue;
  int net=openat(dirfd(d),n,O_DIRECTORY|O_CLOEXEC|O_RDONLY|O_NOFOLLOW);
  if(net<0)continue;
  struct stat st{};char type[16];
  bool wireless=!fstatat(net,"wireless",&st,AT_SYMLINK_NOFOLLOW)||!fstatat(net,"phy80211",&st,AT_SYMLINK_NOFOLLOW);
  if(wireless)result=Wifi;
  else if(result==Unknown&&get(net,"type",type)&&!strcmp(type,"1"))result=Ethernet;
  if(!info.iface[0]||wireless)strcpy(info.iface,n);
  close(net);
  if(wireless)break;
 }
 closedir(d);return result;
}
inline Kind classify(const char*cls,const char*subclass,const char*protocol,const char*driver){
 if(!strcmp(cls,"07"))return Printer;
 if(!strcmp(cls,"08"))return Storage;
 if(!strcmp(cls,"01"))return Audio;
 // Class 06 also covers PTP/MTP players. It is not a webcam indication.
 if(!strcasecmp(cls,"0e")||!strcmp(driver,"uvcvideo"))return Camera;
 if(!strcmp(cls,"03")){
  if(!strcmp(subclass,"01")&&!strcmp(protocol,"01"))return Keyboard;
  if(!strcmp(subclass,"01")&&!strcmp(protocol,"02"))return Mouse;
  return Hid;
 }
 if(!strcmp(driver,"btusb")||(!strcasecmp(cls,"e0")&&!strcmp(subclass,"01")&&!strcmp(protocol,"01")))return Bluetooth;
 if(!strcmp(driver,"ipheth"))return Phone;
 static const char*const serial[]={"cdc_acm","cp210x","ftdi_sio","ch341","pl2303","usbserial","xr_serial",nullptr};
 if(oneOf(driver,serial)||(!strcmp(cls,"02")&&!strcmp(subclass,"02")))return Serial;
 return Unknown;
}
inline Kind describe(int fd,bool device,const char*driver){
 char cls[12],subclass[12],proto[12];
 get(fd,device?"bDeviceClass":"bInterfaceClass",cls);
 get(fd,device?"bDeviceSubClass":"bInterfaceSubClass",subclass);
 get(fd,device?"bDeviceProtocol":"bInterfaceProtocol",proto);
 return classify(cls,subclass,proto,driver);
}
inline void add(Info&info,Kind type,const char*driver){
 if(type==Printer||info.kind==Unknown||((type==Keyboard||type==Mouse)&&info.kind==Hid)){
  info.kind=type;
  if(type!=Unknown)info.driver[0]=0;
 }else if(type!=Unknown&&type!=info.kind&&info.kind!=Printer&&
          !(type==Hid&&(info.kind==Keyboard||info.kind==Mouse)))info.kind=Composite;
 if(*driver&&!info.driver[0]&&(type==info.kind||info.kind==Composite))strcpy(info.driver,driver);
}
}
inline bool read(const usbplug::Device&dev,Info&out,const char*root="/sys/bus/usb/devices"){
 out=Info{};usbplug::Device key{};
 if(!root||dev.ignore||dev.number<1||dev.number>127||!memchr(dev.port,0,sizeof dev.port)||
   !usbplug::address(dev.port,key,false))return false;
 DIR*bus=opendir(root);if(!bus)return false;
 int base=dirfd(bus);
 // Bus entries are kernel symlinks. Hold the original device directory until
 // the port has been rechecked so a replug cannot mix two descriptors.
 int fd=openat(base,dev.port,O_RDONLY|O_DIRECTORY|O_CLOEXEC);
 if(fd<0||!detail::identity(fd,dev)){
  if(fd>=0)close(fd);
  closedir(bus);return false;
 }
 Info info{};detail::Capacity cap;
 strcpy(info.port,dev.port);info.number=dev.number;
 detail::label(fd,"product",info.model);detail::label(fd,"manufacturer",info.maker);
 char vid[12],pid[12],speed[20];
 bool vendor=detail::get(fd,"idVendor",vid)&&detail::hex(vid,4);
 if(vendor&&detail::get(fd,"idProduct",pid)&&detail::hex(pid,4))snprintf(info.vidpid,sizeof info.vidpid,"%.4s:%.4s",vid,pid);
 if(detail::get(fd,"speed",speed)){
  const char*p=speed;
  if(usbplug::digits(p)){
   if(*p=='.'){++p;if(!usbplug::digits(p))p=speed;}
   if(!*p)strcpy(info.speed,speed);
  }
 }
 info.kind=dev.printer?Printer:detail::describe(fd,true,"");
 bool ok=true;
 for(;;){
  errno=0;dirent*e=readdir(bus);
  if(!e){ok=!errno;break;}
  if(!usbplug::address(e->d_name,key,true)||strcmp(key.port,dev.port))continue;
  int iface=openat(base,e->d_name,O_RDONLY|O_CLOEXEC|O_DIRECTORY);
  if(iface<0){ok=false;break;}
  char driver[48]{};detail::driverName(iface,driver);
  Kind k=detail::describe(iface,false,driver);
  if(k==Unknown&&vendor&&!strcasecmp(vid,"04a9")){
   char cls[12];
   if(detail::get(iface,"bInterfaceClass",cls)&&!strcasecmp(cls,"ff")&&
      usbplug::canonPrinter(base,dev.port,e->d_name))k=Printer;
  }
  if(k==Unknown)k=detail::network(iface,driver,info);
  if(k==Storage)cap.scan(iface);
  detail::add(info,k,driver);close(iface);
 }
 struct stat prior{},current{};
 ok=ok&&!fstat(fd,&prior)&&!fstatat(base,dev.port,&current,0)&&prior.st_dev==current.st_dev&&
    prior.st_ino==current.st_ino&&detail::identity(fd,dev);
 close(fd);closedir(bus);
 if(!ok)return false;
 if(cap.disks==1&&cap.budget>0)info.bytes=cap.bytes;
 out=info;return true;
}
}
