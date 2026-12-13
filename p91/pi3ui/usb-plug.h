#pragma once
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>

namespace usbplug {
// A physical device can expose several class 07 interfaces (including IPP).
// devnum changes on re-enumeration, even if both samples use the same port.
struct Device {
 char port[48]{};
 int number=0;
 bool printer=false,canon=false,ignore=false;
 bool same(const Device&d)const{return number==d.number&&!strcmp(port,d.port);}
};
static inline bool digits(const char*&s){
 const char*first=s;
 while(*s>='0'&&*s<='9')++s;
 return s!=first;
}
static inline bool address(const char*name,Device&d,bool interface){
 const char*s=name;
 if(!digits(s)||*s!='-')return false;
 do{++s;if(!digits(s))return false;}while(*s=='.');
 size_t n=s-name;
 if(n>=sizeof d.port)return false;
 memcpy(d.port,name,n);d.port[n]=0;
 if(!interface)return !*s;
 if(*s!=':')return false;
 ++s;if(!digits(s)||*s!='.')return false;
 ++s;if(!digits(s)||*s)return false;
 return true;
}
template<size_t N>
static inline bool attr(int root,const char*dir,const char*key,char(&out)[N]){
 char path[96];
 int size=snprintf(path,sizeof path,"%s/%s",dir,key);
 if(size<=0||size>=int(sizeof path))return false;
 int fd=openat(root,path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
 if(fd<0)return false;
 ssize_t n=read(fd,out,sizeof out);
 close(fd);
 if(n<=0||n>=ssize_t(sizeof out)||memchr(out,0,n))return false;
 if(out[n-1]=='\n')--n;
 out[n]=0;return n>0;
}
static inline bool model(const char*s){
 while(*s){
  s+=strspn(s," \t-()/");
  size_t n=strcspn(s," \t-()/");
  if(!n)break;
  if((n==5&&!strncasecmp(s,"PIXMA",5))||(n==6&&!strncasecmp(s,"MAXIFY",6))||
     (n==10&&!strncasecmp(s,"imageCLASS",10))||!strncasecmp(s,"i-SENSYS ",9))return true;
  int prefix=!strncasecmp(s,"LBP",3)?3:!strncasecmp(s,"MF",2)?2:0;
  if(prefix){
   const char*p=s+prefix;
   p+=strspn(p," -");
   if(strspn(p,"0123456789")>=3)return true;
  }
  s+=n;
 }
 return false;
}
// A Canon VID alone also matches cameras and scanners. Only consider model
// fields or CAPT in the IEEE command set, never a serial or free-form comment.
static inline bool canonPrinter(int root,const char*port,const char*interfaceName){
 char product[256]{},id[4097]{};
 bool matched=false;
 if(attr(root,port,"product",product)){
  product[strcspn(product,";:#\r\n")]=0;
  matched=model(product);
 }
 if(attr(root,interfaceName,"ieee1284_id",id)){
  char*tail=nullptr;
  for(char*f=strtok_r(id,";",&tail);f;f=strtok_r(nullptr,";",&tail)){
   f+=strspn(f," \t");
   char*v=strchr(f,':');if(!v)continue;
   *v++=0;
   if(!strcasecmp(f,"MDL")||!strcasecmp(f,"MODEL"))matched=model(v);
   if(!strcasecmp(f,"CMD")||!strcasecmp(f,"COMMAND SET")){
    char*rest=nullptr;
    for(char*cmd=strtok_r(v," ,\t",&rest);cmd;cmd=strtok_r(nullptr," ,\t",&rest))
     if(!strcasecmp(cmd,"CAPT"))return true;
   }
  }
 }
 return matched;
}
enum class Notice {None,Inserted,Printer,Unknown,Removed};
struct Snapshot {
 Device devices[32]{};
 int used=0;
 Device*find(const Device&d){
  for(int i=0;i<used;i++)if(devices[i].same(d))return &devices[i];
  return nullptr;
 }
 bool physical(int root,const char*name){
  Device d{};
  if(!address(name,d,false))return true;
  char value[12];
  if(!attr(root,name,"devnum",value))return false;
  const char*s=value;
  if(!digits(s)||*s||s-value>3)return false;
  for(s=value;*s;++s)d.number=d.number*10+(*s-'0');
  if(d.number<1||d.number>127||used==32)return false;
  if(!attr(root,name,"bDeviceClass",value))return false;
  d.ignore=!strcmp(value,"09");
  if(!attr(root,name,"idVendor",value))return false;
  d.canon=!strcasecmp(value,"04a9");
  if(!strcasecmp(value,"0424")){
   if(!attr(root,name,"idProduct",value))return false;
   if(!strcasecmp(value,"ec00")||!strcmp(value,"7800")||!strcmp(value,"7801"))d.ignore=true;
  }
  devices[used++]=d;return true;
 }
 bool classify(int root,const char*name){
  Device d{};
  if(!address(name,d,true))return true;
  for(int i=0;i<used;i++){
   Device&dev=devices[i];
   if(strcmp(dev.port,d.port)||dev.ignore)continue;
   char value[12];
   if(!attr(root,name,"bInterfaceClass",value)||strlen(value)!=2||
      strspn(value,"0123456789abcdefABCDEF")!=2)return false;
   if(!strcmp(value,"09"))dev.ignore=true;
   if(!strcmp(value,"07")||(!strcasecmp(value,"ff")&&dev.canon&&canonPrinter(root,d.port,name)))dev.printer=true;
   break;
  }
  return true;
 }
 // Physical entries and interfaces can occur in any directory order.
 bool readBus(){
  DIR*dir=opendir("/sys/bus/usb/devices");
  if(!dir)return false;
  bool ok=true;
  for(int pass=0;ok&&pass<2;pass++){
   if(pass)rewinddir(dir);
   for(;;){
    errno=0;dirent*e=readdir(dir);
    if(!e){ok=errno==0;break;}
    if(!(pass?classify(dirfd(dir),e->d_name):physical(dirfd(dir),e->d_name))){ok=false;break;}
   }
  }
  closedir(dir);
  return ok;
 }
};
struct Detector {
 Ms last=0;
 bool sampled=false,started=false,pending=false,multiple=false,confirmed=false,stable=false;
 Notice expected=Notice::None;
 Snapshot prior{};
 Device target{};
 Notice tick(Ms now){
  if(sampled&&now>=last&&now-last<1000)return Notice::None;
  sampled=true;last=now;
  Snapshot current{};
  if(!current.readBus()){expected=Notice::None;return Notice::None;}
  int printers=0,added=0;
  Device next{};
  for(int i=0;i<current.used;i++){
   Device&d=current.devices[i];
   if(d.ignore)continue;
   if(d.printer)++printers;
   if(started?!prior.find(d):d.printer){next=d;++added;}
  }
  // Do not report existing peripherals at startup, except a single printer.
  if(!started&&printers!=1)added=0;
  bool removed=false;
  for(int i=0;i<prior.used;i++)
   if(!prior.devices[i].ignore&&!current.find(prior.devices[i]))removed=true;
  prior=current;started=true;
  if(added){
   target=next;pending=true;multiple=added>1;confirmed=stable=false;
   expected=!multiple&&target.printer&&printers==1?Notice::Printer:Notice::Unknown;
   return Notice::Inserted;
  }
  if(removed){
   if(!current.find(target))pending=false;
   confirmed=stable=false;
   expected=Notice::None;
   return Notice::Removed;
  }
  if(!pending)return Notice::None;
  Device*d=current.find(target);
  Notice result=!multiple&&d&&!d->ignore&&d->printer&&printers==1?Notice::Printer:Notice::Unknown;
  if(result!=expected){expected=result;return Notice::None;}
  pending=false;confirmed=result==Notice::Printer;
  stable=!multiple&&d&&!d->ignore&&(!d->printer||confirmed);
  return result;
 }
 bool currentDevice(Device&out){
  Snapshot current{};
  if(!stable||!current.readBus())return false;
  Device*d=current.find(target);
  if(!d||d->ignore||d->printer!=confirmed)return false;
  for(int i=0;i<current.used;i++){
   Device&other=current.devices[i];
   if(other.ignore||d==&other)continue;
   if(!prior.find(other)||(d->printer&&other.printer))return false;
  }
  out=*d;return true;
 }
 bool stillPrinter()const{
  Snapshot current{};
  if(!confirmed||!current.readBus())return false;
  int count=0;
  for(int i=0;i<current.used;i++){
   Device&d=current.devices[i];
   if(d.ignore||!d.printer)continue;
   if(!d.same(target))return false;
   ++count;
  }
  return count==1;
 }
};
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
static Detector detector;
#endif
static inline Notice event(Ms now){
#if defined(PI3UI_FAKE_SPI) || defined(PI3_FIELD_TEST)
 (void)now;return Notice::None;
#else
 if(illustrationOnly||!field.allowed())return Notice::None;
 return detector.tick(now);
#endif
}
static inline bool stillPrinter(){
#if defined(PI3UI_FAKE_SPI) || defined(PI3_FIELD_TEST)
 return false;
#else
 return !illustrationOnly&&field.allowed()&&detector.stillPrinter();
#endif
}
static inline bool currentDevice(Device&dev){
 dev=Device{};
#if defined(PI3UI_FAKE_SPI) || defined(PI3_FIELD_TEST)
 return false;
#else
 return !illustrationOnly&&field.allowed()&&detector.currentDevice(dev);
#endif
}
static inline bool poll(Ms now){return event(now)==Notice::Printer;}
}
