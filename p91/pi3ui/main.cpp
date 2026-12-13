#include "screens.h"
#include "touch.h"
#include "ai-fields.h"
#include "ai-overlay.h"
#include "mouse.h"
#include "usb-keys.h"
#include "hw.h"
#include "light.h"
#include "connect-link.h"
#include <time.h>
#include <signal.h>
#include <stdlib.h>
#include <errno.h>
#include "performance.h"
static volatile sig_atomic_t finish=0;
static void done(int){finish=1;}
static Ms mono(){
 timespec t{};clock_gettime(CLOCK_MONOTONIC,&t);
 return (Ms)t.tv_sec*1000+t.tv_nsec/1000000;
}
static void restore(const char*path){
 if(!path)return;
 FILE*f=fopen(path,"r");if(!f)return;
 int a,b,c,d,e=1,hz=4;
 int fields=fscanf(f,"PI31 %d %d %d %d %d %d",&a,&b,&c,&d,&e,&hz);
 if(fields>=4){
  if(fields>=5&&e>=0&&e<5)m.sleepChoice=e;
  if(fields==6&&speed.available){
   if(indexHz(hz)>=0)speed.saved=speed.selected=hz;
   else if(hz==4||hz==6||hz==8)speed.saved=speed.selected=4;
  }
  m.bright=bound(a,10,100);m.volume=bound(b,0,100);m.compat=c;m.speaker=bool(d);
 }
 fclose(f);
}
static void save(const char*path){
 m.changed=false;if(!path)return;saveIssue=true;
 char tmp[512];if(snprintf(tmp,sizeof tmp,"%s-XXXXXX",path)>=(int)sizeof tmp)return;
 int f=mkstemp(tmp);if(f<0){perror("preferences");return;}
 bool ok=dprintf(f,"PI31 %d %d %d %d %d %d\n",m.bright,m.volume,m.compat,int(m.speaker),m.sleepChoice,speed.saved)>0&&fsync(f)==0;
 if(close(f))ok=false;
 if(!ok||rename(tmp,path)){perror("preferences");unlink(tmp);}else saveIssue=false;
}
// Keep active splash pixels intact while building the complete first home frame.
static bool handoff(bool ready,bool wallpaperReady){
 if(m.page!=BOOT||!ready||!wallpaperReady)return false;
 memcpy(front,pixels,sizeof pixels);
 home(); memcpy(readyHome,pixels,sizeof pixels);memcpy(pixels,front,sizeof pixels);
 m.set(HOME);memcpy(pixels,readyHome,sizeof pixels);return true;
}
static void show(bool deferBrightness=false){
 static int prev=-1;
 int level=m.bright;
 if(deferBrightness&&!hwLight&&prev>0)level=prev;
 if(hwLight&&level!=prev&&prev!=-1&&light_set(level)!=0)hwLight=false;
 if(hwLight||level==100)hw_show(pixels);
 else {
  static Color lut[65536];static int scale=-1;
  if(scale!=level){for(int j=0;j<65536;j++)lut[j]=mix(0,Color(j),level*256/100);scale=level;}
  for(int i=0;i<W*H;i++)front[i]=lut[pixels[i]];
  hw_show(front);
 }
 if(hwLight&&prev==-1&&!hw_fault()&&light_set(level)!=0)hwLight=false;
 prev=level;
}
static bool ppm(const char* dir,const char* name){
 char path[640];
 if(snprintf(path,sizeof path,"%s/%s.ppm",dir,name)>=(int)sizeof path)return false;
 FILE*file=fopen(path,"wb");if(!file)return false;
 fprintf(file,"P6\n480 320\n255\n");
 for(auto v:pixels){
  fputc((v>>11)*255/31,file);fputc(((v>>5)&63)*255/63,file);fputc((v&31)*255/31,file);
 }
 return !ferror(file)&&fclose(file)==0;
}
static int preview(const char*dir,const char*qr){
 illustrationOnly=true;top.bars=3;top.lan=true;strcpy(top.ssid,"Mạng minh họa");
 updateClock(1797038802);
 strcpy(wifiState.state,"online");strcpy(wifiState.name,"Mạng minh họa");strcpy(wifiState.ip,"192.0.2.12");
 speed.current=speed.selected=speed.saved=16;startArt();
 for(int i=0;i<=TRIAL;i++){
  if(i==SPEED){speed.selected=18;}
  if(i==TRIAL){speed.begin(m.now);speed.current=18;}
  m.set(View(i));if(i==SYSINFO)sysInfo.update(m.now,false);
  m.tick(m.now+625);render();if(!ppm(dir,ids[i]))return 1;
 }
 m.tick(m.now+2000);render();if(!ppm(dir,"trial-keep"))return 1;
 speed=Mode{};m.set(WIFI);confirmNetwork=true;render();if(!ppm(dir,"wifi-confirm"))return 1;
 confirmNetwork=false;strcpy(wifiState.state,"error");strcpy(wifiState.note,"SSH đang hoạt động");render();if(!ppm(dir,"wifi-ssh"))return 1;
 wifiState=Network{};strcpy(wifiState.state,"offline");render();if(!ppm(dir,"wifi-offline"))return 1;
 strcpy(wifiState.state,"online");strcpy(wifiState.name,"Mạng minh họa");
 m.set(SAVED);savedWifi.count=3;
 strcpy(savedWifi.items[0].name,"Mạng minh họa");savedWifi.items[0].active=savedWifi.items[0].automatic=true;
 strcpy(savedWifi.items[1].name,"Wi-Fi phòng khách");savedWifi.items[1].automatic=true;
 strcpy(savedWifi.items[2].name,"Quán cà phê");savedWifi.items[2].open=true;
 render();if(!ppm(dir,"wifi-saved"))return 1;
 savedWifi.ask=2;render();if(!ppm(dir,"wifi-auto-open"))return 1;
 m.set(WIFI);
 entry.count=5;strcpy(entry.names[0],"Mạng minh họa");strcpy(entry.names[1],"Wi-Fi phòng khách");
 strcpy(entry.names[2],"Studio 5G");m.set(NETLIST);render();if(!ppm(dir,"networks"))return 1;
 entry.choose(nullptr);m.set(KEYPAD);render();if(!ppm(dir,"wifi-manual"))return 1;
 entry.choose(entry.names[1]);for(int n=0;n<10;n++)entry.append('x');
 render();if(!ppm(dir,"keyboard"))return 1;
 entry.caps=true;render();if(!ppm(dir,"keyboard-shift"))return 1;
 entry.caps=false;entry.layout=1;render();if(!ppm(dir,"keyboard-numbers"))return 1;
 entry.layout=2;render();if(!ppm(dir,"keyboard-symbols"))return 1;
 m.set(VERIFY_WIFI);render();if(!ppm(dir,"wifi-local-confirm"))return 1;
 entry.clean();render();if(!ppm(dir,"wifi-open-confirm"))return 1;
 transfer.ok=true;auto& t=transfer.info; t.space=427;
 m.page=IMPORT;render();if(!ppm(dir,"receive"))return 1;
 t.ttl=532;strcpy(t.address,"http://192.0.2.12:8766");strcpy(t.pin,"12345678");
 transfer.linkQR.qr("assets/receive-demo.pbm");render();if(!ppm(dir,"receive-open"))return 1;
 transfer.clear();
 m.set(FILES);
 const char* fmNames[]={"files","files-common","files-actions","files-rename"};
 for(int k=0;k<4;k++){fm.demo(k);render();if(!ppm(dir,fmNames[k]))return 1;}
 m.set(WIFI);
 if(qr){
  m.set(WIFI);
  strcpy(wifiState.state,"ap");strcpy(wifiState.name,"PI3-DEMO01 · Mã minh họa");strcpy(wifiState.ip,"192.168.4.1");
  if(!wifiState.qr(qr))return 2;
  render();if(!ppm(dir,"wifi-qr"))return 1;
 }
 m.set(AUDIO);m.speaker=false;render();if(!ppm(dir,"audio-muted"))return 1;
 m.speaker=true;
 const View toolsPages[]={LAN,WIFI_TEST,CAMERA,PC,PHOTO,PRINTER,ATTENDANCE};for(View page:toolsPages){
  m.set(page);field.example(page);render();if(!ppm(dir,ids[page]))return 1;
  if(page==ATTENDANCE){
   auto&f=field.printInput;strcpy(f.address,"192.168.1.42");
   f.begin(CameraForm::Address);render();if(!ppm(dir,"attendance-ip"))return 1;
   f.begin(CameraForm::Address);f.key(33);field.portEdit=true;render();if(!ppm(dir,"attendance-port"))return 1;
   field.portEdit=false;f.begin(CameraForm::Confirm);render();if(!ppm(dir,"attendance-direct"))return 1;
   f.begin(CameraForm::None);field.printerMode=Field::OverLan;field.example(page);
   render();if(!ppm(dir,"attendance-result"))return 1;
  }
  if(page==PRINTER){
   field.printerMode=Field::Choose;render();if(!ppm(dir,"printer-modes"))return 1;
   field.printerMode=Field::USB;field.example(page);render();if(!ppm(dir,"printer-usb"))return 1;
   field.printerMode=Field::Setup;auto&f=field.printInput;strcpy(f.address,"192.168.1.20");
   f.begin(CameraForm::Address);render();if(!ppm(dir,"printer-ip"))return 1;
   f.begin(CameraForm::None);render();if(!ppm(dir,"printer-setup"))return 1;
   f.begin(CameraForm::Confirm);render();if(!ppm(dir,"printer-direct"))return 1;
   f.begin(CameraForm::None);field.printerMode=Field::OverLan;field.example(page);
   render();if(!ppm(dir,"printer-lan"))return 1;
  }
  if(page==PHOTO){field.largePhoto=true;render();if(!ppm(dir,"photo-full"))return 1;}
  if(page==CAMERA){
   field.camera.choose(0);field.example(page);render();if(!ppm(dir,"camera-hikvision"))return 1;
   field.camera.begin(CameraForm::Address);render();if(!ppm(dir,"camera-ip"))return 1;
   field.camera.begin(CameraForm::Password);render();if(!ppm(dir,"camera-password"))return 1;
   field.camera.begin(CameraForm::Confirm);render();if(!ppm(dir,"camera-direct"))return 1;
   field.camera.choose(3);field.example(page);render();if(!ppm(dir,"camera-profiles"))return 1;
  }
  if(page==LAN){
   field.start(Field::Detail);field.example(page);render();if(!ppm(dir,"network-detail"))return 1;
   field.start(Field::Net);field.current.status=Field::Warn;field.received=true;
   strcpy(field.current.rows[0],"Chưa thấy liên kết");
   strcpy(field.current.rows[1],"Kiểm tra dây và cổng mạng.");
   render();if(!ppm(dir,"network-disconnected"))return 1;
  }
 }
 m.set(IPSCAN);
 const char* pages[]={"ipscan","ipscan-next","ipscan-wifi","ipscan-detail","ipscan-empty",
 "ipscan-detail2","ipscan-detail3","ipscan-detail4","ipscan-detail5","ipscan-detail6",
 "ipscan-detail7","ipscan-detail8","ipscan-detail9"};
 for(int j=0;j<13;j++){ipscan::demo(j);render();if(!ppm(dir,pages[j]))return 1;}
 const char*linked[]={"linked-camera","linked-printer","linked-clock"};
 for(int k=0;k<3;k++){
  m.set(IPSCAN);ipscan::demo(6+k);ipscan::tap(350,287);
  if(m.page!=(k==0?CAMERA:k==1?PRINTER:ATTENDANCE))return 1;
  field.example(m.page);
  if(k){
   field.current.status=Field::Ok;auto&rows=field.current.rows;
   strcpy(rows[0],k==1?"Máy in kế toán · IPP":"Máy chấm công");
   strcpy(rows[1],"IP Pi   192.0.2.8");
   strcpy(rows[2],k==1?"IP máy in   192.0.2.82":"IP thiết bị   192.0.2.114");
   strcpy(rows[3],k==1?"IPP 631   Đã nhận trạng thái":"TCP 5001   Đã kết nối");
   strcpy(rows[4],k==1?"Đang rảnh":"Chỉ xác nhận kết nối TCP");
   strcpy(rows[5],"Kết quả mô phỏng");
  }
  render();if(!ppm(dir,linked[k]))return 1;
 }
 m.set(HOME);m.sleepChoice=4;m.asleep=false;
 const plug::Reason notes[]={plug::Waiting,plug::MissingIP,plug::Ambiguous,plug::Disconnected,plug::Unknown};
 const char*noteIds[]={"plug-wait","plug-noip","plug-multiple","plug-lost","plug-unknown"};
 for(int k=0;k<5;k++){
  plug::report(notes[k],m.now);render();if(!ppm(dir,noteIds[k]))return 1;
 }
 m.set(USBINFO);
 const char* usbIds[]={"usb-storage","usb-wifi","usb-camera","usb-audio"};
 for(int k=0;k<4;k++){
  usbpage::demo(k);render();if(!ppm(dir,usbIds[k]))return 1;
 }
 m.set(AIMENU);
 const char* aiNames[]={"ai","ai-next","ai-local","ai-confirm","ai-result","ai-result-next","ai-offline","ai-busy"};
 for(int k=0;k<8;k++){aiui::demo(k);render();if(!ppm(dir,aiNames[k]))return 1;}
 return 0;
}
#define CHECK(c) do{if(!(c)){fprintf(stderr,"self-test failed line %d\n",__LINE__);return 1;}}while(0)
static int selftest(){
 updateClock(1797038802);
 CHECK(!strcmp(clockText,"08:26"));startArt();
 const Ms sequence[]={0,612,1250,5000,50000,180000};
 for(Ms t:sequence){m.tick(t);render();CHECK(!handoff(false,true)&&m.page==BOOT);}
 CHECK(!handoff(true,false)&&m.page==BOOT);
 CHECK(handoff(true,true)&&m.page==HOME);
 render();CHECK(memcmp(pixels,readyHome,sizeof pixels)==0);
 Touch touch;auto release=[&](){for(int j=0;j<4;j++)touch.sample(0);};
 auto tap=[&](int x,int y){for(int j=0;j<3;j++)touch.sample(1,x,y);release();};
 tap(241,286);CHECK(m.page==HOME);
 tap(50,290);CHECK(m.page==HOME);tap(238,286);CHECK(m.page==MENU);
 tap(127,116);CHECK(m.page==LAN);tap(29,29);CHECK(m.page==MENU);
 tap(235,90);CHECK(m.page==WIFI_TEST);tap(29,29);CHECK(m.page==MENU);
 tap(390,110);CHECK(m.page==CAMERA);tap(29,29);CHECK(m.page==MENU);
 tap(70,205);CHECK(m.page==PC);tap(39,29);CHECK(m.page==MENU);
 tap(410,205);CHECK(m.page==PHOTO);tap(39,29);CHECK(m.page==MENU);
 tap(420,289);CHECK(m.page==UTILITIES);tap(236,205);CHECK(m.page==PRINTER);
 tap(35,21);CHECK(m.page==UTILITIES);tap(107,102);CHECK(m.page==SYSINFO);
 tap(32,24);CHECK(m.page==UTILITIES);tap(389,120);CHECK(m.page==SETTINGS);
 tap(110,175);CHECK(m.page==DISPLAY);tap(93,123);CHECK(m.bright==10);tap(435,121);CHECK(m.bright==15);
 tap(429,219);CHECK(m.sleepChoice==4);m.tick(m.now+500000);CHECK(m.page==DISPLAY);
 tap(136,218);CHECK(m.sleepChoice==1);
 speed.current=speed.selected=speed.saved=16;
 tap(284,278);CHECK(m.page==SPEED);tap(393,180);CHECK(speed.selected==16);
 tap(225,180);CHECK(speed.selected==18);tap(303,271);CHECK(m.page==TRIAL);
 speed.current=18;tap(300,270);CHECK(speed.saved==16&&speed.testing);
 m.tick(m.now+15100);CHECK(m.page==SPEED&&!speed.testing&&speed.saved==16);
 speed.current=16;tap(224,180);tap(303,275);CHECK(m.page==TRIAL);speed.current=18;
 m.tick(m.now+2100);tap(309,274);CHECK(m.page==SPEED&&speed.saved==18);
 tap(72,270);CHECK(speed.saved==10);speed=Mode{};
 tap(28,25);CHECK(m.page==DISPLAY);tap(26,29);CHECK(m.page==SETTINGS);
 tap(190,270);CHECK(m.page==AUDIO);tap(387,125);CHECK(m.volume==100);
 tap(113,194);CHECK(!m.speaker);tap(300,196);CHECK(m.speaker);
 tap(35,24);CHECK(m.page==SETTINGS);tap(104,92);CHECK(m.page==WIFI);
 strcpy(wifiState.state,"online");tap(266,266);CHECK(confirmNetwork);
 tap(123,270);CHECK(!confirmNetwork);tap(114,269);CHECK(m.page==NETLIST);
 tap(44,276);CHECK(m.page==KEYPAD&&entry.naming);
 tap(27,121);tap(119,177);tap(380,284);CHECK(!entry.naming&&entry.length==0);
 tap(36,232);tap(27,121);CHECK(entry.length==1&&entry.field[0]=='Q');
 tap(38,282);tap(29,122);CHECK(entry.field[1]=='1');
 tap(436,231);CHECK(entry.length==1);tap(451,25);CHECK(entry.revealUntil>m.now);
 tap(33,24);CHECK(m.page==NETLIST&&entry.length==0&&!entry.field[0]);
 tap(53,25);CHECK(m.page==WIFI);tap(23,21);CHECK(m.page==SETTINGS);
 tap(26,30);CHECK(m.page==UTILITIES);tap(33,29);CHECK(m.page==MENU);
 tap(440,25);CHECK(m.page==HOME);tap(240,289);CHECK(m.page==MENU);
 m.tick(m.now+62000);CHECK(m.page==MENU&&!m.asleep);
 tap(440,25);CHECK(m.page==HOME);m.tick(m.now+62000);CHECK(m.asleep);
 tap(104,133);CHECK(!m.asleep&&m.page==HOME);tap(239,285);CHECK(m.page==MENU);
 touch.sample(1,55,140);touch.sample(1,55,142);touch.sample(-1);release();CHECK(m.page==MENU);
 puts("PASS boot / tools / clock / network / camera / PC / printer / system monitor / jack controls / Wi-Fi QR, local keyboard, cancel / display / audio / speed confirmation, timeout and rollback / screen sleep / touch");return 0;
}
// Summary only. No input events read, no personal identifiers or IPs printed.
static int localCheck(){
 mouse::Readers<> readers;
 readers.scan(0);
 int count=0;for(auto&d:readers.slots)if(d.fd>=0)++count;
 printf("MOUSE compatible_evdev=%d\n",count);
 ipscan::Cache observed;observed.readLinux();
 int before[2]={observed.links[0].count,observed.links[1].count};
 auto&b=ipscan::browser;Ms t=mono();b.sync(observed,t,false);
 while(b.busy()&&mono()-t<12500){b.pump(observed,mono());if(b.busy())usleep(80000);}
 if(b.busy())b.finish(mono(),"timeout");
 ipscan::Cache after;after.readLinux();
 bool stable=b.identity.matches(after);
 if(stable){b.leases.merge(after);b.shown.merge(after);}
 printf("AVAHI complete=%d error=%d stable_links=%d limited=%d reason=%s elapsed_ms=%llu eof=%d exit=%d\n",
        b.complete,b.failed,stable,b.limited(),stable?b.reason:"changed",(unsigned long long)b.elapsed,b.eof,b.exitCode);
 for(int i=0;i<2;i++){
  auto&l=after.links[i];int dns=0,dhcp=0;
  if(stable){
   for(int j=0;j<b.shown.count;j++)if(b.shown.records[j].tab==i)++dns;
   for(int j=0;j<b.leases.count;j++)if(b.leases.records[j].tab==i)++dhcp;
  }
  printf("%s link=%d ipv4=%d arp_start=%d announced=%d leased=%d unique=%d only_gateway=%d dhcp_files=%d\n",
    i?"WIFI":"LAN",l.online,l.self!=0,before[i],dns,dhcp,l.count,l.count==1&&l.rows[0].addr==l.gateway,stable?b.files[i]:0);
 }
 b.clear();return 0;
}

