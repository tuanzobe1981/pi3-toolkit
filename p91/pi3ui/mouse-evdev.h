#pragma once
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
// Keep the UI's own keyboard hit-test constants from touch.h.
#undef KEY_FIRST
#undef KEY_LAST
#include <poll.h>
#include <stdint.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>

namespace mouse {
// Same kernel wire layout as hw.cpp, including 32-bit ARM with 64-bit time_t.
struct Event {unsigned long sec,usec;uint16_t type,code;int32_t value;};
static_assert(sizeof(Event)==2*sizeof(long)+8,"evdev ABI");

struct Caps {
 // Linux capability bitmaps are native-word arrays, including for a
 // wireless receiver or an already connected Bluetooth HID node.
 static constexpr size_t WordBits=sizeof(unsigned long)*8;
 uint8_t rel[((REL_CNT+WordBits-1)/WordBits)*sizeof(unsigned long)]{},keys[(KEY_MAX+8)/8]{};
 unsigned long props=0;
 static bool bit(const uint8_t*set,int k){return (set[k/8]&(1u<<(k%8)))!=0;}
 bool pointer()const{
  if(props&(1ul<<INPUT_PROP_DIRECT))return false;
  return bit(rel,REL_X)&&bit(rel,REL_Y)&&bit(keys,BTN_LEFT)&&
         (!bit(keys,BTN_TOUCH)||(props&(1ul<<INPUT_PROP_POINTER)));
 }
};

struct Evdev {
 static DIR* directory(){
#if defined(PI3UI_FAKE_SPI) || defined(PI3_FIELD_TEST)
  return nullptr;
#else
  return opendir("/dev/input");
#endif
 }
 // Apply masks only to this descriptor. Leave EV_SYN untouched for both
 // SYN_REPORT and SYN_DROPPED. Suppress raw scan codes on shared HID nodes.
 template<class Set> static bool filter(const Caps&caps,Set apply){
  if(!caps.pointer())return false;
  uint8_t buttons[sizeof caps.keys]{};
  buttons[BTN_LEFT/8]=1u<<(BTN_LEFT%8);
  unsigned long axes=(1ul<<REL_X)|(1ul<<REL_Y),none=0;
  unsigned long noAbsolute[(ABS_CNT+Caps::WordBits-1)/Caps::WordBits]{};
  input_mask masks[]={{EV_KEY,sizeof buttons,uintptr_t(buttons)},
                      {EV_MSC,sizeof none,uintptr_t(&none)},
                      {EV_ABS,sizeof noAbsolute,uintptr_t(noAbsolute)},
                      {EV_REL,sizeof axes,uintptr_t(&axes)}};
  for(auto&mask:masks){
   if(mask.type==EV_ABS&&!Caps::bit(caps.keys,BTN_TOUCH))continue;
   if(apply(mask)==0)continue;
   if(errno!=EINVAL&&errno!=ENOTTY&&errno!=EOPNOTSUPP)return false;
   // Legacy kernel without per-client masks. Only use a dedicated button
   // node, never a mixed node that might also deliver keyboard events.
   if(Caps::bit(caps.keys,BTN_TOUCH))return false;
   for(int i=0;i<KEY_CNT;i++)
    if((i<BTN_MISC||i>=KEY_OK)&&Caps::bit(caps.keys,i))return false;
   return true;
  }
  return true;
 }
 static bool configure(int fd){
  struct stat st{};
  Caps caps;
  if(fstat(fd,&st)||!S_ISCHR(st.st_mode)||
     ioctl(fd,EVIOCGBIT(EV_REL,sizeof caps.rel),caps.rel)<0||
     ioctl(fd,EVIOCGBIT(EV_KEY,sizeof caps.keys),caps.keys)<0)return false;
  if(ioctl(fd,EVIOCGPROP(sizeof caps.props),&caps.props)<0)caps.props=0;
  return filter(caps,[fd](input_mask&mask){return ioctl(fd,EVIOCSMASK,&mask);});
 }
 static int acquire(int root,const char*name){
  int fd=openat(root,name,O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW|O_NOCTTY);
  if(fd>=0&&!configure(fd)){close(fd);return -1;}
  return fd;
 }
};

inline int number(const char*name){
 if(strncmp(name,"event",5)||!name[5])return -1;
 int n=0;
 for(const char*p=name+5;*p;p++){
  if(*p<'0'||*p>'9'||n>99999)return -1;
  n=n*10+(*p-'0');
 }
 return n;
}

struct Device {
 int fd=-1,id=-1,dx=0,dy=0,edges=0;
 bool down=false,dropped=false;
 void clear(){dx=dy=edges=0;}
 void detach(){if(fd>=0)close(fd);*this=Device{};}
 // Discard a whole unfinished report on sync loss. Re-arm only on a fresh
 // button-down. Never turn an orphaned release into an action.
 template<class Sink> void receive(const Event&e,Sink&sink){
  if(e.type==EV_SYN&&e.code==SYN_DROPPED){
   clear();dropped=true;down=false;sink.lost(id);return;
  }
  if(e.type==EV_SYN&&e.code==SYN_REPORT){
   if(!dropped){
    if(dx||dy)sink.move(id,dx,dy);
    for(int k=0;k<edges;k++){down=!down;sink.button(id,down);}
   }
   clear();dropped=false;return;
  }
  if(dropped)return;
  if(e.type==EV_REL){
   if(e.code==REL_X)dx=bound(dx+bound(e.value,-W,W),-W,W);
   if(e.code==REL_Y)dy=bound(dy+bound(e.value,-H,H),-H,H);
  }else if(e.type==EV_KEY&&e.code==BTN_LEFT&&(e.value==0||e.value==1)){
   if((down^(edges&1))!=e.value){
    if(edges<8)++edges;
    else {clear();dropped=true;down=false;sink.lost(id);}
   }
  }
 }
};

template<class Source=Evdev> struct Readers {
 Device slots[4]{};
 Ms next=0;
 Readers()=default;
 Readers(const Readers&)=delete;
 Readers&operator=(const Readers&)=delete;
 ~Readers(){for(auto&d:slots)d.detach();}
 bool present()const{for(auto&d:slots)if(d.fd>=0)return true;return false;}
 void scan(Ms now){
  if(now<next)return;
  next=now+400;
  DIR*dir=Source::directory();if(!dir)return;
  for(int i=0;i<128;i++){
   dirent*e=readdir(dir);if(!e)break;
   int id=number(e->d_name);if(id<0)continue;
   Device*freeSlot=nullptr;bool known=false;
   for(auto&d:slots){
    if(d.id==id)known=true;
    if(d.fd<0)freeSlot=&d;
   }
   if(!freeSlot)break;
   if(known)continue;
   int fd=Source::acquire(dirfd(dir),e->d_name);
   if(fd>=0){freeSlot->fd=fd;freeSlot->id=id;}
  }
  closedir(dir);
 }
 template<class Sink> void poll(Ms now,Sink&sink){
  scan(now);
  // Drain bursts after a slow redraw, up to 1024 events per active node.
  // Never skip synchronization or button events to reach newer motion.
  // HUP wins even when a release is queued during removal.
  for(auto&d:slots){
   if(d.fd<0)continue;
   for(int burst=0;burst<8;burst++){
    pollfd p{d.fd,POLLIN,0};
    int ready=::poll(&p,1,0);
    if(!ready||(ready<0&&errno==EINTR))break;
    if(ready>0&&p.revents==POLLIN){
     Event events[128];
     ssize_t n=read(d.fd,events,sizeof events);
     if(n<0&&(errno==EAGAIN||errno==EINTR))break;
     if(n>0&&n%sizeof(Event)==0){
      for(size_t j=0;j<size_t(n)/sizeof(Event);j++)d.receive(events[j],sink);
      if(size_t(n)<sizeof events)break;
      continue;
     }
    }
    sink.lost(d.id);d.detach();next=0;break;
   }
  }
 }
};
}
