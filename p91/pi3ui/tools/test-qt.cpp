// End-to-end UI with the actual LCD encoder and simulated panel memory.
#ifndef PI3UI_FAKE_SPI
#error "This test must never drive a physical panel"
#endif
#define main pi_main
#include "../main.cpp"
#undef main
#include <cassert>
#include <initializer_list>
static Color base[W*H],savedMenu[W*H];
static Touch touch;
static void up(){for(int j=0;j<4;j++)touch.sample(0);}
static void tap(int x,int y){
 for(int j=0;j<3;j++)touch.sample(1,x,y);
 up();render();
}
static void routes(){
 illustrationOnly=true;
 m=Model{};m.set(HOME);up();
 for(int j=0;j<120;j++){
  int k=j%12;
  assert(m.page==HOME);
  tap(239,190);assert(m.page==HOME);
  tap(238,285);assert(m.page==MENU);
  if(j==0)memcpy(savedMenu,pixels,sizeof pixels);
  assert(!memcmp(pixels,savedMenu,sizeof pixels));
  if(k>=6){tap(410,289);assert(m.page==UTILITIES);}
  const View dest[]={LAN,WIFI_TEST,CAMERA,PC,FILES,PHOTO,SYSINFO,AUDIO,SETTINGS,IMPORT,PRINTER,ATTENDANCE};
  int x=83+157*(k%3),y=108+102*((k%6)/3);
  tap(x,y);assert(m.page==dest[k]);
  m.tick(m.now+155);assert(qt_glow::step()==-1);
  render();tap(37,24);assert(m.page==(k>=6?UTILITIES:MENU));
  tap(440,22);assert(m.page==HOME);
 }
 puts("PASS 12 apps x 10 touch round trips, home, menu, page 2, back, status, no logo outside home");
}
static void sequence(int mhz,bool rotate,int brightness,const char* output){
 char testname[]="qt",spi[]="--spi-ili9488",hz[]="--spi-hz",rate[20],rot[]="--rotate",deg[]="180";
 snprintf(rate,sizeof rate,"%d",mhz*1000000);
 char* argv[]={testname,spi,hz,rate,rot,deg};
 assert(hw_open(rotate?6:4,argv)==0);
 m=Model{};speed=Mode{};speed.current=mhz;m.bright=brightness;
 m.set(HOME);m.sleepChoice=4;illustrationOnly=true;
 top.bars=3;top.lan=true;strcpy(top.ssid,"Mạng minh họa");updateClock(1797038802);
 using namespace qt_layout;
 render();memcpy(base,pixels,sizeof pixels);
 show();assert(!hw_fault()&&hw_last_stats().bytes==460812);
 unsigned changes=0,symbolChanges=0,textChanges=0;
 unsigned long long bytes=0,peak=0;
 for(int n=0;n<=cycleFrames;n++){
  m.tick(n*frameMs);
  render();show();assert(!hw_fault());
  auto stats=hw_last_stats();
  bytes+=stats.bytes;if(stats.bytes>peak)peak=stats.bytes;
  changes+=stats.bytes>0;
  assert(stats.windows<=56 && stats.bytes<80000);
  if(n==0||n==cycleFrames)assert(!memcmp(pixels,base,sizeof pixels));
  if(output&&n<cycleFrames){
   char nm[32];snprintf(nm,sizeof nm,"qt-%03d",n);
   assert(ppm(output,nm));
  }
  for(int i=0;i<W*H;i++)if(pixels[i]!=base[i]){
   int x=i%W,y=i/W;
   bool sym=y<name.y;
   auto band=sym?symbol:name;
   assert(x>=band.x&&x<band.x+band.w&&y>=band.y&&y<band.y+band.h);
   if(sym)symbolChanges++;else textChanges++;
  }
 }
 assert(symbolChanges&&textChanges&&changes>=20&&changes<cycleFrames);
 assert(bytes<4000000);
 if(mhz==20&&brightness==85&&!rotate){
  auto deadline=(Ms(1)<<35);
  m.tick(deadline);assert(!m.asleep&&qt_glow::step()>=-1);
  assert(qt_glow::step()==int((deadline/50)%120));
 }
 printf("PASS QT %2d MHz, rotation %3d, brightness %3d, changed frames %u, bytes/6s %llu, peak %llu\n",mhz,rotate?180:0,brightness,changes,bytes,peak);
 memcpy(wallpaper.data,lakeExample,sizeof wallpaper.data);wallpaper.present=true;
 render();show();assert(qt_glow::step()==-1);
 if(output)assert(ppm(output,"home-custom"));
 for(int n=0;n<120;n++){
  m.tick(m.now+50);render();show();assert(!hw_fault()&&!hw_last_stats().bytes);
  assert(!memcmp(pixels+31*W,wallpaper.data+31*W,218*W*sizeof(Color)));
 }
 wallpaper.present=false;m.set(MENU);m.set(HOME);
 render();assert(!memcmp(pixels,base,sizeof pixels));
 m.sleepChoice=1;m.tick(m.now+59999);assert(!m.asleep);
 m.tick(m.now+1);assert(m.asleep&&qt_glow::step()==-1);
 tap(238,282);assert(!m.asleep&&m.page==HOME);tap(238,282);assert(m.page==MENU);
 hw_close();
}
int main(int argc,char**argv){
 assert(argc<=2);
 routes();
 for(int hz:{20,18,16,14,12,10,4})for(bool rotate:{false,true})
  sequence(hz,rotate,rotate?100:85,(argc==2&&hz==20&&!rotate)?argv[1]:nullptr);
 sequence(20,false,10,nullptr);
 puts("PASS complete 6s loop, unchanged header + button, clock wrap, custom wallpaper, reset, sleep and wake.");
}
