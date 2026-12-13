#pragma once
// Operations use existing V06 read-only service commands and an exact approved
// record. No generic service probing. Camera secrets never leave the field daemon.
#include <strings.h>
namespace device {
enum Kind { Unknown, Camera, Printer, Clock };
inline Kind kind(const inventory::Record&r){
 if(!r.known)return Unknown;
 if(!strcmp(r.kind,"Camera")||!strcmp(r.kind,"Camera IP"))return Camera;
 if(!strcmp(r.kind,"Máy in"))return Printer;
 if(!strcmp(r.kind,"Máy chấm công"))return Clock;
 return Unknown;
}
inline int token(const char*s,const char*key){
 int value=0;
 size_t len=strlen(key);
 while(s&&*s){
  while(*s==' ')s++;
  const char*end=strchr(s,',');if(!end)end=s+strlen(s);
  if(size_t(end-s)>=len&&!memcmp(s,key,len)&&(s+len==end||s[len]==' ')){
   if(value||s+len==end)return 0;
   const char*p=s+len+1;
   if(p==end||*p<'1'||*p>'9')return 0;
   while(p<end&&*p>='0'&&*p<='9'){value=value*10+*p++-'0';if(value>65535)return 0;}
   while(p<end&&*p==' ')p++;
   if(p!=end)return 0;
  }
  s=*end?end+1:nullptr;
 }
 return value;
}
inline int cameraBrand(const char*s){
 for(int i=0;i<3;i++)if(!strcasecmp(s,CameraForm::title(i)))return i;
 return -1;
}
static bool mismatch=false;
struct Pending {
 int index=-1;
 char expected[16]{};
 void reset(){*this=Pending{};}
 void begin(int i,const char*ip){
  index=i;strcpy(expected,ip);field.camera.choose(3);
  field.start(Field::Cam,i);
 }
 bool onReply(){
  if(index<0)return false;
  if(m.page!=CAMERA||m.asleep||field.failed||field.page!=Field::Cam||field.watch||field.camera.brand!=3){
   reset();return false;
  }
  if(!field.received||field.current.status==Field::Busy)return false;
  int ix=index;char ip[16];strcpy(ip,expected);reset();
  if(field.current.status!=Field::Ok)return false;
  const char*s=field.current.rows[1];const char*t=s+strlen(ip);
  bool match=field.current.index==ix&&!strncmp(s,ip,strlen(ip));
  if(match&&*t==':'){
   ++t;const char*start=t;int v=0;
   while(*t>='0'&&*t<='9'&&t-start<5)v=v*10+*t++-'0';
   match=v>0&&v<=65535;
  }
  if(!match||(strcmp(t," · HTTP")&&strcmp(t," · HTTPS"))){
   field.stop();mismatch=true;field.received=true;field.current.status=Field::Error;
   strcpy(field.current.rows[0],"IP và hồ sơ camera không khớp");
   strcpy(field.current.rows[1],"Kiểm tra lại hồ sơ trên Pi");
   for(int i=2;i<6;i++)field.current.rows[i][0]=0;
   return true;
  }
  field.start(Field::Cam,ix,true);return true;
 }
};
static Pending pending;
static View destination=BOOT;
static char preset[16]{};
static bool fromScanner=false;
inline bool launch(const inventory::Record&r,const char*ip,bool automatic){
 Kind k=kind(r);
 if(k==Unknown||(!illustrationOnly&&!field.privateHost(ip)))return false;
 // The source record belongs to the scanner screen. Copy values before m.set().
 char addr[16];if(strlen(ip)>15)return false;
 strcpy(addr,ip);
 int port=token(r.services,"CHAMCONG"),profile=token(r.services,"CAM");
 int brand=cameraBrand(r.vendor);int ipp=token(r.services,"IPP");
 if(k==Camera&&((!profile&&brand<0)||profile>24))return false;
 if(automatic&&k==Printer&&ipp!=631)return false;
 if(automatic&&k==Camera&&!profile&&token(r.services,"HTTP")!=80)return false;
 pending.reset();
 View target=k==Camera?CAMERA:k==Printer?PRINTER:ATTENDANCE;
 auto old=m.page;field.selectSinglePrinter=k==Printer;m.set(target);field.selectSinglePrinter=false;
 fromScanner=old==IPSCAN&&!automatic;destination=target;
 if(k==Camera){
  if(profile){pending.begin(profile-1,addr);return true;}
  field.camera.choose(brand);strcpy(field.camera.address,addr);field.brandInfo();return true;
 }
 field.printerMode=Field::Setup;
 auto&f=field.printInput;strcpy(f.address,addr);
 if(k==Clock)field.tcpPort=port;
 if((k==Clock&&!port)||(k==Printer&&ipp!=631))return true;
 if(illustrationOnly){field.printerMode=Field::OverLan;return true;}
 field.inspectTarget(false,k==Clock);return true;
}
inline void leaving(View old,View v){
 if(old==CAMERA&&v!=CAMERA){pending.reset();mismatch=false;preset[0]=0;}
 if(old==destination&&v!=old){destination=BOOT;fromScanner=false;}
}
}
