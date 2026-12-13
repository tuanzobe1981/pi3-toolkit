#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST)
#error "Offline UI test requires simulated hardware and IPC."
#endif
#define PI3_FIELD_FAKE_CLOCK
#define main pi_entry
#include "../main.cpp"
#undef main
#include <cassert>
#include <string>

static Touch input;
static std::string msg;
static bool media=false;
static int count=0;
bool catchField(bool files,const char*data){
 media=files;msg=data;count++;return true;
}
static void sent(const char*text,bool files=false){
 assert(media==files&&msg==text);msg.clear();
}
static void release(){
 for(int j=0;j<4;j++)input.sample(0);
}
static void tap(int x,int y){
 for(int j=0;j<4;j++)input.sample(1,x,y);
 release();render();
}
static void replace(const char*path,const void*data,size_t n){
 int fd=open("test.part",O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0600);
 assert(fd>=0&&write(fd,data,n)==ssize_t(n));
 assert(!close(fd)&&!rename("test.part",path));
}
static void publish(const char*section,const char*status="ok",int ix=0,
                    const char*lines="Đã kết nối\nB\nC\nD\nXem ảnh\n2\n",Ms when=0){
 char buf[920];when=when?when:fieldTime();
 int n=snprintf(buf,sizeof buf,"F6 %llu %s %s %d\n%s",(unsigned long long)when,section,status,ix,lines);
 assert(n>0&&size_t(n)<sizeof buf);replace(field.path(),buf,n);
 field.check=0;
}
static bool pollNow(){
 bool changed=field.poll(m.page,fieldTime());
 if(changed)render();
 return changed;
}
static void key(int n){
 auto k=keyBox(n);tap(k.x+k.w/2,k.y+k.h/2);
}
static void testConnections(){
 m.set(HOME);release();
 assert(!top.refresh(9000)&&top.bars==-1&&!top.lan);
 const char*t="T6 9500 3 1\nXưởng thử\n";replace(top.file,t,strlen(t));
 assert(top.refresh(9501)&&top.bars==3&&top.lan&&!strcmp(top.ssid,"Xưởng thử"));
 assert(!top.refresh(17499)&&top.refresh(17500)&&top.bars==-1&&!top.lan);
 t="T6 18000 7 1\nwrong\n";replace(top.file,t,strlen(t));assert(!top.refresh(18000));
 updateClock(1797038802);assert(!strcmp(clockText,"08:26"));
 updateClock(0);assert(!strcmp(clockText,"--:--"));
 tap(40,284);assert(m.page==HOME&&!count);
 tap(238,285);assert(m.page==MENU&&!count);
 tap(80,100);assert(m.page==LAN);sent("net");
 publish("wifi");assert(!pollNow()&&!field.received);
 publish("net","ok",0,"wrong\n");assert(!pollNow());
 publish("net","ok",0,"wrong\nB\nC\nD\nE\nF\nextra\n");assert(!pollNow());
 publish("net","ok",0,"\xff\nB\nC\nD\nE\nF\n");assert(!pollNow());
 publish("net","live");assert(!pollNow());
 publish("net","ok",0,"A\nB\nC\nD\nE\nF\n",fieldTime()+600);assert(!pollNow());
 publish("net");assert(!chmod(field.path(),0644)&&!pollNow());
 publish("net");assert(pollNow()&&field.received&&field.current.status==Field::Ok);
 field.pulse=0;pollNow();sent("ping");
 tap(245,285);sent("speedlan");publish("net","busy");assert(pollNow());
 tap(245,285);assert(msg.empty());publish("net");assert(pollNow());
 tap(80,284);sent("detail");publish("detail");assert(pollNow());
 tap(80,284);sent("net");publish("net","warn");assert(pollNow());
 tap(420,275);sent("net");
 assert(field.poll(LAN,field.last+3001)&&field.failed);sent("close");
 tap(30,24);assert(m.page==MENU);sent("close");
 tap(240,116);assert(m.page==WIFI_TEST);sent("wifi");publish("wifi");assert(pollNow());
 tap(231,278);sent("speed");
 tap(80,289);assert(m.page==WIFI);sent("close");
 tap(31,20);assert(m.page==WIFI_TEST);sent("wifi");
 tap(32,29);assert(m.page==MENU);sent("close");
 tap(410,285);assert(m.page==UTILITIES);
 tap(230,200);assert(m.page==PRINTER);sent("discover 0");
 publish("printer","ok",0,"1/2 USB · Test\nB\nC\nD\nE\nF\n");assert(pollNow());
 tap(400,285);sent("discover 1");publish("printer","warn",1,"2/2 LAN · Test\nB\nC\nD\nE\nF\n");assert(pollNow());
 tap(400,285);assert(msg.empty());tap(220,290);sent("discover 0");publish("printer");assert(pollNow());
 tap(425,22);sent("close");assert(field.printerMode==Field::Choose);
 tap(120,116);sent("usb 0");publish("printer","ok",0,"USB 1/2 · Test\nB\nC\nD\nE\nF\n");assert(pollNow());
 tap(400,285);sent("usb 1");publish("printer","warn",1);assert(pollNow());
 tap(226,286);sent("usb 1");publish("printer","warn",1);assert(pollNow());
 tap(74,286);sent("usb 0");tap(40,21);sent("close");assert(field.printerMode==Field::Choose);
 tap(354,125);auto&printer=field.printInput;assert(printer.edit==CameraForm::Address&&!*printer.address);
 auto enter=[](const char*ip){
  tap(410,24);
  while(*ip){char c=*ip++;auto k=ipKey(c=='.'?9:c=='0'?10:c-'1');tap(k.x+25,k.y+21);}
  tap(399,159);
 };
 enter("192.0.2.25");assert(msg.empty()&&!*printer.address&&printer.warning);
 assert(!field.privateHost("127.0.0.1")&&!field.privateHost("10.0.0.255")&&!field.privateHost("192.168.1.0"));
 enter("192.168.1.20");assert(!strcmp(printer.address,"192.168.1.20")&&msg.empty());
 tap(92,279);sent("printer 192.168.1.20");publish("printer");assert(pollNow());
 tap(364,279);sent("printer 192.168.1.20");tap(108,279);sent("close");enter("10.2.3.4");
 tap(364,279);assert(printer.edit==CameraForm::Confirm&&msg.empty());
 tap(92,279);assert(msg.empty()&&printer.edit==CameraForm::None);
 tap(364,279);tap(364,279);sent("printdirect 10.2.3.4");
 m.tick(m.now+60000);assert(!m.asleep&&m.page==PRINTER&&field.page==Field::Printer);
 assert(field.printerMode==Field::ViaCable&&!strcmp(printer.address,"10.2.3.4")&&msg.empty());
 tap(30,25);sent("close");assert(field.page==Field::Off&&field.printerMode==Field::Setup);
 tap(30,25);assert(field.printerMode==Field::Choose&&!*printer.address&&msg.empty());
 tap(30,25);sent("discover 0");
 tap(29,24);sent("close");assert(m.page==UTILITIES);
 tap(417,200);assert(m.page==ATTENDANCE&&msg.empty()&&!*printer.address&&!field.tcpPort);
 tap(371,92);enter("10.0.0.42");tap(85,285);sent("clockin 10.0.0.42 0");
 publish("clockin");assert(pollNow());tap(370,280);sent("clockin 10.0.0.42 0");
 tap(75,280);sent("close");tap(117,163);assert(field.portEdit);
 enter("65536");assert(printer.warning&&!field.tcpPort&&msg.empty());
 enter("65535");assert(field.tcpPort==65535&&!field.portEdit&&msg.empty());
 tap(385,277);assert(printer.edit==CameraForm::Confirm&&msg.empty());tap(390,287);
 sent("clockdirect 10.0.0.42 65535");tap(29,24);sent("close");
 tap(260,171);enter("");assert(!field.tcpPort&&msg.empty());
 tap(29,24);assert(m.page==UTILITIES&&!*printer.address);
 tap(80,279);assert(m.page==MENU);
}
static void testReports(){
 tap(78,215);assert(m.page==PC);sent("pc 0",true);
 publish("pc");assert(pollNow());assert(!field.poll(PC,field.last+60000)&&!field.failed);
 tap(415,290);sent("pc 1",true);publish("pc","ok",1);assert(pollNow());
 tap(239,285);sent("pc 1",true);
 tap(400,28);assert(m.page==IMPORT);sent("pc-close",true);
 tap(27,28);assert(m.page==PC);sent("pc 0",true);
 tap(28,27);sent("pc-close",true);assert(m.page==MENU);
}
static void testCamera(){
 int before=count;
 tap(381,90);assert(m.page==CAMERA&&field.camera.brand==-1&&count==before);
 auto&f=field.camera;
 for(int b=0;b<3;b++){
  tap(b==1?350:94,b==2?221:120);
  sent(b==0?"brand 0":b==1?"brand 1":"brand 2");publish("camera","ok",b);assert(pollNow());
  assert(f.brand==b&&!strcmp(f.address,b==0?"192.168.1.64":b==1?"192.168.1.108":"192.168.0.90"));
  assert(!*f.user&&!*f.password&&f.validIP(f.address)&&!f.validIP("999.2.2.3")&&!f.validIP("0.1.1.1"));
  tap(320,77);assert(f.edit==CameraForm::Address);
  tap(410,24);tap(400,199);assert(f.warning);
  for(char c:std::string("192.0.2.4")){
   auto k=ipKey(c=='.'?9:c=='0'?10:c-'1');tap(k.x+15,k.y+15);
  }
  tap(410,145);assert(!strcmp(f.address,"192.0.2.4")&&f.edit==CameraForm::None);
  tap(320,138);key(0);key(32);assert(!strcmp(f.user,"q"));
  tap(320,191);assert(f.edit==CameraForm::Password&&!f.shift&&!*f.draft);
  key(20);assert(f.shift&&!*f.draft);
  key(0);assert(!f.shift&&strlen(f.draft)==1&&f.draft[0]=='Q');
  key(32);
  printf("camera case %d elapsed=%llu saved=%d draft_empty=%d ipc=%s\n",b,
     (unsigned long long)(fieldTime()-field.launched),!strcmp(f.password,"Q"),
     !*f.draft,msg.empty()?"none":msg=="ping"?"ping":"other");
  fflush(stdout);
  assert(!strcmp(f.password,"Q"));assert(!*f.draft);assert(msg.empty());
  testFieldClock=field.launched+439;
  pollNow();assert(msg.empty());
  ++testFieldClock;pollNow();sent("ping");
  ++testFieldClock;pollNow();assert(msg.empty());
  assert(!strcmp(f.password,"Q")&&!*f.draft);
  if(b==1){
   tap(353,286);assert(f.edit==CameraForm::Confirm&&!field.watch&&msg.empty());
   tap(80,280);assert(f.edit==CameraForm::None&&msg.empty());
   tap(349,284);tap(360,284);sent("direct 1 192.0.2.4\nq\nQ");
  }else{
   tap(104,286);sent(b==0?"viewbrand 0 192.0.2.4\nq\nQ":"viewbrand 2 192.0.2.4\nq\nQ");
  }
  assert(field.watch&&!*f.password&&!*f.draft);
  publish("camera","live",b);assert(pollNow()&&!field.frameReady);
  replace(field.picFile,images,sizeof field.image);
  field.check=0;assert(pollNow()&&field.frameReady);
  tap(130,164);assert(f.enlarged);tap(180,100);assert(!f.enlarged);
  tap(390,280);assert(!field.frameReady&&!field.watch&&!field.image[211]);sent(b==0?"brand 0":b==1?"brand 1":"brand 2");
  tap(35,21);assert(f.brand==-1&&!*f.user);sent("close");
 }
 tap(350,232);sent("camera 0");publish("camera");assert(pollNow());
 tap(180,281);sent("view 0");assert(field.watch&&!field.frameReady);
 m.sleepChoice=0;m.tick(m.now+30000);
 assert(!m.asleep&&m.page==CAMERA&&field.watch&&f.brand==3&&msg.empty());
 tap(24,24);sent("camera 0");assert(!field.watch&&f.brand==3);
 strcpy(f.password,"temp");tap(24,24);sent("close");
 assert(field.page==Field::Off&&!*f.password&&f.brand==-1);
 tap(24,24);assert(m.page==MENU);
}
static void testGallery(){
 tap(404,200);sent("photo 0",true);assert(m.page==PHOTO);
 field.check=0;assert(!field.poll(PHOTO,field.last+5100)&&!field.failed);
 publish("photo","warn",0,"Hình ảnh\n\n\n\nChưa có ảnh\n0\n");
 assert(pollNow()&&galleryCards()&&!galleryReady());
 tap(238,145);sent("photo-close",true);assert(nature::view==1);
 tap(45,27);sent("photo 0",true);assert(galleryCards());
 publish("photo","error",0,"Hình ảnh\n\n\n\nTệp đã đổi hoặc không ghi được\n0\n");
 assert(pollNow()&&galleryCards());
 tap(331,286);sent("wall-reset",true);
 publish("photo","warn",0,"Hình ảnh\n\n\n\nĐã khôi phục hình nền\n0\n");
 assert(pollNow()&&galleryCards());
 tap(114,286);sent("photo 0",true);
 publish("photo","error");assert(pollNow()&&galleryNext()&&!galleryReady());
 tap(410,284);sent("photo 1",true);
 replace(field.imageFile,images,sizeof field.album);
 publish("photo","ok",1);assert(pollNow()&&galleryReady()&&!galleryNext());
 tap(89,128);assert(field.largePhoto&&!memcmp(pixels,images,sizeof pixels));
 tap(195,90);assert(!field.largePhoto);
 tap(230,280);sent("wall 1",true);
 replace(field.imageFile,images,sizeof field.album);
 publish("photo","ok",1);assert(pollNow()&&galleryReady());
 tap(400,222);sent("wall-reset",true);
 replace(field.imageFile,images,sizeof field.album);
 publish("photo","ok",1);assert(pollNow()&&galleryReady());
 tap(74,285);sent("photo 0",true);publish("photo");assert(pollNow()&&field.failed&&!galleryReady());
 tap(405,22);sent("photo-close",true);assert(m.page==IMPORT&&!field.album[55]);
 tap(33,22);sent("photo 0",true);assert(m.page==PHOTO);
 tap(67,23);sent("photo-close",true);assert(m.page==MENU);
 wallpaper.reload();assert(!wallpaper.present&&wallpaper.get()==images);
 static Color test[W*H];test[120*W+80]=cyan;
 replace(wallpaper.file,test,sizeof test);wallpaper.reload();
 tap(440,24);assert(m.page==HOME&&wallpaper.present&&pixels[120*W+80]==cyan);
 assert(!chmod(wallpaper.file,0644));wallpaper.reload();assert(!wallpaper.present);
}
int main(){
 field.live=true;field.stateFile="state";field.picFile="frame";field.reportFile="pc";
 field.photoFile="photo";field.imageFile="image";top.file="top";wallpaper.file="wall";
 testConnections();testReports();testCamera();testGallery();
 puts("PASS camera Shift, commit, erased draft and heartbeat at 439/440/441 ms");
 illustrationOnly=true;int last=count;m.set(LAN);m.set(PC);m.set(HOME);assert(last==count);
 illustrationOnly=false;entry.diagnostic=true;m.set(LAN);m.set(PC);m.set(HOME);assert(last==count);
 puts("PASS mock T6, F6, stale data, field navigation, LAN, Wi-Fi, printer selection, attendance ping and optional TCP, private IPv4 and explicit direct-cable, camera input and frame cleanup, PC reports, gallery and wallpaper, awake during work, offline isolation.");
}
