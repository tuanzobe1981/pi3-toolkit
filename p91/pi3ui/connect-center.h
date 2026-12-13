#pragma once
// Physical touches and paired controller taps use the same panel revision.
// Permission changes stay bound to the request/device ID that was drawn.
#ifndef PI3UI_STUB_GRANT_LOCAL
#include "grant-local.h"
#endif
namespace phone {
enum Panel {Center,Pair,Devices,ConfirmRevoke,Checking,Usb,Android};
struct Device {
 char id[65]{},name[257]{};
 int control=0,reconnect=0;
};
static Device devices[16]{},selected;
static int count=0,offset=0;
static Panel panelNow=Center;
static char feedback[280]{};
static View origin=EXTRAS;
static bool approved=false;
static Ms protectUntil=0,pairDeadline=0;
struct Confirmation {
 char id[65]{};
 int saved=0;
 bool grant=false,done=false,listed=false;
 Ms deadline=0;
};
static Confirmation check;
static unsigned revision=0;
static int fd=-1;
static usbinfo::Info rows[32]{};
static int usbCount=0;
static Ms usbAt=0;
inline bool post(const char*msg){
 if(fd>=0&&send(fd,msg,strlen(msg),MSG_DONTWAIT|MSG_NOSIGNAL)==ssize_t(strlen(msg)))return true;
 strcpy(feedback,"Chưa gửi được. Kiểm tra dịch vụ Pi Connect.");
 return false;
}
inline void setPanel(Panel p){
 offset=0;feedback[0]=0;panelNow=p;++revision;
 check=Confirmation{};
 protectUntil=m.now+360;
 if(p==Usb)usbAt=0;
 if(p!=ConfirmRevoke)selected=Device{};
}
inline void confirmDevice(const char*id,int saved,bool grant){
 setPanel(Checking);
 strcpy(check.id,id);check.saved=saved;check.grant=grant;
 check.done=!grant;check.deadline=m.now+(grant?13000:7500);
}
inline void enter(View old){
 if(old!=WIFI&&old!=USBINFO)origin=old==HOME?HOME:EXTRAS;
 setPanel(request.active()?Pair:Center);
}
inline bool readUsb(Ms now){
 if(m.page!=CONNECT||panelNow!=Usb||now<usbAt)return false;
 usbAt=now+1700;
#if defined(PI3_FIELD_TEST)||defined(PI3UI_FAKE_SPI)
 return false;
#else
 usbplug::Snapshot bus{};
 int n=0;usbinfo::Info next[32]{};
 if(field.allowed()&&bus.readBus())for(int i=0;i<bus.used;i++){
  const auto&dev=bus.devices[i];
  if(dev.ignore)continue;
  usbinfo::Info info{};
  if(usbinfo::read(dev,info))next[n++]=info;
 }
 if(usbCount==n&&!memcmp(rows,next,sizeof rows))return false;
 memcpy(rows,next,sizeof rows);usbCount=n;
 offset=bound(offset,0,n?(n-1)/3:0);
 ++revision;return true;
#endif
}
inline void draw(){
 bool live=fd>=0&&*state.tag;
 auto p=panelNow;
 char text[320]{};
 if(p==Pair&&request.active()){
  back("Ghép điện thoại",false);
  txt(464,28,3,approved?"Đã duyệt":"Xác nhận",approved?cyan:gold,1,103);
  card(10,59,460,100,12,panel);
  brief(23,79,6,request.name,white,250);
  txt(456,79,4,request.method,cyan,1,170);
  txt(23,108,4,request.ip,ice,-1,204);
  txt(23,136,5,state.tag,gold,-1,223);
  txt(353,125,9,request.code,cyan,0,202);
  txt(240,177,4,*feedback?feedback:approved?"Nhập mã 8 số trên điện thoại để hoàn tất.":"So khớp dấu vân tay màu vàng trên điện thoại.",*feedback?gold:ice,0,452);
  card(10,194,460,51,10,rgb(0x0f3d47));
  txt(240,208,4,"Toàn quyền thao tác trên Pi, kể cả Terminal",cyan,0,444);
  txt(240,231,4,"Ghi nhớ điện thoại và tự kết nối lại",white,0,444);
  pill(10,254,215,56,approved?"Hủy yêu cầu":"Từ chối",red,rgb(0x392337),6);
  pill(233,254,237,56,approved?"Chờ điện thoại":"Chấp nhận",approved?muted:bg,approved?panel:cyan,6);
  return;
 }
 if(p==Checking){
  back("Xác nhận quyền",false);
  txt(240,133,6,check.listed&&check.done?"Đã cho phép điều khiển":"Đang xác nhận quyền điều khiển…",cyan,0,454);
  txt(240,175,4,"Pi sẽ về màn hình chính khi xác nhận xong.",ice,0,448);
  return;
 }
 if(p==ConfirmRevoke){
  back(selected.control?"Thu hồi quyền":"Quyền điện thoại",false);
  card(10,63,460,selected.control?174:116,16,panel);
  txt(240,96,7,selected.name,white,0,425);
  if(!selected.control){
   txt(240,127,4,selected.reconnect?"Chỉ xem  ·  Tự kết nối":"Chỉ xem  ·  Theo phiên",ice,0,429);
   txt(240,156,4,"Toàn quyền thao tác trên Pi, kể cả Terminal.",gold,0,429);
   pill(10,188,460,56,"Cho điều khiển",bg,cyan,6);
  }else{
   txt(240,146,5,"Điện thoại này sẽ mất quyền truy cập.",muted,0,429);
   txt(240,181,5,"Muốn kết nối lại, cần ghép đôi mới.",gold,0,429);
  }
  pill(10,254,216,56,"Hủy",white,panel,6);
  pill(234,254,236,56,"Thu hồi",bg,red,6);
  return;
 }
 if(p==Android){
  back("USB Android",false);
  card(10,65,460,176,16,::panel);
  txt(240,93,6,"Cắm riêng một điện thoại",white,0,426);
  txt(240,128,4,"Dùng cáp dữ liệu. Mở khóa điện thoại.",ice,0,426);
  txt(240,157,4,"Có thể gián đoạn truyền tệp và mạng USB.",gold,0,429);
  txt(240,203,5,*feedback?feedback:"Chọn Pi Connect nếu máy hỏi ứng dụng.",cyan,0,429);
  pill(10,254,173,56,"Quay lại",white,::panel,5);
  pill(191,254,279,56,"Bật chế độ phụ kiện",bg,cyan,5);
  return;
 }
 if(p==Devices||p==Usb){
  bool usb=p==Usb;
  int n=usb?usbCount:count;
  back(usb?"Thiết bị USB":"Điện thoại đã ghép");
  if(!n)txt(240,148,6,usb?"Chưa đọc được thiết bị USB":live?"Chưa có điện thoại":"Dịch vụ chưa kết nối",muted,0,423);
  for(int i=0;i<3&&i+offset*3<n;i++){
   int index=bound(i+offset*3,0,usb?31:15),y=61+64*i;
   press::mark(10,y,460,59,11);card(10,y,460,59,11,panel);
   if(usb){
    auto&r=rows[index];
    brief(22,y+18,6,*r.model?r.model:usbpage::title(r.kind),white,372);
    snprintf(text,sizeof text,"%.47s  ·  %.47s  ·  %.47s",r.port,usbpage::title(r.kind),*r.driver?r.driver:"Chưa rõ driver");
    brief(22,y+42,3,text,ice,386);chevron(447,y+30,cyan);
   }else{
    auto&r=devices[bound(index,0,15)];brief(22,y+18,6,r.name,white,302);
    snprintf(text,sizeof text,"%s  ·  %s",r.control?"Điều khiển":"Chỉ xem",r.reconnect?"Tự kết nối":"Theo phiên");
    brief(22,y+42,3,text,ice,302);txt(411,y+30,5,r.control?"Thu hồi":"Quyền",r.control?red:cyan,0,100);
   }
  }
  pill(10,260,143,50,"Trước",offset?white:muted,panel,5);
  snprintf(text,sizeof text,"%d / %d",offset+1,n?(n+2)/3:1);
  txt(240,285,5,text,cyan);
  pill(327,260,143,50,"Sau",n>3*(offset+1)?white:muted,panel,5);
  return;
 }
 back("Trung tâm kết nối");
 card(10,60,460,81,14,panel);
 disc(27,83,5,live?cyan:gold);
 txt(42,83,6,live?(*state.ip&&strcmp(state.ip,"-")?state.ip:"Chưa có IP"):"Chờ Pi Connect",white,-1,228);
 snprintf(text,sizeof text,"%d điện thoại  ·  %d việc",state.linked,state.tasks);
 txt(456,83,3,text,cyan,1,195);
 if(*feedback)snprintf(text,sizeof text,"%s",feedback);
 else if(state.seconds)snprintf(text,sizeof text,"Mở Pi Connect trên điện thoại  ·  còn %d giây",state.seconds);
 else if(live)snprintf(text,sizeof text,"%s  ·  %d USB  ·  %d máy in",state.ap?"Đang phát Wi-Fi":"LAN / Wi-Fi",state.usb,state.printers);
 else strcpy(text,"Các công cụ trên Pi vẫn dùng được.");
 brief(23,117,4,text,ice,433);
 pill(10,148,226,50,request.active()?"Xem yêu cầu":state.seconds?"Chờ ghép đôi":"Ghép điện thoại",live?bg:muted,live?cyan:edge,5);
 snprintf(text,sizeof text,"Đã ghép  ·  %d",count);
 pill(244,148,226,50,text,white,panel,5);
 pill(10,205,226,50,"Wi-Fi / mã QR",blue,panel,5);
 pill(244,205,226,50,"USB Android",live?blue:muted,panel,5);
 pill(10,262,226,50,"Thiết bị USB",white,panel,5);
 pill(244,262,226,50,"Máy in",white,panel,5);
}
inline void tap(int x,int y){
 if(m.page!=CONNECT||x<0||x>=480||y<0||y>=320)return;
 bool backTap=x<123&&y<54;
 if(backTap){
  if(panelNow==Center)m.set(origin);
  else if(panelNow==ConfirmRevoke)setPanel(Devices);
  else setPanel(Center);
  return;
 }
 bool list=panelNow==Usb||panelNow==Devices;
 if((list||panelNow==Center)&&x>=405&&y<54){m.set(HOME);return;}
 if(x<10||x>=470||m.now<protectUntil)return;
 char msg[120]{};
 auto selectedPanel=panelNow;
 if(selectedPanel==Pair&&request.active()){
  if(m.now>=pairDeadline)return;
  if(y>=254&&y<310){
   if(x<225){
    snprintf(msg,sizeof msg,"DENY\t%s",request.id);
    if(post(msg)){request=Invitation{};approved=false;pairDeadline=0;setPanel(Center);}
   }else if(x>=233&&!approved){
    snprintf(msg,sizeof msg,"ACCEPT\t%s\t1\t1\t1",request.id);
    if(post(msg)){approved=true;feedback[0]=0;++revision;}
   }
  }
  return;
 }
 if(selectedPanel==ConfirmRevoke){
  if(!*selected.id||fd<0||!*state.tag)return;
  if(y>=188&&y<244&&!selected.control){
   if(request.active()){setPanel(Pair);strcpy(feedback,"Hãy xử lý yêu cầu ghép đang chờ trước.");return;}
   Device target=selected;
   if(phonegrant::start(target.id))confirmDevice(target.id,target.reconnect,true);
   else{setPanel(Center);strcpy(feedback,"Chưa cấp được quyền. Mở Đã ghép để thử lại.");}
   return;
  }
  if(y>=254&&y<310){
   if(x<226)setPanel(Devices);
   else if(x>=234){
    snprintf(msg,sizeof msg,"REVOKE\t%s",selected.id);
    if(post(msg))setPanel(Devices);
   }
  }
  return;
 }
 if(selectedPanel==Android){
  if(y>=254&&y<310){
   if(x<183)setPanel(Center);
   else if(x>=191&&post("AOA")){strcpy(feedback,"Đang chuyển sang chế độ phụ kiện…");protectUntil=m.now+5000;}
  }
  return;
 }
 if(list){
  int n=selectedPanel==Usb?usbCount:count;
  if(y>=260&&y<310){
   if(x<153&&offset>0)--offset;
   if(x>=327&&3*(offset+1)<n)++offset;
  }else if(y>=61&&y<253&&(y-61)%64<59){
   int i=offset*3+(y-61)/64;
   if(i<0||i>=n||i>=32)return;
   if(selectedPanel==Usb){
    usbpage::info=rows[i];m.set(USBINFO);
   }else{
    selected=devices[bound(i,0,15)];setPanel(ConfirmRevoke);
   }
  }
  return;
 }
 if(selectedPanel!=Center||y<148||y>=312||(y-148)%57>=50||(x>=236&&x<244))return;
 bool available=fd>=0&&*state.tag;
 switch((y-148)/57*2+(x>=244)){
  case 0:
   if(request.active())setPanel(Pair);
   else if(available&&!state.seconds&&post("ARM")){feedback[0]=0;protectUntil=m.now+1200;}
   break;
  case 1:setPanel(Devices);break;
  case 2:m.set(WIFI);break;
  case 3:if(available)setPanel(Android);break;
  case 4:setPanel(Usb);break;
  case 5:m.set(PRINTER);break;
 }
}
}
