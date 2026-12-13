#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST) || !defined(PI3_AI_TEST)
#error "Offline test only"
#endif
#ifdef NDEBUG
#undef NDEBUG
#endif
#define main pi_main
#include "../main.cpp"
#undef main
#include "../usb-keys.h"
#include <cassert>
#include <initializer_list>
bool catchField(bool,const char*){assert(false);return false;}
namespace {
struct Fixture {
 static int out;
 static bool editing;
 static DIR*directory(){return opendir("input");}
 static int acquire(int,const char*name,bool,bool active,unsigned&,bool&){
  if(mouse::number(name)!=1)return -1;
  editing=active;
  if(out>=0)close(out);
  int f[2];assert(!pipe2(f,O_NONBLOCK|O_CLOEXEC));out=f[1];return f[0];
 }
};
int Fixture::out=-1;
bool Fixture::editing=false;
usbkeys::Input<Fixture> reader;
Touch touch;
bool step(bool blocked=false,Ms dt=12){m.now+=dt;return reader.update(touch,blocked);}
void event(unsigned type,unsigned k,int value){
 mouse::Event e{};e.type=type;e.code=k;e.value=value;
 assert(write(Fixture::out,&e,sizeof e)==sizeof e);
}
void report(){event(EV_SYN,SYN_REPORT,0);}
void edge(unsigned code,int value=1){event(EV_KEY,code,value);report();}
void sequence(std::initializer_list<unsigned> keys){
 for(unsigned k:keys){edge(k);edge(k,0);}
 step();
}
void capabilities(){
 using namespace usbkeys;
 assert(!LinuxKeys::directory());
 mouse::Caps c;auto set=[](uint8_t*bits,int b){bits[b/8]|=1u<<(b%8);};
 set(c.rel,REL_X);set(c.rel,REL_Y);set(c.keys,BTN_LEFT);
 assert(c.pointer()&&!LinuxKeys::keyboard(BUS_USB,c.keys));
 for(int i:{KEY_A,KEY_Z,KEY_Q,KEY_1,KEY_SPACE,KEY_BACKSPACE,KEY_ENTER})set(c.keys,i);
 assert(c.pointer()&&LinuxKeys::keyboard(BUS_USB,c.keys));
 assert(LinuxKeys::keyboard(BUS_BLUETOOTH,c.keys)&&!LinuxKeys::keyboard(BUS_HOST,c.keys));
 uint8_t types[(EV_MAX+8)/8]{};
 auto forbidden=[](){assert(false);return 0;};
 // Even a shared node advertising buttons without axes stays ungrabbed.
 assert(LinuxKeys::isolate(true,types,c.keys,forbidden));
 c.keys[BTN_LEFT/8]=0;
 for(int axis:{EV_REL,EV_ABS}){
  set(types,axis);assert(LinuxKeys::isolate(true,types,c.keys,forbidden));
  types[axis/8]=0;
 }
 assert(LinuxKeys::isolate(false,types,c.keys,forbidden));
 assert(LinuxKeys::isolate(true,types,c.keys,[](){return 0;}));
 assert(!LinuxKeys::isolate(true,types,c.keys,[](){return -1;}));
 assert(!editing(Off)&&!editing(Nav)&&!editing(Pocket)&&editing(WifiPass)&&editing(CamPass));
 assert(ascii(KEY_Z,true,true)=='z'&&ascii(KEY_Q,false,true)=='Q');
 assert(ascii(KEY_1,true,true)=='!'&&ascii(KEY_LEFTBRACE,true,false)=='{');
 for(int i=KEY_KP7;i<=KEY_KPDOT;i++)
  assert(ascii(i,true,true)=="789-456+1230."[i-KEY_KP7]);
 for(bool edit:{false,true}){
  int cnt=0;
  assert(LinuxKeys::masks(edit,[&](input_mask&mask){
   cnt++;auto*bits=(uint8_t*)uintptr_t(mask.codes_ptr);
   if(mask.type==EV_KEY){
    assert(!mouse::Caps::bit(bits,BTN_LEFT)&&!mouse::Caps::bit(bits,KEY_POWER));
    assert(mouse::Caps::bit(bits,KEY_TAB)&&mouse::Caps::bit(bits,KEY_A)==edit);
   }else for(unsigned i=0;i<mask.codes_size;i++)assert(!bits[i]);
   return 0;
  })&&cnt==4);
 }
 assert(!LinuxKeys::masks(true,[](input_mask&){return -1;}));
 bool seen[128]{};
 for(unsigned k=0;k<=KEY_MAX;k++)for(bool shift:{false,true}){
  unsigned ch=unsigned(ascii(k,shift,false));assert(ch<=126);seen[ch]=true;
 }
 for(int i=32;i<=126;i++)assert(seen[i]);
 puts("PASS USB/BT, shared pointer exclusion, editor-only grab policy, US ASCII, Shift+Caps and number pad");
}
void navigation(){
 touch.locked=false;m.set(HOME);step();
 m.asleep=true;sequence({KEY_ENTER,KEY_ENTER});assert(m.page==HOME&&!m.asleep);
 edge(KEY_ENTER,2);step();assert(m.page==HOME);
 sequence({KEY_ENTER,KEY_TAB,KEY_ENTER});assert(m.page==MENU&&reader.focus==NONE);
 sequence({KEY_TAB,KEY_DOWN});assert(reader.focus==OPEN_PC);
 reader.draw();assert(pixels[165*W+11]==white);
 sequence({KEY_RIGHT,KEY_RIGHT,KEY_TAB});assert(reader.focus==OPEN_TERMINAL);
 step(true);assert(reader.focus==NONE);step();
 edge(KEY_LEFTSHIFT);sequence({KEY_TAB});edge(KEY_LEFTSHIFT,0);step();
 assert(reader.focus==OPEN_IPSCAN);
 sequence({KEY_ESC});assert(m.page==HOME);
 m.set(UTILITIES);step();sequence({KEY_TAB,KEY_RIGHT,KEY_RIGHT,KEY_ENTER});assert(m.page==SETTINGS);
 sequence({KEY_TAB,KEY_ENTER});assert(m.page==WIFI);
 puts("PASS wake consumes first press, stale batches, focus, directions, Shift+Tab, Enter and Escape");
}
void wifiInput(){
 m.set(NETLIST);step();sequence({KEY_TAB,KEY_ENTER});assert(m.page==KEYPAD&&entry.naming);
 edge(KEY_LEFTSHIFT);sequence({KEY_A,KEY_1});edge(KEY_LEFTSHIFT,0);
 sequence({KEY_CAPSLOCK,KEY_B,KEY_CAPSLOCK,KEY_KP0,KEY_BACKSPACE});
 assert(!strcmp(entry.field,"A!B"));
 sequence({KEY_TAB,KEY_X});assert(!entry.naming&&!strcmp(entry.ssid,"A!B")&&!entry.length);
 entry.revealUntil=m.now+5000;
 assert(Fixture::editing);
 edge(KEY_LEFTCTRL);sequence({KEY_U,KEY_C});edge(KEY_LEFTCTRL,0);
 edge(KEY_LEFTALT);sequence({KEY_X});edge(KEY_LEFTALT,0);
 sequence({KEY_Z,KEY_SPACE,KEY_Z,KEY_ENTER});assert(m.page==KEYPAD&&entry.length==3&&!entry.revealUntil);
 sequence({KEY_1,KEY_2,KEY_3,KEY_4,KEY_5,KEY_ENTER});assert(m.page==VERIFY_WIFI);
 sequence({KEY_ENTER,KEY_KPENTER});assert(!entry.submitted&&m.page==VERIFY_WIFI&&!Fixture::editing);
 sequence({KEY_ESC});sequence({KEY_ESC});assert(m.page==NETLIST&&!entry.length);
 puts("PASS SSID, hidden password, Shift/Caps, numpad, Ctrl/Alt filtering, validation, no auto-join");
}
void forms(){
 m.set(ATTENDANCE);auto&f=field.printInput;f.begin(CameraForm::Address);step();
 sequence({KEY_8,KEY_DOT,KEY_8,KEY_DOT,KEY_8,KEY_DOT,KEY_8,KEY_ENTER});assert(f.warning&&!*f.address);
 f.key(33);sequence({KEY_1,KEY_0,KEY_KPDOT,KEY_0,KEY_DOT,KEY_0,KEY_DOT,KEY_9,KEY_KPENTER});
 assert(!strcmp(f.address,"10.0.0.9")&&f.edit==CameraForm::None);
 printerTap(90,168);step();sequence({KEY_6,KEY_5,KEY_DOT,KEY_5,KEY_3,KEY_6,KEY_5,KEY_ENTER});
 assert(field.portEdit&&!field.tcpPort&&f.warning);
 sequence({KEY_BACKSPACE,KEY_5,KEY_ENTER});assert(field.tcpPort==65535&&!field.portEdit);
 f.begin(CameraForm::Confirm);step();sequence({KEY_ENTER});assert(f.edit==CameraForm::Confirm);
 m.set(CAMERA);auto&cam=field.camera;cam.choose(0);cam.begin(CameraForm::User);step();
 sequence({KEY_A,KEY_D,KEY_M,KEY_I,KEY_N,KEY_ENTER});assert(!strcmp(cam.user,"admin"));
 cam.begin(CameraForm::Password);step();sequence({KEY_1,KEY_X,KEY_ESC});assert(!*cam.password&&!*cam.draft);
 m.set(FILES);strcpy(fm.chosen.name,"Hồ.jpg");fm.renameStart();step();
 sequence({KEY_BACKSPACE,KEY_K,KEY_SLASH,KEY_ENTER});assert(!strcmp(fm.stem,"Hk")&&!strcmp(fm.ending,".jpg")&&fm.view==fm.RENAME);
 sequence({KEY_ESC});assert(fm.view==fm.ACTIONS);
 puts("PASS IPv4, port bounds, no cable confirmation, camera editor, UTF-8 backspace, no file operation");
}
void applications(){
 m.set(EXTRAS);step();sequence({KEY_TAB,KEY_DOWN,KEY_ENTER});
 assert(m.page==CALENDAR);pocket::selected={2025,12,31};sequence({KEY_RIGHT});
 assert(pocket::selected.year==2026);sequence({KEY_ESC});assert(m.page==EXTRAS);
 sequence({KEY_TAB,KEY_DOWN,KEY_RIGHT,KEY_ENTER});assert(m.page==CALC);
 sequence({KEY_KP2,KEY_KPPLUS,KEY_KP3,KEY_KPENTER});assert(pocket::calc.value()==5);
 m.set(TERMINAL);apps::ui.input=0;step();assert(Fixture::editing);
 sequence({KEY_A});assert(!strcmp(apps::ui.edit,"a"));
 edge(KEY_LEFTCTRL);sequence({KEY_U});edge(KEY_LEFTCTRL,0);step();assert(!*apps::ui.edit);
 edge(KEY_X);++apps::version;step();assert(!*apps::ui.edit);
 m.set(SHARE);apps::ui.input=0;step();sequence({KEY_Z});assert(!strcmp(apps::ui.edit,"z"));
 apps::confirm=1;edge(KEY_ENTER);step();assert(apps::confirm==1&&!apps::publish);
 apps::confirm=0;
 puts("PASS keyboard dispatch to calendar, calculator, terminal and SMB, stale reply and publication interlock");
}
void loss(){
 entry.choose(nullptr);m.set(KEYPAD);step();
 event(EV_KEY,KEY_X,1);step();assert(!entry.length);
 event(EV_SYN,SYN_DROPPED,0);report();step();step(false,401);assert(!entry.length);
 sequence({KEY_A});assert(entry.length==1);
 edge(KEY_BACKSPACE,2);step();assert(entry.length==1);
 edge(KEY_BACKSPACE);step();assert(!entry.length);
 edge(KEY_X);step(true);step();assert(!entry.length);
 int held=-1;for(auto&d:reader.slots)if(d.fd>=0)held=d.fd;
 assert(held>=0&&Fixture::editing);
 assist::ui.phase=assist::Preview;edge(KEY_ENTER);step();
 assert(fcntl(held,F_GETFD)<0&&errno==EBADF);
 assert(assist::ui.phase==assist::Preview&&reader.mode==usbkeys::Off);
 assist::ui.phase=assist::Off;step();
 edge(KEY_X);assert(!close(Fixture::out));Fixture::out=-1;step();assert(!entry.length);
 step(false,401);assert(write(Fixture::out,"x",1)==1);step();assert(!entry.length);
 step(false,401);
 for(int i=0;i<40;i++)edge(KEY_Z);
 step();assert(entry.length==32);step();assert(entry.length==32&&entry.warning);
 touch.samples=1;step();assert(reader.mode==usbkeys::Off);touch.samples=0;
 puts("PASS partial report, SYN_DROPPED, held keys, blocked input, modal, unplug, malformed read, hotplug, frame budget");
}
}
int main(){
 capabilities();assert(!mkdir("input",0700));
 int f=open("input/event1",O_CREAT|O_EXCL|O_WRONLY,0600);assert(f>=0);close(f);
 navigation();wifiInput();forms();applications();loss();if(Fixture::out>=0)close(Fixture::out);
}
