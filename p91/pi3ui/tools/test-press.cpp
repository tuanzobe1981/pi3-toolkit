#ifdef NDEBUG
#undef NDEBUG
#endif
#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST)
#error "Only use simulated display and offline IPC"
#endif
#define main pi_main
#include "../main.cpp"
#undef main
#include <cassert>

bool catchField(bool,const char*){assert(false);return false;}
namespace {
Touch finger;
Color rest[W*H],held[W*H],menuRest[W*H];
const char*output;
void snap(const char*id){if(output)assert(ppm(output,id));}
void frame(){
 finger.preparePress();render();press::paint();
 assert(!press::selected.w&&press::px==-1&&press::py==-1);
}
void same(const Color*buffer){assert(!memcmp(buffer,pixels,sizeof pixels));}
void release(bool click){
 auto before=m.page;
 for(int i=0;i<3;i++){assert(!finger.sample(0));assert(m.page==before);}
 assert(finger.sample(0)==click);
 assert(!finger.pressed());
 frame();
 for(int i=0;i<7;i++)assert(!finger.sample(0));
 assert(!finger.pressed());
}
void hold(int x,int y,int bx,int by,int bw,int bh){
 auto page=m.page;
 frame();memcpy(rest,pixels,sizeof pixels);
 assert(!finger.sample(1,x,y)&&!finger.pressed());
 frame();same(rest);
 assert(!finger.sample(1,x,y)&&finger.pressed());
 frame();
 int changed=0;
 for(int i=0;i<W*H;i++)if(rest[i]!=pixels[i]){
  int px=i%W,py=i/W;
  assert(px>=bx&&px<bx+bw&&py>=by&&py<by+bh);
  ++changed;
 }
 assert(changed>bw*bh/2);
 memcpy(held,pixels,sizeof pixels);
 // Holding and redrawing must not shift the icon farther with each refresh.
 for(int n=0;n<26;n++){
  assert(!finger.sample(1,x+n%2,y+n%2));
  assert(m.page==page&&finger.pressed());
  if(!(n%5)){frame();same(held);}
 }
}
void cancel(int x,int y){
 auto v=m.page;
 assert(!finger.sample(1,x,y)&&!finger.pressed());
 frame();same(rest);release(false);same(rest);assert(m.page==v);
}
void backButton(View expected){
 hold(53,23,10,5,109,44);
 release(true);assert(m.page==expected);
}
void noAction(int x,int y){
 frame();memcpy(rest,pixels,sizeof pixels);
 auto page=m.page;
 for(int i=0;i<5;i++)assert(!finger.sample(1,x,y));
 assert(!finger.pressed());frame();same(rest);
 release(false);same(rest);assert(m.page==page);
}
void homeTimeouts(){
 // Exercise every page, including both menus, all 13 apps and local Wi-Fi forms.
 m=Model{};m.sleepChoice=0;
 for(unsigned i=0;i<sizeof ids/sizeof *ids;i++){
  View page=View(i);
  if(page==HOME)continue;
  m.set(page);
  if(page==TRIAL){speed.choose(10);assert(speed.begin(m.now));}
  m.tick(m.now+30000);
  assert(!m.asleep&&m.page==(page==TRIAL?SPEED:page));
  m.tick(m.now+60000);
  View expected=inLocal(page)?WIFI:page==TRIAL?SPEED:page;
  assert(m.page==expected&&!m.asleep);
  m.tick(m.now+3600000);
  assert(m.page==expected&&!m.asleep);
 }
 speed=Mode{};
 plug::begin(plug::Route::Usb,m.now);
 m.tick(m.now+60000);assert(!m.asleep&&m.page==HOME&&workingScan);
 assert(plug::finishScan(m.now,false,inventory::Record{}));
 assert(!workingScan&&m.touched==m.now);
 m.tick(m.now+29999);assert(!m.asleep);
 m.tick(m.now+1);assert(m.asleep);
 plug::note=plug::Idle;m=Model{};
 const Ms durations[]={30000,60000,120000,300000,0};
 for(int i=0;i<5;++i){
  m.set(MENU);m.sleepChoice=i;m.tick(m.now+3600000);assert(!m.asleep);
  m.set(HOME);assert(m.touched==m.now);
  if(!durations[i]){
   m.tick(m.now+86400000);assert(!m.asleep);
   continue;
  }
  m.tick(m.now+durations[i]-1);assert(!m.asleep);
  Touch touch;
  for(int j=0;j<4;j++)touch.sample(0);
  for(int j=0;j<2;j++)touch.sample(1,25,150);
  for(int j=0;j<4;j++)touch.sample(0);
  assert(m.page==HOME&&m.touched==m.now);
  m.tick(m.now+durations[i]-1);assert(!m.asleep);
  m.tick(m.now+1);assert(m.asleep);
  assert(!touch.sample(1,230,280)&&touch.sample(1,230,280));
  assert(!m.asleep&&m.page==HOME&&m.touched==m.now);
 }
 puts("PASS home-only sleep, 13 apps, menus, all subpages, Wi-Fi inactivity exit, touch reset, 30/60/120/300 seconds and always on");
}
}
int main(int argc,char**argv){
 assert(argc<=2);output=argc==2?argv[1]:nullptr;
 illustrationOnly=true;homeTimeouts();m=Model{};m.set(HOME);
 release(false);frame();
 // Sleep consumes a complete first touch even when held over the launcher.
 m.asleep=true;
 assert(!finger.sample(1,230,280)&&!finger.pressed());
 assert(finger.sample(1,230,280)&&!m.asleep);
 for(int i=0;i<7;i++)assert(!finger.sample(1,230,280)&&!finger.pressed());
 release(false);assert(m.page==HOME);
 hold(230,280,145,256,190,52);release(true);assert(m.page==MENU);
 snap("menu");memcpy(menuRest,pixels,sizeof pixels);
 noAction(157,289);
 hold(390,210,323,163,148,94);snap("menu-pressed");cancel(236,200);same(menuRest);
 hold(325,26,250,5,150,44);snap("ip-pressed");
 release(true);assert(m.page==IPSCAN);backButton(MENU);same(menuRest);
 // Both page buttons have the same logical action. Sliding between them cancels it.
 hold(394,285,325,264,146,50);cancel(49,287);
 hold(394,285,325,264,146,50);release(true);assert(m.page==UTILITIES);
 hold(235,206,166,163,148,94);cancel(91,207);
 hold(60,287,9,264,146,50);cancel(395,289);
 backButton(MENU);same(menuRest);
 // Same-page navigation reveals double invocation without relying on frame timing.
 hold(390,210,323,163,148,94);release(true);assert(m.page==PHOTO);
 hold(240,154,166,88,148,136);cancel(80,158);assert(galleryCards());
 hold(240,154,166,88,148,136);release(true);assert(nature::view==1);
 backButton(PHOTO);assert(galleryCards());
 hold(206,21,130,5,213,44);release(true);assert(nature::view==0);
 hold(411,281,349,255,121,56);release(true);assert(nature::view==1);
 hold(57,286,10,255,121,56);cancel(403,270);assert(nature::view==1);
 backButton(MENU);same(menuRest);
 hold(88,102,9,61,148,94);
 assert(!finger.sample(-1));release(false);same(menuRest);assert(m.page==MENU);
 hold(444,28,414,5,56,44);release(true);assert(m.page==HOME);
 m.set(AUDIO);m.speaker=false;noAction(226,286);assert(!m.speaker);
 puts("PASS native press feedback, debouncing, 2 menus, home, gallery, IP, back, disabled audio, drag cancellation, wake, single activation and exact pixel recovery");
}
