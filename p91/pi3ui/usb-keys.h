#pragma once
#include "mouse-evdev.h"
#include <sys/sysmacros.h>

// Input for the foreground TFT only. No synthetic events, LED writes, TTY
// settings, shell, logging, clipboard or independent credential store.
namespace usbkeys {
enum Target { Off, Nav, Ssid, WifiPass, CamIP, CamUser, CamPass, PrintIP, Port, Rename, Console, App, Pocket };
inline bool editing(Target t){
 if(t==Console||t==App)return !apps::busy&&apps::ui.input>=0&&!apps::publish&&!apps::confirm;
 return t>=Ssid&&t<=Rename;
}
inline Target target(){
 if(illustrationOnly||entry.diagnostic||assist::ui.phase!=assist::Off)return Off;
 switch(m.page){
  case BOOT:case TRIAL:case AIMENU:return Off;
  case TERMINAL:return Console;
  case CALENDAR:case CALC:return Pocket;
  case SHARE:return apps::confirm||apps::publish?Off:App;
  case KEYPAD:return entry.naming?Ssid:WifiPass;
  case FILES:return fm.view==fm.RENAME?Rename:Nav;
  case CAMERA:
   if(!field.watch&&!device::mismatch&&device::pending.index<0&&
      field.camera.brand>=0&&field.camera.brand<3){
    if(field.camera.edit==CameraForm::Address)return CamIP;
    if(field.camera.edit==CameraForm::User)return CamUser;
    if(field.camera.edit==CameraForm::Password)return CamPass;
   }
   break;
  case PRINTER:case ATTENDANCE:
   if(field.printInput.edit==CameraForm::Address){
    if(!field.portEdit)return PrintIP;
    if(m.page==ATTENDANCE)return Port;
   }
   break;
  default:break;
 }
 return Nav;
}
inline char ascii(unsigned k,bool shift,bool caps){
 char c=0;
 if(k>=KEY_Q&&k<=KEY_P)c="qwertyuiop"[k-KEY_Q];
 if(k>=KEY_A&&k<=KEY_L)c="asdfghjkl"[k-KEY_A];
 if(k>=KEY_Z&&k<=KEY_M)c="zxcvbnm"[k-KEY_Z];
 if(c)return shift!=caps?char(c-'a'+'A'):c;
 if(k>=KEY_1&&k<=KEY_EQUAL)return (shift?"!@#$%^&*()_+":"1234567890-=")[k-KEY_1];
 if(k>=KEY_SEMICOLON&&k<=KEY_GRAVE)return (shift?":\"~":";'\x60")[k-KEY_SEMICOLON];
 if(k>=KEY_COMMA&&k<=KEY_SLASH)return (shift?"<>?":",./")[k-KEY_COMMA];
 // Number pad always enters digits, independent of the console's Num Lock.
 if(k>=KEY_KP7&&k<=KEY_KPDOT)return "789-456+1230."[k-KEY_KP7];
 switch(k){
  case KEY_LEFTBRACE:return shift?'{':'[';
  case KEY_RIGHTBRACE:return shift?'}':']';
  case KEY_BACKSLASH:return shift?'|':'\\';
  case KEY_SPACE:return ' ';
  case KEY_KPASTERISK:return '*';
  case KEY_KPEQUAL:return '=';
  case KEY_KPSLASH:return '/';
  case KEY_KPCOMMA:return '.';
  default:return 0;
 }
}
inline bool enter(unsigned k){return k==KEY_ENTER||k==KEY_KPENTER;}
inline bool edit(Target input,unsigned k,char c){
 bool erase=k==KEY_BACKSPACE,done=enter(k)||k==KEY_TAB;
 if(!erase&&!done&&!c)return false;
 if(input==Ssid||input==WifiPass){
  entry.revealUntil=0;
  if(done)act(KEY_LAST,0); // advance only to password or review, never join
  else if(erase)entry.erase();
  else entry.append(c);
  return true;
 }
 if(input==Rename){
  // The on-screen check mark alone may send a rename request.
  if(done)return false;
  if(erase){fm.renameKey(28);return true;}
  size_t n=strlen(fm.stem);
  if(strchr("/\\:",c))fm.warn="Ký tự không hợp lệ";
  else if(n+strlen(fm.ending)>=sizeof fm.stem-1)fm.warn="Tên quá dài";
  else {fm.stem[n]=c;fm.stem[n+1]=0;fm.warn=nullptr;}
  return true;
 }
 bool printer=input==PrintIP||input==Port;
 auto&f=printer?field.printInput:field.camera;
 if(done){
  // Same local IPv4/port validation used by the on-screen Done key.
  if(printer)printerTap(400,120);else f.key(32);
 }else if(erase)f.key(28);
 else if(input==CamIP||printer){
  const char*alphabet="123456789.0";
  auto p=strchr(alphabet,c);
  if(!p||(input==Port&&c=='.'))return false;
  if(input==Port&&strlen(f.draft)>=5)f.warning="Tối đa 5 chữ số";
  else f.key(int(p-alphabet));
 }else{
  int n=int(strlen(f.draft));
  if(n>=f.limit())f.warning="Đã đủ ký tự";
  else {f.draft[n]=c;f.draft[n+1]=0;f.warning=nullptr;}
 }
 return true;
}
inline bool back(){
 switch(m.page){
  case KEYPAD:case VERIFY_WIFI:case NETLIST:case WIFI:case SAVED:case SETTINGS:
  case MENU:case UTILITIES:case EXTRAS:case SYSINFO:case AUDIO:case DISPLAY:case SPEED:
  case IMPORT:act(BACK,0);return true;
  case PHOTO:case PC:case CAMERA:case LAN:case WIFI_TEST:case PRINTER:case ATTENDANCE:
   fieldTap(30,20);return true;
  case FILES:if(fm.view==fm.WAIT)return false;fm.tap(30,20);return true;
  case USBINFO:m.set(HOME);return true;
  case CONNECT:phone::tap(30,20);return true;
  case IPSCAN:ipscan::tap(30,20);return true;
  default:return false;
 }
}

// Explicit allowlist. In particular no transfer opening, join button, action
// dialogs, system setting, file operation or AI approval can receive Enter.
struct Choices {
 struct Item {Hit h;KeyRect rect;};
 Item list[10]{};
 int size=0;
 void add(Hit h,KeyRect r){
  if(size<10&&hit(r.x+r.w/2,r.y+r.h/2)==h)list[size++]={h,r};
 }
 Choices(){
  if(m.page==HOME)add(OPEN_MENU,{145,252,190,58});
  if(m.page==MENU||m.page==UTILITIES){
   const Hit first[]={OPEN_LAN,OPEN_WIFI_TEST,OPEN_CAMERA,OPEN_PC,OPEN_FILES,OPEN_PHOTOS};
   const Hit next[]={OPEN_SYSINFO,OPEN_AUDIO,OPEN_SETTINGS,NONE,OPEN_PRINTER,OPEN_ATTENDANCE};
   for(int i=0;i<6;i++){
    Hit h=m.page==MENU?first[i]:next[i];
    if(h!=NONE)add(h,{9+157*(i%3),61+102*(i/3),148,94});
   }
  }
  if(m.page==EXTRAS){
   add(OPEN_SHARE,{10,61,166,94});add(OPEN_USB_LIST,{304,61,166,94});
   add(OPEN_CALENDAR,{10,163,166,94});add(OPEN_CALC,{304,163,166,94});
   add(OPEN_CONNECT,{184,61,112,94});
  }
  if(m.page==MENU||m.page==UTILITIES||m.page==EXTRAS){
   add(OPEN_TERMINAL,{160,264,160,50});
   add(m.page==MENU?OPEN_UTILITIES:m.page==UTILITIES?OPEN_EXTRAS:OPEN_MENU,{325,264,146,50});
   add(m.page==MENU?OPEN_EXTRAS:m.page==UTILITIES?OPEN_MENU:OPEN_UTILITIES,{9,264,146,50});
   add(OPEN_IPSCAN,{250,5,150,44});
  }
  if(m.page==SETTINGS){
   add(OPEN_WIFI,{10,64,460,75});add(OPEN_DISPLAY,{10,148,460,75});add(OPEN_AUDIO,{10,232,460,75});
  }
  if(m.page==WIFI&&!confirmNetwork){
   add(LOCAL_WIFI,{10,246,225,64});add(LOCAL_WIFI,{241,258,118,49});
  }
  if(m.page==NETLIST){
   for(int i=0;i<3;i++)add(Hit(NET_0+i),{10,64+60*i,460,55});
   add(NAME_ENTRY,{10,252,183,58});add(NET_PREV,{205,252,70,58});add(NET_NEXT,{402,252,70,58});
  }
 }
 int index(Hit h)const{for(int i=0;i<size;i++)if(list[i].h==h)return i;return -1;}
 int step(int i,unsigned k,bool reverse)const{
  if(!size)return -1;
  if(i<0)return reverse?size-1:0;
  int next=(i+(reverse?size-1:1))%size;
  if(k!=KEY_DOWN&&k!=KEY_UP)return next;
  auto r=list[i].rect;
  int best=100000;
  for(int j=0;j<size;j++){
   auto b=list[j].rect;
   int dy=(b.y+b.h/2-r.y-r.h/2)*(reverse?-1:1);
   int score=dy*4+abs(b.x+b.w/2-r.x-r.w/2);
   if(dy>0&&score<best){best=score;next=j;}
  }
  return next;
 }
};

inline unsigned modifier(unsigned k){
 switch(k){
  case KEY_LEFTSHIFT:return 1;case KEY_RIGHTSHIFT:return 2;
  case KEY_LEFTCTRL:return 4;case KEY_RIGHTCTRL:return 8;
  case KEY_LEFTALT:return 16;case KEY_RIGHTALT:return 32;
  case KEY_LEFTMETA:return 64;case KEY_RIGHTMETA:return 128;
  default:return 0;
 }
}
inline bool nav(unsigned k){
 return k==KEY_TAB||k==KEY_LEFT||k==KEY_RIGHT||k==KEY_UP||k==KEY_DOWN;
}
inline bool accept(unsigned k,bool text){
 if(modifier(k)||k==KEY_CAPSLOCK||k==KEY_ESC||nav(k)||enter(k))return true;
 return text&&(ascii(k,false,false)||k==KEY_BACKSPACE||k==KEY_DELETE||
               k==KEY_HOME||k==KEY_END||k==KEY_PAGEUP||k==KEY_PAGEDOWN);
}
struct Device{
 int id=-1,fd=-1;
 unsigned mods=0,count=0;
 bool eraseHeld=false;
 struct Edge {uint16_t code;uint8_t value;} batch[32]{};
 void clear(){clearSensitive(batch,sizeof batch);count=0;}
 // Closing the evdev file also releases its temporary EVIOCGRAB on exit,
 // unplug, touch priority, focus loss, AI overlay or a failed input read.
 void closeInput(){if(fd>=0)close(fd);clear();*this=Device{};}
};
struct LinuxKeys {
 static DIR*directory(){return mouse::Evdev::directory();}
 static bool keyboard(unsigned bus,const uint8_t*keys){
  if(bus!=BUS_USB&&bus!=BUS_BLUETOOTH)return false;
  const int required[]={KEY_A,KEY_Z,KEY_Q,KEY_1,KEY_SPACE,KEY_BACKSPACE,KEY_ENTER};
  for(int k:required)if(!mouse::Caps::bit(keys,k))return false;
  return true; // also accept keyboard + relative mouse on the same HID node
 }
 template<class Apply> static bool masks(bool text,Apply apply){
  uint8_t keys[(KEY_MAX+8)/8]{};
  for(unsigned k=0;k<=KEY_MAX;k++)if(accept(k,text))keys[k/8]|=1u<<(k%8);
  unsigned long none=0;
  input_mask masks[]={{EV_KEY,sizeof keys,uintptr_t(keys)},{EV_MSC,sizeof none,uintptr_t(&none)},
                      {EV_REL,sizeof none,uintptr_t(&none)},{EV_ABS,sizeof none,uintptr_t(&none)}};
  for(auto&mask:masks)if(apply(mask)<0)return false;
  return true;
 }
 template<class Take> static bool isolate(bool edit,const uint8_t*types,const uint8_t*keys,Take take){
  if(!edit)return true;
  // EVIOCGRAB covers the whole event node, including any mouse and touch
  // axes. A 2.4 GHz receiver with separate nodes works like two USB devices.
  // Never take a shared node away from the mouse or touchscreen.
  if(mouse::Caps::bit(types,EV_REL)||mouse::Caps::bit(types,EV_ABS))return true;
  for(int k=BTN_MOUSE;k<BTN_JOYSTICK;k++)if(mouse::Caps::bit(keys,k))return true;
  if(mouse::Caps::bit(keys,BTN_TOUCH)||mouse::Caps::bit(keys,BTN_TOOL_FINGER))return true;
  return take()==0; // reject an unavailable dedicated keyboard in the editor
 }
 static bool configure(int fd,bool text,bool edit,unsigned&mods,bool&caps){
  struct stat st{};input_id id{};
  uint8_t keys[(KEY_MAX+8)/8]{},types[(EV_MAX+8)/8]{};
  if(fstat(fd,&st)||!S_ISCHR(st.st_mode)||major(st.st_rdev)!=13||
     ioctl(fd,EVIOCGID,&id)<0||ioctl(fd,EVIOCGBIT(EV_KEY,sizeof keys),keys)<0||
     !keyboard(id.bustype,keys)||ioctl(fd,EVIOCGBIT(0,sizeof types),types)<0||
     !isolate(edit,types,keys,[fd](){return ioctl(fd,EVIOCGRAB,1);})||
     !masks(text,[fd](input_mask&m){return ioctl(fd,EVIOCSMASK,&m);}))return false;
  unsigned long leds=0;
  if(ioctl(fd,EVIOCGLED(sizeof leds),&leds)>=0)caps=bool(leds&(1ul<<LED_CAPSL));
  if(ioctl(fd,EVIOCGKEY(sizeof keys),keys)<0)return false;
  for(unsigned k=0;k<=KEY_RIGHTMETA;k++)if(modifier(k)&&mouse::Caps::bit(keys,k))mods|=modifier(k);
  clearSensitive(keys,sizeof keys);
  return true;
 }
 static int acquire(int root,const char*name,bool text,bool edit,unsigned&mods,bool&caps){
  int fd=openat(root,name,O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW|O_NOCTTY);
  if(fd>=0&&!configure(fd,text,edit,mods,caps)){close(fd);return -1;}
  return fd;
 }
};

template<class Source> struct Input {
 Device slots[4]{};
 Ms next=0,entered=0;
 View page=BOOT;
 unsigned appRevision=0;
 Target mode=Off;
 Hit focus=NONE;
 bool caps=false,initialized=false;
 Input()=default;
 Input(const Input&)=delete;
 Input&operator=(const Input&)=delete;
 ~Input(){reset();}
 bool reset(){
  bool changed=focus!=NONE;
  for(auto&d:slots)d.closeInput();
  next=0;focus=NONE;return changed;
 }
 void scan(){
  if(m.now<next||mode==Off)return;
  next=m.now+400;
  DIR*dir=Source::directory();if(!dir)return;
  for(int n=0;n<128;n++){
   dirent*e=readdir(dir);if(!e)break;
   int id=mouse::number(e->d_name);if(id<0)continue;
   Device*slot=nullptr;bool known=false;
   for(auto&d:slots){if(d.id==id)known=true;if(d.fd<0)slot=&d;}
   if(!slot)break;
   if(known)continue;
   bool led=false;unsigned mods=0;
   int fd=Source::acquire(dirfd(dir),e->d_name,mode!=Nav,editing(mode),mods,led);
   if(fd<0)continue;
   slot->id=id;slot->fd=fd;slot->mods=mods;
   if(!initialized){initialized=true;caps=led;}
  }
  closedir(dir);
 }
 bool action(Device&d,unsigned code,unsigned value){
  if(!accept(code,mode!=Nav))return false;
  if(unsigned flag=modifier(code)){
   if(!value)d.mods&=~flag;else if(value==1)d.mods|=flag;
   return false;
  }
  if(code==KEY_BACKSPACE&&value!=2)d.eraseHeld=value==1;
  // An orphaned repeat after hotplug, wake, loss or a field switch is inert.
  if(!value||(value==2&&(code!=KEY_BACKSPACE||!d.eraseHeld)))return false;
  m.touched=m.now;
  if(m.asleep){m.asleep=false;return true;}
  if(d.mods&0xf0)return false;
  bool ctrl=d.mods&12,shift=d.mods&3;
  if(ctrl&&(mode!=Console||(code!=KEY_C&&code!=KEY_U)))return false;
  if(code==KEY_CAPSLOCK){caps=!caps;return false;}
  char c=ascii(code,shift,caps);
  if(mode==Console)return terminal::key(code,c,ctrl);
  if(mode==Pocket)return pocket::key(code,c,ctrl);
  if(mode==App)return apps::key(code,c,ctrl);
  if(code==KEY_ESC)return back();
  if(mode!=Nav)return edit(mode,code,c);
  if(!nav(code)&&!enter(code))return false;
  Choices choices;
  int i=choices.index(focus);
  if(enter(code)){
   if(i<0&&m.page!=HOME)return false;
   act(i<0?OPEN_MENU:focus,0);focus=NONE;return true;
  }
  i=choices.step(i,code,code==KEY_LEFT||code==KEY_UP||(code==KEY_TAB&&shift));
  focus=i<0?NONE:choices.list[i].h;
  return i>=0;
 }
 bool current()const{return page==m.page&&entered==m.entered&&mode==target()&&appRevision==apps::version;}
 void bind(Target t){reset();page=m.page;entered=m.entered;mode=t;appRevision=apps::version;scan();}
 bool update(Touch&t,bool blocked){
  Target wanted=blocked||t.locked||t.samples||assist::hand.n?Off:target();
  if(page!=m.page||entered!=m.entered||mode!=wanted||appRevision!=apps::version){
   bool dirty=focus!=NONE;bind(wanted);return dirty;
  }
  if(mode==Off)return false;
  scan();
  bool dirty=false;
  for(auto&d:slots){
   if(d.fd<0)continue;
   pollfd p{d.fd,POLLIN,0};
   int ready=::poll(&p,1,0);
   if(!ready||(ready<0&&errno==EINTR))continue;
   mouse::Event events[64];
   ssize_t n=ready>0&&p.revents==POLLIN?read(d.fd,events,sizeof events):0;
   if(n<0&&(errno==EAGAIN||errno==EINTR))continue;
   bool lost=n<=0||size_t(n)%sizeof *events!=0;
   for(size_t i=0;!lost&&i<size_t(n)/sizeof *events;i++){
    auto&e=events[i];
    if(e.type==EV_SYN&&e.code==SYN_DROPPED)lost=true;
    if(e.type==EV_KEY&&e.value>=0&&e.value<=2&&accept(e.code,mode!=Nav)){
     if(d.count>=32){lost=true;break;}
     d.batch[d.count++]={e.code,uint8_t(e.value)};
    }
    if(e.type!=EV_SYN||e.code!=SYN_REPORT)continue;
    for(unsigned j=0;j<d.count;j++){
     bool sleeping=m.asleep;
     auto&edge=d.batch[j];
     bool changed=action(d,edge.code,edge.value);
     dirty|=changed;
     // Drop *all* stale reports (also other devices) across an input boundary.
     if(!current()||sleeping!=m.asleep||(changed&&(enter(edge.code)||edge.code==KEY_ESC))){
      clearSensitive(events,sizeof events);bind(target());return true;
     }
    }
    d.clear();
   }
   clearSensitive(events,sizeof events);
   if(lost){d.closeInput();dirty|=focus!=NONE;focus=NONE;}
  }
  return dirty;
 }
 void draw()const{
  if(focus==NONE||!current()||m.asleep)return;
  Choices options;int i=options.index(focus);if(i<0)return;
  auto r=options.list[i].rect;
  for(int j=0;j<2;j++){
   Color ink=j?white:bg;
   int x=r.x+j*2,y=r.y+j*2,w=r.w-4*j,h=r.h-4*j;
   box(x,y,w,2,ink);box(x,y+h-2,w,2,ink);box(x,y,2,h,ink);box(x+w-2,y,2,h,ink);
  }
 }
};
using Keyboard=Input<LinuxKeys>;
}
