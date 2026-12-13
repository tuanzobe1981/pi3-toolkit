#pragma once
#include "usb-plug.h"
#include "usb-page.h"
namespace camerabar {
inline void attach(Ms);
inline void reset();
inline void complete(const inventory::Record&);
}
namespace plug {
enum Reason {Idle,Waiting,MissingIP,NoDevice,Ambiguous,Router,Stale,Unknown,Incomplete,Reading,Ready,Disconnected};
struct Decision{
 Reason why=Idle;
 unsigned seen=0;
 bool latched=false;
 uint32_t host=0,self=0;
 uint8_t mac[6]{};
 Ms next=0;
 void reset(){*this=Decision{};}
 Reason pause(Reason r){seen=0;why=r;return r;}
 Reason consider(const ipscan::Cache&c,bool validRoutes){
  auto&l=c.links[0];
  if(latched)return why;
  if(c.unavailable||!validRoutes)return pause(Reading);
  if(!l.online)return pause(Waiting);
  if(!l.self||!l.mask)return pause(MissingIP);
  if(l.gateway)return pause(Router);
  if(l.count>1||l.limited)return pause(Ambiguous);
  if(!l.count)return pause(NoDevice);
  auto&p=l.rows[0];
  const bool same=seen&&host==p.addr&&self==l.self&&!memcmp(mac,p.mac,6);
  if(!p.recent()&&!same)return pause(Stale);
  char addr[16];ipscan::textIP(p.addr,addr);
  if(!field.privateHost(addr))return pause(Incomplete);
  if(!seen||host!=p.addr||self!=l.self||memcmp(mac,p.mac,6)){
   host=p.addr;self=l.self;memcpy(mac,p.mac,6);seen=1;
   return why=Waiting;
  }
  if(seen<3)++seen;
  return why=seen>=3?Ready:Waiting;
 }
 bool connect(const inventory::Record&record){
  if(latched||why!=Ready||seen!=3)return false;
  latched=true;
  if(device::kind(record)==device::Unknown){why=Unknown;return false;}
  char addr[16];ipscan::textIP(host,addr);
  if(!device::launch(record,addr,true)){
   if(device::kind(record)==device::Printer)return device::launch(record,addr,false);
   if(device::kind(record)==device::Camera){
    m.set(CAMERA);device::destination=CAMERA;device::fromScanner=false;
    strcpy(device::preset,addr);return true;
   }
   why=Incomplete;return false;
  }
  return true;
 }
};
static Decision monitor;
enum class Route {None,Wire,Usb};
struct Run{
 Route route=Route::None;
 Ms began=0;
 int previous=-1;
 bool conflict=false,printer=false;
 ipscan::Peer first{};
 void track(const ipscan::Cache&c){
  const auto&l=c.links[0];
  if(c.unavailable||!l.online)return;
  if(l.gateway||l.count>1||l.limited){conflict=true;return;}
  if(!l.count)return;
  const auto&p=l.rows[0];
  if(!first.addr){first=p;return;}
  if(p.addr!=first.addr||memcmp(p.mac,first.mac,6))conflict=true;
 }
 static constexpr Ms duration=60000;
 bool running()const{return route!=Route::None;}
 int left(Ms now)const{return !running()||now<began||now-began>=duration?0:int((duration-(now-began)+999)/1000);}
 void start(Route src,Ms now){
  bool overlap=running()&&(route!=src||conflict);
  *this=Run{};route=src;began=now;conflict=overlap;previous=60;
 }
 void stop(){*this=Run{};}
};
static Run run;
static bool active=false,attached=false,usbActive=false,bootChecked=false;
static Ms until=0;
static Reason note=Idle;
inline bool report(Reason r,Ms now){
 note=r;until=now+(r==Waiting?Run::duration:13000);return true;
}
inline void status(){
 if(m.page!=HOME||note==Idle||(!run.running()&&m.now>=until))return;
 const char*line2="Chưa có hồ sơ phù hợp";
 switch(note){
  case MissingIP:line2="Pi chưa có IP. Kiểm tra DHCP hoặc Nối thẳng.";break;
  case NoDevice:line2="Chưa thấy địa chỉ. Kiểm tra nguồn và dải IP.";break;
  case Ambiguous:line2="Nhiều thiết bị. Chọn máy trong IP Scanner.";break;
  case Router:line2="Đang nối mạng qua router. Mở IP Scanner.";break;
  case Stale:line2="Địa chỉ cũ. Chưa xác nhận được liên kết.";break;
  case Unknown:line2="Kiểm tra loại thiết bị và hồ sơ đã lưu.";break;
  case Reading:line2="Chưa đọc được thông tin kết nối.";break;
  case Incomplete:line2="Thiếu thông tin. Kiểm tra lại hồ sơ.";break;
  case Disconnected:line2="Đã hủy lượt quét. Kiểm tra dây và nguồn.";break;
  default:break;
 }
 card(12,174,456,75,13,edge);card(13,175,454,73,12,bg);
 if(note==Waiting){
  if(run.route==Route::Wire&&camerabar::badge==camerabar::Checking){
   txt(34,197,5,"Nhận diện qua LAN",cyan,-1,305);
   txt(34,225,4,"Chạm biểu tượng để tìm IP camera",white,-1,305);
  }else{
  txt(34,197,6,"Phát hiện thiết bị",cyan,-1,305);
  txt(34,225,5,"Đang quét thiết bị…",white,-1,305);
  }
  box(343,188,1,46,edge);
  if(run.running()){
   char b[16];snprintf(b,sizeof b,"%d s",run.left(m.now));
   txt(403,211,8,b,cyan,0,106);
   card(34,240,1+int((60-run.left(m.now))*285/60),3,1,cyan);
  }
  return;
 }
 if(note!=Disconnected&&(camerabar::badge==camerabar::Identified||camerabar::badge==camerabar::VideoHint||camerabar::badge==camerabar::UnknownIP)){
  txt(240,197,6,camerabar::badge==camerabar::Identified?"Đã nhận diện camera":camerabar::badge==camerabar::VideoHint?"Có thông báo video ONVIF":"Có thiết bị tự báo IP",cyan,0,430);
  txt(240,225,4,"Chạm biểu tượng camera trên thanh trạng thái",white,0,430);return;
 }
 txt(240,197,6,note==Disconnected?"Đã ngắt kết nối":"Không nhận dạng được thiết bị",gold,0,432);
 txt(240,225,4,line2,white,0,430);
}
inline bool mayOpen(){return !m.asleep&&(m.page==HOME||m.page==MENU||m.page==UTILITIES||m.page==EXTRAS);}
inline void clearRun(){
 run.stop();workingScan=false;m.touched=m.now;
}
inline void cancel(){
 if(!run.running())return;
 clearRun();note=Idle;monitor.reset();
}
inline void begin(Route src,Ms now){
 m.asleep=false;
 if(m.page!=HOME)m.set(HOME);
 run.start(src,now);monitor.reset();workingScan=true;
 m.touched=now;report(Waiting,now);
}
inline void recheck(){
 bool example=illustrationOnly;
 usbActive=false;begin(Route::Usb,m.now);run.printer=!example&&usbplug::stillPrinter();
}
inline bool cableDown(Ms now){
 camerabar::reset();camip::close();
 bool was=attached;attached=false;monitor.reset();
 if(active&&m.page==device::destination){device::pending.reset();m.set(HOME);}
 active=false;
 if(run.route==Route::Usb)return false;
 bool scanning=run.route==Route::Wire;
 if(scanning)clearRun();
 return (was||scanning)&&report(Disconnected,now);
}
inline bool finishScan(Ms now,bool validUsb,const inventory::Record&record,const usbinfo::Info*info=nullptr){
 if(!run.running()||now<run.began||run.left(now)>0)return false;
 const auto current=run;clearRun();note=Idle;
 if(m.page!=HOME||m.asleep)return true;
 if(current.conflict)return report(Ambiguous,now);
 if(current.route==Route::Usb){
  if(!current.printer||!validUsb){
   if(info&&info->kind!=usbinfo::Unknown&&info->kind!=usbinfo::Printer){
    usbpage::info=*info;m.set(USBINFO);usbActive=true;return true;
   }
   return report(Unknown,now);
  }
  field.selectSinglePrinter=true;m.set(PRINTER);field.selectSinglePrinter=false;
  field.usbInfo(0);usbActive=true;return true;
 }
 if(!attached)return report(Disconnected,now);
 if(monitor.why==Ready&&monitor.connect(record)){active=true;return true;}
 if(monitor.why==Ready||monitor.why==Waiting||monitor.why==Idle)return report(Unknown,now);
 return report(monitor.why,now);
}
inline bool usbEvent(usbplug::Notice e,Ms now){
 using usbplug::Notice;
 if(e==Notice::Inserted&&(mayOpen()||m.page==HOME||usbActive)){usbActive=false;begin(Route::Usb,now);return true;}
 if(e==Notice::Removed){
  if(usbActive&&(m.page==PRINTER||m.page==USBINFO)){usbActive=false;m.set(HOME);return report(Disconnected,now);}
  if(run.route==Route::Usb){clearRun();return report(Disconnected,now);}
 }
 if(run.route==Route::Usb){
  if(e==Notice::Printer)run.printer=true;
  if(e==Notice::Unknown)run.printer=false;
 }
 return false;
}
inline bool poll(Ms now){
#if defined(PI3UI_FAKE_SPI) || defined(PI3_FIELD_TEST)
 (void)now;(void)bootChecked;return false;
#else
 if(!field.allowed()||m.page==BOOT)return false;
 bool expired=note!=Idle&&now>=until&&until&&!run.running();
 if(expired){note=Idle;until=0;}
 bool repaint=expired&&m.page==HOME;
 if(active&&m.page!=device::destination)active=false;
 if(usbActive&&m.page!=PRINTER&&m.page!=USBINFO)usbActive=false;
 if(run.running()&&m.page!=HOME)cancel();
 if(!mayOpen()&&m.page!=HOME&&!usbActive&&!active)return repaint;
 static Ms next=0;
 const bool countdown=run.running()&&run.left(now)!=run.previous;
 if(now<next&&!countdown)return repaint;
 next=now+400;
 if(usbEvent(usbplug::event(now),now))repaint=true;
 int fd=open("/sys/class/net/eth0/carrier",O_RDONLY|O_CLOEXEC|O_NONBLOCK);
 char link=0;
 if(fd>=0){if(read(fd,&link,1)!=1)link=0;::close(fd);}
 if(link=='0'&&attached)repaint=cableDown(now)||repaint;
 if(link=='1'&&!attached&&(mayOpen()||m.page==HOME)){
  attached=true;
  // A LAN already present when the user starts the UI is not a fresh insertion.
  if(bootChecked){begin(Route::Wire,now);if(!run.conflict)camerabar::attach(now);repaint=true;}
 }
 bootChecked=true;
 if(!run.running())return repaint;
 int left=run.left(now);
 if(left==run.previous)return repaint;
 run.previous=left;
 if(run.route==Route::Wire){
  if(link!='1')monitor.pause(Reading);
  else {
   ipscan::Cache c{};c.readLinux();
   run.track(c);auto why=monitor.consider(c,c.routeRead);
   if(why==Ambiguous||why==Router)run.conflict=true;
  }
 }
 if(left)return true;
 inventory::Record record{};
 if(run.route==Route::Wire&&monitor.why==Ready&&!run.conflict)record=inventory::lookup(monitor.mac,false);
 usbinfo::Info info{};usbplug::Device dev{};
 const bool usb=run.route==Route::Usb&&!run.conflict;
 const bool printer=usb&&run.printer&&usbplug::stillPrinter();
 const bool identified=usb&&!printer&&usbplug::currentDevice(dev)&&usbinfo::read(dev,info);
 if(run.route==Route::Wire)camerabar::complete(record);
 return finishScan(now,printer,record,identified?&info:nullptr);
#endif
}
}
