#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST) || !defined(PI3_AI_TEST)
#error "Offline test only"
#endif
#ifdef NDEBUG
#undef NDEBUG
#endif
#define main pi_main
#include "../main.cpp"
#undef main
#include <cassert>
#include <climits>
#include <initializer_list>

bool catchField(bool,const char*){assert(false);return false;}
namespace {
// Only discovery is substituted. The real nonblocking reader, report parser,
// gesture arbitration, hit tests, AI overlay and simulated LCD all run here.
struct Fixture {
 static DIR*directory(){return opendir("input");}
 static int acquire(int,const char*name){
  int k=mouse::number(name);
  assert(k==0||k==1||k==2);
  if(k==0)return -1;
  int pair[2];assert(pipe2(pair,O_CLOEXEC|O_NONBLOCK)==0);
  assert(writer[k]==-1);writer[k]=pair[1];return pair[0];
 }
 static int writer[3];
};
int Fixture::writer[3]={-1,-1,-1};
mouse::Pointer<Fixture> ptr;
Touch finger;
int source=1;
void add(int id){
 char path[30];snprintf(path,sizeof path,"input/event%d",id);
 int f=open(path,O_WRONLY|O_CREAT|O_EXCL,0600);assert(f>=0);close(f);
}
void removeDevice(int id){
 char path[30];snprintf(path,sizeof path,"input/event%d",id);
 assert(unlink(path)==0);assert(close(Fixture::writer[id])==0);Fixture::writer[id]=-1;
}
void event(int type,int code,int value){
 mouse::Event e{};e.type=type;e.code=code;e.value=value;
 assert(write(Fixture::writer[source],&e,sizeof e)==ssize_t(sizeof e));
}
void syncReport(){event(EV_SYN,SYN_REPORT,0);}
void moveTo(int x,int y){
 event(EV_REL,REL_X,x-ptr.x);event(EV_REL,REL_Y,y-ptr.y);syncReport();
}
void button(int value){event(EV_KEY,BTN_LEFT,value);syncReport();}
bool step(int s=0,int x=0,int y=0,int dt=10){
 m.tick(m.now+dt);
 return ptr.update(finger,s,x,y);
}
void click(int x,int y){moveTo(x,y);button(1);button(0);assert(step());}
void release(){for(int n=0;n<4;n++)step();}
void frame(){
 finger.preparePress();render();press::paint();assist::draw();ptr.draw();
 hw_show(pixels);assert(!hw_fault());
}
void checkCaps(){
 assert(!mouse::Evdev::directory());
 assert(mouse::number("event0")==0&&mouse::number("event193")==193);
 for(auto*s:{"","event","mice","mouse0","event-1","event1a","event00/1","event88888888"})
  assert(mouse::number(s)<0);
 mouse::Caps c;
 c.keys[KEY_A/8]|=1u<<(KEY_A%8);assert(!c.pointer());
 c.rel[0]|=1u<<REL_X;c.keys[BTN_LEFT/8]|=1u<<(BTN_LEFT%8);assert(!c.pointer());
 c.rel[0]|=1u<<REL_Y;assert(c.pointer()); // composite HID
 int sets=0;
 auto check=[&sets](input_mask&mask){
  const auto*bits=reinterpret_cast<const uint8_t*>(uintptr_t(mask.codes_ptr));
  assert(mask.type==EV_REL||mask.type==EV_KEY||mask.type==EV_MSC);
  for(unsigned i=0;i<8*mask.codes_size;i++){
   bool pass=mask.type==EV_KEY?i==BTN_LEFT:mask.type==EV_REL&&(i==REL_X||i==REL_Y);
   assert(mouse::Caps::bit(bits,i)==pass);
  }
  sets|=1<<mask.type;return 0;
 };
 assert(mouse::Evdev::filter(c,check)&&sets==((1<<EV_KEY)|(1<<EV_REL)|(1<<EV_MSC)));
 auto legacy=[](input_mask&){errno=EINVAL;return -1;};
 assert(!mouse::Evdev::filter(c,legacy));
 c.keys[KEY_A/8]=0;assert(mouse::Evdev::filter(c,legacy));
 assert(!mouse::Evdev::filter(c,[](input_mask&){errno=ENODEV;return -1;}));
 c.keys[BTN_TOUCH/8]|=1u<<(BTN_TOUCH%8);
 assert(!c.pointer()&&!mouse::Evdev::filter(c,check));
 c.props=1ul<<INPUT_PROP_POINTER;bool suppressed=false;
 assert(c.pointer()&&!mouse::Evdev::filter(c,legacy));
 assert(mouse::Evdev::filter(c,[&](input_mask&mask){
  if(mask.type!=EV_ABS)return check(mask);
  const auto*p=reinterpret_cast<const uint8_t*>(uintptr_t(mask.codes_ptr));
  for(unsigned i=0;i<mask.codes_size;i++)assert(!p[i]);
  suppressed=true;return 0;
 }));
 assert(suppressed);c.props|=1ul<<INPUT_PROP_DIRECT;assert(!c.pointer());
 c.keys[BTN_TOUCH/8]=0;assert(!c.pointer());
 puts("PASS mouse EV_KEY, EV_MSC and EV_REL masks, unfiltered synchronization, composite HID and legacy fallback");
}
void cursor(){
 static Color base[W*H];m.set(MENU);
 frame();memcpy(base,pixels,sizeof pixels);
 assert(!ptr.readers.present()&&!step());
 add(1);assert(!step());assert(step(0,0,0,410));assert(ptr.readers.present());
 assert(ptr.x==240&&ptr.y==160);frame();
 assert(memcmp(base,pixels,sizeof pixels)&&hw_last_stats().bytes<3000);
 for(int y:{0,H-1})for(int x:{0,W-1}){
  event(EV_REL,REL_X,x?INT_MAX:INT_MIN);event(EV_REL,REL_Y,y?INT_MAX:INT_MIN);
  syncReport();assert(step());assert(ptr.x==x&&ptr.y==y);frame();
  int whitePixels=0,outline=0;
  for(int j=0;j<W*H;j++)if(pixels[j]!=base[j]){
   assert(abs(j%W-x)<16&&abs(j/W-y)<22);
   whitePixels+=pixels[j]==0xffff;outline+=pixels[j]==0;
  }
  assert(whitePixels>40&&outline>25);
 }
 removeDevice(1);assert(step()&&!ptr.readers.present());frame();
 assert(!memcmp(base,pixels,sizeof pixels));add(1);assert(step());m.set(HOME);
 puts("PASS mouse discovery, capability filter, idle, hotplug, 4 corners, high-contrast cursor and clean LCD removal");
}
void motion(){
 static Color background[W*H],expected[W*H];
 int saved=m.bright;release();
 char app[]="sim",dev[]="--spi-ili9488",rotate[]="--rotate",turn[]="180";
 char*args[]={app,dev,rotate,turn};
 unsigned long long largest=0;
 for(int angle:{180,0}){
  assert(hw_open(angle?4:2,args)==0);
  for(int level:{36,100}){
   m.bright=level;
   for(int i=0;i<W*H;i++)background[i]=Color(41*i+17);
   memcpy(pixels,background,sizeof pixels);ptr.draw();show();assert(!hw_fault());
   const int positions[][2]={{0,0},{1,1},{17,7},{464,298},{465,299},{479,319},
                              {479,0},{0,319},{0,318},{240,160},{241,160},{248,170}};
   for(const auto&xy:positions){
    moveTo(xy[0],xy[1]);assert(step()&&ptr.motionOnly&&ptr.moving(m.now)&&!ptr.moving(m.now+140));
    assert(ptr.fast()&&!hw_fault()&&!ptr.fast());
    auto stats=hw_last_stats();
    assert(stats.bytes&&stats.windows<=2&&stats.writes<=12&&stats.bytes<=1870);
    if(stats.bytes>largest)largest=stats.bytes;
    memcpy(expected,pixels,sizeof pixels);memcpy(pixels,background,sizeof pixels);ptr.draw();
    assert(!memcmp(expected,pixels,sizeof pixels));
    if(level<100)for(int k=0;k<W*H;k++)assert(front[k]==mix(0,pixels[k],level*256/100));
    show();assert(!hw_fault()&&!hw_last_stats().bytes);
   }
   moveTo(123,45);assert(step()&&ptr.motionOnly);hw_force_full();
   assert(ptr.fast()&&!hw_fault()&&hw_last_stats().bytes==460811);
   moveTo(115,100);assert(step()&&ptr.motionOnly);++assist::revision;
   assert(!ptr.fast());release();
  }
 }
 // Clipping followed by a reversal in one burst must not lose the reversal.
 event(EV_REL,REL_X,INT_MAX);syncReport();event(EV_REL,REL_X,-5);syncReport();
 assert(step()&&ptr.x==W-6);
 // Place a button-down exactly at the end of the first 128-event read.
 moveTo(230,284);
 for(int j=0;j<62;j++){event(EV_REL,REL_X,(j&1)?-1:1);syncReport();}
 button(1);button(0);event(EV_REL,REL_X,20);syncReport();
 assert(step()&&!ptr.motionOnly&&m.page==MENU&&ptr.x==250&&ptr.owner<0&&!finger.samples);
 assert(!step());m.set(HOME);release();
 m.bright=saved;
 printf("PASS mouse cursor windows, redraw equivalence, 180 rotation, software dimming, clipped reversals, queued edges (max %llu bytes)\n",largest);
}
void navigation(){
 event(EV_ABS,ABS_X,12);event(EV_KEY,KEY_A,1);event(EV_KEY,BTN_RIGHT,1);
 event(EV_REL,REL_WHEEL,1);syncReport();assert(!step());
 int y=ptr.y;
 event(EV_REL,REL_Y,-13);assert(!step()&&ptr.y==y);
 syncReport();assert(step()&&ptr.y==y-13);
 moveTo(230,284);button(1);assert(step()&&finger.pressed()&&ptr.owner==1);frame();
 button(2);assert(!step());release();assert(m.page==HOME&&finger.pressed());
 moveTo(60,60);assert(step()&&!finger.pressed());button(0);step();assert(m.page==HOME);
 // A second queued click cannot reach the next view.
 moveTo(230,284);button(1);button(0);
 event(EV_REL,REL_X,180);syncReport();button(1);button(0);
 assert(step()&&m.page==MENU&&!finger.samples);assert(!step());
 click(410,285);assert(m.page==UTILITIES);
 click(390,120);assert(m.page==SETTINGS);
 click(110,175);assert(m.page==DISPLAY);
 moveTo(93,121);button(1);step();assert(m.bright==10&&finger.target==BRIGHTNESS);
 moveTo(387,120);step();assert(m.bright==100);button(0);assert(step()&&!finger.samples);
 click(32,24);click(190,270);assert(m.page==AUDIO);
 moveTo(110,130);button(1);step();assert(m.volume<10);
 moveTo(399,125);step();assert(m.volume==100);button(0);step();
 bool was=m.speaker;click(130,189);assert(m.speaker!=was);
 assert(!step()&&m.speaker!=was);
 click(446,27);assert(assist::ui.phase==assist::Choices&&!assist::hand.n);
 click(330,135);assert(assist::ui.focus==1);
 moveTo(45,284);button(1);step();assert(assist::hand.n==2);frame();
 ++assist::revision;button(0);step();assert(!assist::hand.n&&assist::ui.phase==assist::Choices);
 click(45,284);assert(assist::ui.phase==assist::Off);
 click(380,26);assert(m.page==HOME);
 puts("PASS mouse fast click, debouncing, hold, drag cancellation, volume, brightness, AI overlay and header mapping");
}
void arbitration(){
 m.asleep=true;click(230,280);assert(!m.asleep&&m.page==HOME);
 m.asleep=true;moveTo(242,280);assert(step()&&!m.asleep&&m.page==HOME);
 moveTo(230,280);button(1);step();assert(finger.pressed());
 step(1,47,162);step(1,47,162);assert(ptr.owner==-1);
 button(0);release();assert(m.page==HOME);
 step(1,225,280);button(1);step(1,225,280);assert(ptr.owner==-1);
 release();assert(m.page==MENU);button(0);step();assert(m.page==MENU);
 click(440,20);assert(m.page==HOME);
 moveTo(230,280);button(1);step();assert(finger.pressed());
 m.set(MENU);button(0);step();assert(m.page==MENU&&!finger.samples&&ptr.owner==-1);
 event(EV_KEY,BTN_LEFT,1);step();m.set(HOME);syncReport();button(0);step();
 assert(m.page==HOME&&!finger.samples&&ptr.owner==-1);
 button(1);step();assert(finger.pressed());
 event(EV_SYN,SYN_DROPPED,0);event(EV_REL,REL_X,80);syncReport();
 button(0);step();assert(m.page==HOME&&!finger.samples&&ptr.x==230);
 button(1);step();button(0);removeDevice(1);
 assert(step()&&m.page==HOME&&!ptr.readers.present()&&!finger.samples);
 add(1);add(2);assert(step()&&ptr.readers.present());
 button(0);step();assert(m.page==HOME);
 button(1);step();source=2;moveTo(10,10);button(1);button(0);step();
 assert(ptr.x==230&&ptr.owner==1);
 removeDevice(1);step();assert(ptr.owner==-1&&m.page==HOME&&ptr.readers.present());
 click(240,285);assert(m.page==MENU);removeDevice(2);assert(step()&&!ptr.readers.present());
 step(1,440,27);step(1,440,27);release();assert(m.page==HOME);
 puts("PASS mouse wake-only, finger priority, stale page, SYN_DROPPED, unplug with queued release, multiple devices and reconnect");
}
}
int main(){
 checkCaps();assert(mkdir("input",0700)==0);add(0);
 assert(!symlink("event0","input/mouse0"));
 illustrationOnly=true;m.set(HOME);release();
 char app[]="sim",dev[]="--spi-ili9488";char*args[]={app,dev};
 assert(hw_open(2,args)==0);cursor();motion();navigation();arbitration();hw_close();
}
