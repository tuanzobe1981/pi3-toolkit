#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST)
#error "Requires mock screens and service"
#endif
#define main pi_main
#include "../main.cpp"
#undef main
#include <cassert>
#include <string>
static std::string message;
static int sent=0;
bool catchField(bool media,const char*data){assert(!media);message=data;++sent;return true;}
static ipscan::Cache example(){
 ipscan::Cache c{};auto&l=c.links[0];l.online=true;l.self=0x0a01020au;l.mask=0xffffff00;
 ipscan::Peer p{0x0a01022au,{2,0,0,0,0,5},NUD_REACHABLE};l.add(p);return c;
}
static void stability(plug::Decision&d,ipscan::Cache&c){
 assert(d.consider(c,true)==plug::Waiting);assert(d.consider(c,true)==plug::Waiting);
 assert(d.consider(c,true)==plug::Ready);
}
int main(){
 using namespace plug;
 m.set(HOME);field.live=true;field.stateFile="state";field.picFile="pic";
 auto c=example();auto&l=c.links[0];Decision d{};
 assert(d.consider(c,false)==Reading);l.online=false;assert(d.consider(c,true)==Waiting);
 l.online=true;l.self=0;assert(d.consider(c,true)==MissingIP);
 c=example();l.gateway=0x0a010201;assert(d.consider(c,true)==Router);
 c=example();l.count=0;assert(d.consider(c,true)==NoDevice);
 c=example();l.count=2;assert(d.consider(c,true)==Ambiguous);
 c=example();l.limited=true;assert(d.consider(c,true)==Ambiguous);
 c=example();l.rows[0].state=NUD_STALE;assert(d.consider(c,true)==Stale);
 c=example();l.rows[0].addr=0xc0000201;assert(d.consider(c,true)==Incomplete);
 c=example();assert(d.consider(c,true)==Waiting);l.rows[0].mac[5]=6;
 stability(d,c);assert(!d.connect(inventory::Record{})&&d.why==Unknown&&d.latched&&!sent);
 d.reset();c=example();stability(d,c);
 inventory::Record clock{"T","Máy chấm công","","","CHAMCONG 5001","2026-12-12 09:30",true};
 assert(d.connect(clock)&&message=="clockin 10.1.2.42 5001"&&sent==1&&m.page==ATTENDANCE);
 assert(!d.connect(clock)&&sent==1);active=attached=true;
 assert(cableDown(5500)&&m.page==HOME&&!active&&!attached&&message=="close");
 int previous=sent;
 d.reset();stability(d,c);strcpy(clock.services,"");assert(d.connect(clock)&&m.page==ATTENDANCE&&sent==previous&&!field.tcpPort);
 m.set(HOME);d.reset();stability(d,c);
 inventory::Record printer{"P","Máy in","Canon","","IPP 631","2026-12-12 09:30",true};
 assert(d.connect(printer)&&message=="printer 10.1.2.42"&&sent==previous+1&&m.page==PRINTER);
 m.set(HOME);d.reset();stability(d,c);
 inventory::Record camera{"C","Camera IP","","","CAM 1","2026-12-12 09:30",true};
 assert(d.connect(camera)&&message=="camera 0"&&m.page==CAMERA&&!field.watch);
 active=attached=true;note=Idle;assert(cableDown(8000)&&device::pending.index==-1&&m.page==HOME);
 d.reset();stability(d,c);strcpy(camera.services,"RTSP 12345");
 assert(d.connect(camera)&&m.page==CAMERA&&field.camera.brand<0&&!strcmp(device::preset,"10.1.2.42"));
 fieldTap(78,109);assert(!strcmp(field.camera.address,"10.1.2.42")&&!field.watch);
 m.set(HOME);assert(!*device::preset);
 m.asleep=true;assert(!mayOpen());m.asleep=false;m.set(FILES);assert(!mayOpen());
 m.set(HOME);m.now=8001;assert(mayOpen());render();assert(!poll(m.now));
 m.sleepChoice=0;
 using usbplug::Notice;
 auto now=Ms(1)<<35;
 m.tick(now);assert(m.asleep);
 assert(usbEvent(Notice::Inserted,now)&&!m.asleep&&workingScan&&run.left(now)==60);
 int n=sent;
 for(int j=0;j<60;j++){
  m.tick(now+Ms(j)*1000+999);render();assert(!m.asleep&&m.page==HOME&&run.left(m.now)==60-j);
  assert(!finishScan(m.now,true,printer)&&n==sent);
 }
 assert(!finishScan(now-1,true,printer));
 assert(usbEvent(Notice::Removed,m.now)&&!workingScan&&note==Disconnected);
 m.tick(now+=60100);assert(usbEvent(Notice::Inserted,now));assert(run.left(now)==60);
 usbEvent(Notice::Printer,now+1100);m.tick(now+=60000);
 assert(finishScan(m.now,true,printer)&&m.page==PRINTER&&message=="usb 0"&&sent==n+1);
 assert(!finishScan(m.now,true,printer)&&sent==n+1);
 assert(usbEvent(Notice::Removed,m.now)&&m.page==HOME&&!usbActive);
 assert(usbEvent(Notice::Inserted,now));usbEvent(Notice::Printer,now+1100);
 m.tick(now+=60000);assert(finishScan(now,false,printer)&&note==Unknown&&m.page==HOME);
 for(int k=0;k<4;k++){
  assert(usbEvent(Notice::Inserted,now));usbEvent(Notice::Unknown,now+1200);
  usbpage::demo(k);auto info=usbpage::info;m.tick(now+=60000);
  assert(finishScan(now,false,{},&info)&&m.page==USBINFO&&usbpage::info.kind==info.kind);
  render();m.tick(now+=86400000);assert(!m.asleep&&hit(180,287)==RECHECK_USB);
  act(RECHECK_USB,230);assert(m.page==HOME&&run.left(now)==60&&usbpage::info.kind==usbinfo::Unknown);
  assert(usbEvent(Notice::Removed,now)&&!run.running());
 }
 begin(Route::Wire,now);attached=true;c=example();run.track(c);stability(monitor,c);
 c.links[0].rows[0].mac[5]^=1;run.track(c);assert(run.conflict);
 m.tick(now+=60000);assert(finishScan(now,false,printer)&&m.page==HOME&&note==Ambiguous);
 begin(Route::Usb,now);begin(Route::Wire,now);assert(run.conflict);
 m.tick(now+=60000);assert(finishScan(now,true,printer)&&note==Ambiguous);
 begin(Route::Wire,now);m.set(MENU);assert(!run.running()&&!workingScan&&!finishScan(now+62000,true,printer));
 m.set(HOME);begin(Route::Wire,now);attached=true;c=example();stability(monitor,c);
 c.links[0].rows[0].state=NUD_STALE;assert(monitor.consider(c,true)==Ready);
 m.tick(now+=60000);assert(finishScan(now,false,printer)&&m.page==PRINTER&&message=="printer 10.1.2.42");
 assert(cableDown(now)&&m.page==HOME&&!active);
 puts("PASS 60 seconds, no action at 59999 ms, 60 countdown values, USB wake / removal / reconnect / wrong identity / storage / Wi-Fi / audio / webcam / recheck / conflict / single dispatch");
 puts("PASS single LAN peer, carrier loss, no IP, gateway, multiple devices, address change, untrusted or stale record, explicit clock port, IPP, camera profile, no repeat, sleep and busy screen");
}