int main(int argc,char**argv){
 if(argc==2&&!strcmp(argv[1],"--local-check"))return localCheck();
 if(argc==2&&!strcmp(argv[1],"--self-test")){puts("PI3UI-V091-CONNECT");return selftest();}
 if((argc==3||argc==4)&&!strcmp(argv[1],"--render"))return preview(argv[2],argc==4?argv[3]:nullptr);
 const char *ready=nullptr,*path=nullptr;
 bool display=false;speed.available=false;int startup=4;
 const char*headless=getenv("PI_CONNECT_HEADLESS");
 phone::headless=headless&&!strcmp(headless,"1");
 for(int i=1;i<argc;i++){
  const char *s=argv[i];
  if(!strcmp(s,"--headless"))phone::headless=true;
  else if(!strcmp(s,"--spi-ili9488"))display=speed.available=true;
  else if(!strcmp(s,"--raw"))entry.diagnostic=true;
  else if(!strcmp(s,"--no-touch")||!strcmp(s,"--pwm12")||!strcmp(s,"--swap"))continue;
  else if(++i>=argc)return 2;
  else if(!strcmp(s,"--boot-ready"))ready=argv[i];
  else if(!strcmp(s,"--state"))path=argv[i];
  else if(!strcmp(s,"--weather"))continue; // Accept legacy service argv only.
  else if(!strcmp(s,"--fb"))display=true;
  else if(!strcmp(s,"--spi-hz"))startup=int(strtol(argv[i],nullptr,10)/1000000);
  else if(strcmp(s,"--touch")&&strcmp(s,"--rotate")&&strcmp(s,"--spi-hz")&&strcmp(s,"--cal"))return 2;
 }
 if(!display&&!phone::headless){fprintf(stderr,"Select --headless, --spi-ili9488 or --fb PATH; offline --self-test or --render DIR [DEMO.pbm]\n");return 2;}
 signal(SIGTERM,done);signal(SIGINT,done);
 struct rlimit noCore={0,0};if(setrlimit(RLIMIT_CORE,&noCore)!=0){perror("core limit");return 1;}
 entry.enabled=true;
 speed.saved=speed.current=speed.selected=startup;
 restore(path);
 nature::restore(path);
 if(speed.available&&access("/var/lib/pi3ui/force-4mhz",F_OK)==0){
  speed.saved=speed.selected=4;change();
 }
 if(phone::headless){speed.available=false;speed.apply=false;}
 else if(hw_open(argc,argv)!=0)return 1;
#ifndef PI3UI_FAKE_SPI
 transfer.live=field.live=!entry.diagnostic;
#endif
 hwLight=!phone::headless&&light_open(argc,argv)==1;
 const Ms start=mono();Ms last=0,net=0;time_t prev=0;
 int lastGlow=-1,lastScene=-1;Ms allowAnimation=0;
 bool dirty=true,initial=true,loaded=false,dark=false;Touch touch;mouse::Pointer<> pointer;usbkeys::Keyboard keyboardInput;Perf perf;
 startArt();
 while(!finish&&!hw_fault()){
  bool cursorMove=false;Ms elapsed=mono()-start;View before=m.page;m.tick(elapsed);
  time_t now=time(nullptr);
  if(initial||now!=prev){
   if(uplink::readPath(mono())&&(m.page==HOME||m.page==LAN||m.page==WIFI_TEST))dirty=true;
   if(updateClock(now)&&(m.page==HOME||m.page==SYSINFO))dirty=true;
   if((m.page==HOME||m.page==BOOT)&&top.refresh(mono())&&m.page==HOME)dirty=true;
   prev=now;
  }
  if(elapsed>=net){
   Network old=wifiState;wifiState.refresh();
   if(memcmp(&old,&wifiState,sizeof old)&&(m.page==WIFI||m.page==HOME||m.page==SETTINGS))dirty=true;
   if(strcmp(old.state,wifiState.state))confirmNetwork=false;
   if(m.page==NETLIST&&entry.readScan(elapsed))dirty=true;
   if(m.page==SAVED&&savedWifi.readNew(elapsed))dirty=true;
   if(entry.submitted){
    bool ack=wifiState.is("joining")||wifiState.is("error")||
       (wifiState.is("online")&&memcmp(&old,&wifiState,sizeof old));
    if(ack||elapsed>=entry.replyUntil){
     entry.submitted=false;requestFailed=!ack;dirty=true;
    }
   }
   if(m.page==WIFI&&m.wifiFrom==WIFI_TEST&&wifiState.is("online")&&*wifiState.ip&&
      (old.is("joining")||old.is("ap")||old.is("starting")||strcmp(old.name,wifiState.name)||strcmp(old.ip,wifiState.ip))){
     m.set(WIFI_TEST);dirty=true;
   }
   if(inLocal(m.page)&&wifiState.is("joining")){m.set(WIFI);dirty=true;}
   net=elapsed+((entry.scanPending||entry.submitted||savedWifi.waiting)?200:800);
  }
  if(inLocal(m.page))entry.hold(elapsed);
  if(m.page==KEYPAD&&entry.revealUntil&&elapsed>=entry.revealUntil){entry.revealUntil=0;dirty=true;}
  if(m.page==BOOT){
   if(initial){wallpaper.reload();loaded=true;}
   if(!initial&&handoff(phone::headless||!ready?elapsed>=3750:access(ready,F_OK)==0,loaded))dirty=true;
  }else if(!phone::headless){
   int x=0,y=0;int sample=hw_poll(&x,&y);
   if(phone::blank&&sample>0){phone::wakeLocal();touch=Touch{};sample=0;dirty=true;}
   if(pointer.update(touch,sample,x,y,before!=m.page)){if(pointer.motionOnly)cursorMove=true;else dirty=true;}
   if(keyboardInput.update(touch,sample>0||touch.samples>0||pointer.owner>=0||before!=m.page))dirty=true;
   if(phone::blank&&(touch.samples||pointer.owner>=0||m.touched==elapsed))phone::wakeLocal();
  }
  if(m.page!=BOOT&&phone::pump(before!=m.page||touch.samples||pointer.owner>=0||assist::hand.n))dirty=true;
  apps::reap();
  if(camerabar::step(m.now))dirty=true;
  if(apps::app(m.page)&&(!touch.samples||apps::busy)&&apps::poll(m.now)){
   if(touch.samples)touch=Touch{};
   if(assist::ui.phase!=assist::Off)assist::stop();
   dirty=true;
  }
  if(!touch.samples&&before==m.page&&plug::poll(m.now))dirty=true;
  if(m.page==AIMENU&&!touch.samples&&aiui::poll(m.now))dirty=true;
  if(!m.asleep&&m.page==IPSCAN&&!touch.samples&&ipscan::poll(m.now))dirty=true;
  if(m.page==SYSINFO&&sysInfo.update(elapsed,field.live))dirty=true;
  if(m.asleep)device::pending.reset();
  if((m.page!=PHOTO||!touch.samples)&&field.poll(m.page,mono())){
   device::pending.onReply();
   dirty=true;
   if(m.page==PHOTO&&field.received&&!field.failed&&field.current.status!=Field::Error&&
      (!strcmp(field.current.rows[4],"Đã đặt hình nền")||!strcmp(field.current.rows[4],"Đã khôi phục hình nền"))&&
      !nature::select(-1))strcpy(field.current.rows[4],"Lỗi lưu lựa chọn");
  }
  if(m.page==FILES){static Ms pollAt=0;if(elapsed>=pollAt){if(fm.poll(elapsed))dirty=true;pollAt=elapsed+160;}}
  if(m.page==IMPORT){
   if(elapsed>=transfer.pulse){transfer.send("ping 0");transfer.pulse=elapsed+1200;}
   if(elapsed>=transfer.check){
    if(transfer.refresh(mono()))dirty=true;
    transfer.check=elapsed+180;
   }
  }
  if(m.page==HOME&&before!=HOME&&before!=BOOT){top.refresh(mono());wallpaper.reload();}
  if(before==BOOT&&m.page==HOME&&speed.saved!=speed.current&&speed.available)speed.apply=true;
  if(speed.apply){
   bool changed=changeSpeed();
   if(!changed&&speed.available){fprintf(stderr,"TFT: unable to restore SPI limit\n");speed.saved=4;change();finish=2;break;}
   dirty=true;
  }
  if(before!=m.page){dirty=true;if(before==TRIAL||m.page==TRIAL)touch=Touch{};}
  if(assist::poll(m.now))dirty=true;
  int phase=qt_glow::step();
  if(!pointer.moving(elapsed)&&!touch.samples&&elapsed>=allowAnimation&&nature::due(elapsed,last,lastScene))dirty=true;
  if(m.page==PHOTO&&nature::note&&m.now>=nature::noteTill){nature::note=nullptr;dirty=true;}
  if(m.page==HOME&&!pointer.moving(elapsed)&&!touch.samples&&phase!=lastGlow)dirty=true;
  int rate=m.page==BOOT?25:m.page==TRIAL?40:0;
  if(m.asleep&&!dark){
   light_power(false);box(0,0,W,H,0);hw_show(pixels);dark=true;dirty=false;
  }
  if(!m.asleep&&dark){hw_force_full();dirty=true;}
  if(cursorMove&&!dirty&&!m.asleep&&!dark&&!(rate&&elapsed-last>=Ms(rate))){
   perf.prepare(elapsed);auto us=micros();
   if(!pointer.fast())dirty=true;
   else if(!hw_fault())perf.add(hw_last_stats(),micros()-us);
  }
  if(!m.asleep&&(dirty||(rate&&elapsed-last>=Ms(rate)))){
   if(!(before==BOOT&&m.page==HOME)){
    touch.preparePress();render();press::paint();assist::draw();keyboardInput.draw();pointer.draw();
   }
   perf.prepare(elapsed);auto us=micros();show(touch.target==BRIGHTNESS&&touch.samples>=2);
   if(!hw_fault())perf.add(hw_last_stats(),micros()-us);
   if(dark&&!hw_fault()){light_power(true);dark=false;}
   if(nature::index()>=0)allowAnimation=mono()-start+24;
   lastScene=nature::index()<0?-1:nature::frame();lastGlow=phase;last=elapsed;dirty=initial=false;
   if(before==BOOT&&m.page==HOME&&!hw_fault())fprintf(stderr,"first home frame sent after %llu ms\n",(unsigned long long)(mono()-start));
  }
  if(m.page!=BOOT)phone::flush();
  if(phone::headless)m.changed=false;
  if(m.changed&&(m.now-m.changedAt>650||(before==TRIAL&&m.page!=TRIAL))){
   bool failed=saveIssue;save(path);if(failed!=saveIssue)dirty=true;
  }
  Ms used=mono()-start-elapsed;
  unsigned wait=rate?unsigned(rate):12;
  if(used>=wait)wait=1;else wait-=unsigned(used);
  if(wait>10)wait=10;
  if(wait>6&&pointer.moving(elapsed))wait=6;
  usleep(wait*1000);
 }
 phone::forget();apps::leave();camerabar::reset();camip::close();ipscan::close();
 assist::stop();
 field.changePage(m.page,HOME);
 if((apps::app(m.page)||m.page==CONNECT||m.page==CAMIP||m.page==AIMENU||m.page==USBINFO||m.page==IPSCAN||m.page==SYSINFO||m.page==ATTENDANCE||m.page==PRINTER||m.page==PHOTO||m.page==PC||m.page==CAMERA||m.page==LAN||m.page==WIFI_TEST)&&!hw_fault()){box(0,0,W,H,0);hw_show(pixels);}
 perf.report(mono()-start);
 bool failed=hw_fault()||finish==2;
 if(failed&&speed.available){speed.saved=4;change();}
 if(m.changed&&!phone::headless)save(path);
 if(m.page==IMPORT){transfer.send("close");transfer.send("leave");box(0,0,W,H,0);hw_show(pixels);}
 if(inLocal(m.page)){
  entry.leave();box(0,0,W,H,0);hw_show(pixels);
 }
 light_close();hw_close();return failed?1:0;
}
