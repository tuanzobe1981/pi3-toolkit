#pragma once
#include "net-status.h"
// Fixed UTC+7 display, independent of the system time zone.
static bool updateClock(time_t utc){
 time_t local=utc+7*3600;struct tm t{};
 char next[6]="--:--";
 if(utc>=1609459200&&gmtime_r(&local,&t))strftime(next,sizeof next,"%H:%M",&t);
 if(!strcmp(next,clockText))return false;
 memcpy(clockText,next,sizeof clockText);return true;
}
struct StatusStrip{
 int bars=-1;bool lan=false;char ssid[33]{};
#ifdef PI3_FIELD_TEST
 const char*file=nullptr;
#else
 static constexpr const char*file="/run/pi3field/top";
#endif
 bool parse(char*buf,Ms now){
  unsigned long long stamp;int n=0,w,l;
  if(sscanf(buf,"T6 %19llu %1d %1d%n",&stamp,&w,&l,&n)!=3||buf[n]!='\n'||stamp>now+100||stamp+8000<=now||w<0||w>4||l<0||l>1)return false;
  const char*s=buf+n+1;
  auto end=strchr(s,'\n');if(!end||end[1]||size_t(end-s)>32)return false;
  for(const char*p=s;p<end;){
   auto pre=p;unsigned c=rune(p);
   if(c<32||(c>=127&&c<160)||(c=='?'&&*pre!='?')||c>0x10ffff||(c>=0xd800&&c<=0xdfff))return false;
  }
  if(w>0)memcpy(ssid,s,end-s);
  bars=w;lan=l;return true;
 }
 bool refresh(Ms now){
  if(!field.allowed())return false;
  StatusStrip next{};char b[104]{};struct stat st{};
  int fd=Field::openFile(file,st);
  if(fd>=0){
   if(st.st_size>0&&size_t(st.st_size)<sizeof b&&read(fd,b,sizeof b-1)==st.st_size&&!memchr(b,0,st.st_size))next.parse(b,now);
   close(fd);
  }
  bool changed=next.bars!=bars||next.lan!=lan||strcmp(next.ssid,ssid);
  bars=next.bars;lan=next.lan;memcpy(ssid,next.ssid,sizeof ssid);
  return changed;
 }
};
static StatusStrip top;
struct Wallpaper{
 Color data[W*H]{};
 bool present=false;
#ifdef PI3_FIELD_TEST
 const char*file=nullptr;
#else
 static constexpr const char*file="/var/lib/pi3media/wallpaper.rgb565";
#endif
 void reload(){
  if(!field.allowed())return;
  present=false;
  struct stat st{};int fd=Field::openFile(file,st);
  if(fd<0)return;
  present=st.st_size==ssize_t(sizeof data)&&read(fd,data,sizeof data)==ssize_t(sizeof data);
  close(fd);
 }
 const Color*get()const{return present?data:images;}
};
static Wallpaper wallpaper;
#include "nature.h"
#include "qt-glow.h"
static void brief(int,int,int,const char*,Color,int);
namespace camerabar {
enum Badge {Hidden,Checking,UnknownIP,VideoHint,Identified};
static Badge badge=Hidden;
inline void icon(int x,int y){
 Color hue=badge==Identified?cyan:badge==Checking?rgb(0x8ad6ff):gold;
 press::mark(x,y,50,28,9);card(x,y,50,28,9,mix(bg,hue,37));
 card(x+6,y+7,22,15,4,hue);card(x+8,y+9,18,11,2,panel);
 disc(x+17,y+14,5,hue);disc(x+17,y+14,3,panel);disc(x+17,y+14,1,white);
 box(x+11,y+5,9,3,hue);
 if(badge==Identified){disc(x+39,y+14,6,cyan);disc(x+39,y+14,3,bg);}
 else txt(x+39,y+14,4,badge==Checking?"…":badge==VideoHint?"V":"?",hue);
}
}
#include <initializer_list>
#include "connect-strip.h"
static void home(){
 tile(0,0,W,H,nature::chosen>=0?nature::background():wallpaper.get());
 qt_glow::draw(qt_glow::step());
 for(int i=0;i<W*30;i++)pixels[i]=mix(pixels[i],rgb(0x010915),174);
 for(int j=0;j<4;j++){
  int h=4+j*4;
  card(13+j*6,23-h,4,h,2,j<top.bars?white:rgb(0x687988));
 }
 if(!top.bars)line(12,6,36,23,1,gold);
 const char*name=top.bars<0?"Wi-Fi –":top.bars==0?"Chưa kết nối Wi-Fi":*top.ssid?top.ssid:"Wi-Fi";
 bool route=!illustrationOnly&&uplink::current!=uplink::NoData;
 bool cameraBadge=!illustrationOnly&&camerabar::badge!=camerabar::Hidden;
 int room=phone::strip(cameraBadge?114:route?174:294);
 if(cameraBadge)camerabar::icon(211,1);
 if(room>=24)brief(47,15,3,name,white,room);
 if(route){
  Color color=uplink::current==uplink::Offline?gold:cyan;
  card(268,3,115,24,10,mix(panel,color,20));
  txt(325,15,3,uplink::caption(),color,0,107);
 }
 if(top.lan){
  int x=room<24?48:48+bound(tw(3,name),0,room)+16;
  card(x,7,21,16,3,cyan);card(x+2,9,17,12,2,bg);
  for(int n=0;n<4;n++)box(x+5+n*3,10,2,4,cyan);
  box(x+6,18,9,4,cyan);
 }
 txt(466,15,5,clockText,white,1);
 press::mark(145,256,190,52,25);card(145,256,190,52,25,rgb(0x8ad6ff));
 card(146,257,188,50,24,rgb(0x0b213c));
 for(int i=0;i<9;i++)card(171+(i%3)*8,271+(i/3)*8,6,6,2,cyan);
 txt(258,282,6,"Ứng dụng",white);
}
