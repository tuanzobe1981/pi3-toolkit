#pragma once
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/stat.h>
#include <pwd.h>
#include <errno.h>
#include <unistd.h>

namespace phone {
// Authentication, device-specific policies and replay checks belong to the
// broker. Only a paired controller receives a shared frame or sends UI input.
static bool blank=false;
static Ms retryAt=0,nextStatus=0,lastState=0;
static char sent[176]{};
struct Frame {
 char id[65]{};
 Ms deadline=0;
 int row=0;
 bool queued=false;
 Color copy[W*H]{};
 void stop(){id[0]=0;row=0;queued=false;}
};
static Frame shot;
#include "shared-frame.h"
inline bool eq(const char*a,const char*b){return !strcmp(a,b);}
inline bool printable(const char*s){
 if(!FilePage::cleanText(s))return false;
 while(*s){
  unsigned x=rune(s);
  if((x>=0x200b&&x<=0x200f)||(x>=0x2028&&x<=0x202e)||(x>=0x2066&&x<=0x2069))return false;
 }
 return true;
}
template<size_t N>inline bool take(char(&out)[N],const char*s){
 if(!*s||strlen(s)>=N||!printable(s))return false;
 strcpy(out,s);return true;
}
inline bool id(const char*s){return *s&&strlen(s)<=64&&strspn(s,"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")==strlen(s);}
inline bool number(const char*s,int&out,int max=9999){
 if(!*s||strlen(s)>6||strspn(s,"0123456789")!=strlen(s))return false;
 int n=atoi(s);if(n>max)return false;out=n;return true;
}
inline bool masked(){
 if(m.page==KEYPAD)return !entry.naming;
 if(m.page==CAMERA)return field.camera.edit==CameraForm::Password;
 return m.page==SHARE&&apps::ui.input>=0&&eq(apps::ui.rows[apps::ui.input].type,"secret");
}
// Shared mode follows the same visible controls as the physical TFT. The
// first controller still needs local pairing. Only an existing controller
// can handle later invitations from the shared display.
inline bool locked(){
 return m.page==BOOT||entry.diagnostic||illustrationOnly||
        (assist::ui.phase!=assist::Off&&assist::ui.view!=m.page);
}
inline bool openApp(const char*name){
 if(locked()||assist::ui.phase!=assist::Off||m.page==TRIAL)return false;
 for(auto item:{HOME,MENU,UTILITIES,EXTRAS,SYSINFO,SETTINGS,DISPLAY,AUDIO,LAN,WIFI_TEST,PHOTO,
                CONNECT,IMPORT,AIMENU,TERMINAL,SHARE,WIFI,SPEED,
                PC,IPSCAN,CAMIP,CALENDAR,CALC,FILES,CAMERA,PRINTER,ATTENDANCE}){
  if(!eq(ids[item],name))continue;
  if(item==SPEED&&!speed.available)return false;
  if(m.page!=item){
   m.set(item);
   // Use predictable return pages when opening a shortcut directly.
   if(item==SHARE)apps::from=EXTRAS;
   if(item==TERMINAL)apps::from=MENU;
   if(item==WIFI)m.wifiFrom=SETTINGS;
   if(item==CAMIP&&camip::fromPage!=HOME)camip::fromPage=CAMERA;
   if(item==IPSCAN)ipscan::state.from=MENU;
  }
  m.touched=m.now;m.asleep=false;return true;
 }
 return false;
}
// Use the same press/release path as the touch panel. This keeps its
// confirmation dialogs and delays, without a second set of action rules.
inline bool tapRemote(int x,int y){
 if(locked()||m.asleep||x<0||y<0||x>=W||y>=H)return false;
 Touch t{};t.locked=false;t.up=4;
 assist::handle(t,1,x,y);assist::handle(t,1,x,y);
 bool clicked=false;for(int i=0;i<4;i++)clicked|=assist::handle(t,0,0,0);
 return clicked;
}
inline bool input(const char*s){
 if(strlen(s)>250)return false;
 for(auto p=s;*p;p++)if(*p<32||*p>126)return false;
 if(assist::ui.phase!=assist::Off||locked()||m.asleep)return false;
 if(m.page==FILES&&fm.view==fm.RENAME){
  if(!*s||strpbrk(s,"/\\:")||strlen(s)+strlen(fm.ending)>=sizeof fm.stem)return false;
  strcpy(fm.stem,s);fm.warn=nullptr;return true;
 }
 if(m.page==KEYPAD&&strlen(s)<=(entry.naming?32u:64u)){
  entry.clean();for(auto p=s;*p;++p)entry.append(*p);return true;
 }
 if((m.page==TERMINAL||m.page==SHARE)&&apps::pad&&!apps::busy&&apps::ui.input>=0){
  if(apps::confirm||apps::publish||apps::ui.input>=6)return false;
  const char*type=apps::ui.rows[apps::ui.input].type;
  if(!eq(type,"input")&&!(apps::pad&&eq(type,"secret")))return false;
  clearSensitive(apps::ui.edit,sizeof apps::ui.edit);
  strcpy(apps::ui.edit,s);
  return true;
 }
 if(m.page==CALC){
  if(!*s||strspn(s,"0123456789.+-*/=%cCxXnN,")!=strlen(s))return false;
  for(auto p=s;*p;p++)pocket::key(0,*p,false);
  return true;
 }
 if(m.page!=CAMERA&&m.page!=PRINTER&&m.page!=ATTENDANCE)return false;
 auto&form=m.page==CAMERA?field.camera:field.printInput;
 if(m.page==CAMERA&&form.edit==CameraForm::Password&&strlen(s)<sizeof form.draft){
  clearSensitive(form.draft,sizeof form.draft);strcpy(form.draft,s);form.warning=nullptr;return true;
 }
 if(m.page==CAMERA&&form.edit==CameraForm::User&&strlen(s)<=32&&!strchr(s,':')){
  strcpy(form.draft,s);form.warning=nullptr;return true;
 }
 bool port=m.page==ATTENDANCE&&field.portEdit;
 if(form.edit!=CameraForm::Address||strlen(s)>(port?5u:15u)||strspn(s,port?"0123456789":"0123456789.")!=strlen(s))return false;
 strcpy(form.draft,s);form.warning=nullptr;return true;
}
// pi3ui-backlight runs as admin. Its private endpoint is distinct from
// the root sender whose credentials and timestamp backlight.py verifies.
inline bool sendLight(const char*dir,uid_t owner,bool on){
 if(!owner||owner==uid_t(-1))return false;
 sockaddr_un a{};a.sun_family=AF_UNIX;
 int n=snprintf(a.sun_path,sizeof a.sun_path,"%s/control.sock",dir);
 if(n<=0||size_t(n)>=sizeof a.sun_path)return false;
 struct stat st{};
 if(lstat(dir,&st)||!S_ISDIR(st.st_mode)||st.st_uid!=owner||(st.st_mode&07777)!=0700)return false;
 if(lstat(a.sun_path,&st)||!S_ISSOCK(st.st_mode)||st.st_uid!=owner||(st.st_mode&07777)!=0600)return false;
 int s=socket(AF_UNIX,SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);
 if(s<0)return false;
 char value=on?'1':'0';
 bool accepted=sendto(s,&value,1,MSG_NOSIGNAL,(sockaddr*)&a,sizeof a)==1;
 close(s);
 return accepted;
}
inline bool light(bool on){
#if defined(PI3UI_FAKE_SPI)||defined(PI3_FIELD_TEST)
 (void)on;return false;
#else
 if(headless||getuid()!=0||geteuid()!=0)return false;
 auto*admin=getpwnam("admin");
 if(!admin||!sendLight("/run/pi3light",admin->pw_uid,on))return false;
 blank=!on;
 if(on){m.asleep=false;m.touched=m.now;}
 return true;
#endif
}
inline void wakeLocal(){
 if(blank){light_power(true);blank=false;}
}
inline void forget(){
 if(fd>=0)close(fd);
 fd=-1;shared.valid=false;shot.stop();count=0;lastState=nextStatus=0;sent[0]=0;
 state=State{};request=Invitation{};pairDeadline=0;approved=false;
 for(auto&r:devices)r=Device{};
 setPanel(Center);wakeLocal();
 retryAt=m.now+2500;
}
inline void link(){
#if !defined(PI3UI_FAKE_SPI)&&!defined(PI3_FIELD_TEST)
 if(fd>=0||m.now<retryAt||!field.allowed()||geteuid()!=0)return;
 retryAt=m.now+2000;
 sockaddr_un remote{};remote.sun_family=AF_UNIX;
 strcpy(remote.sun_path,"/run/pi-connect/tft.sock");
 struct stat st{};
 if(lstat(remote.sun_path,&st)||!S_ISSOCK(st.st_mode)||st.st_uid!=0||(st.st_mode&0077))return;
 int s=socket(AF_UNIX,SOCK_SEQPACKET|SOCK_NONBLOCK|SOCK_CLOEXEC,0);
 if(s<0)return;
 struct ucred who{};socklen_t size=sizeof who;
 if(connect(s,(sockaddr*)&remote,sizeof remote)||getsockopt(s,SOL_SOCKET,SO_PEERCRED,&who,&size)||
     size!=sizeof who||who.uid||who.pid<=0){close(s);return;}
 fd=s;lastState=m.now;
 if(!post("HELLO\t1"))forget();
#endif
}
inline void ack(const char*rid,const char*reply){
 char msg[109]{};snprintf(msg,sizeof msg,"ACK\t%.64s\t%s",rid,reply);post(msg);
}
inline void status(){
 if(fd<0)return;
 const char* const names[]={"none","checking","ip","video","known"};
 char ip[16]="-";
 if(camerabar::address&&camerabar::badge>=camerabar::UnknownIP)ipscan::textIP(camerabar::address,ip);
 char msg[sizeof sent]{};
 snprintf(msg,sizeof msg,"STATUS\t%s\t%d\t%d\t%s\t%s",ids[m.page],locked(),m.asleep||blank,names[camerabar::badge],ip);
 if(m.now<nextStatus&&eq(msg,sent))return;
 if(post(msg)){strcpy(sent,msg);nextStatus=m.now+2000;}
}
inline void unconfirmed(){
 setPanel(Center);
 strcpy(feedback,"Chưa xác nhận được quyền. Kiểm tra Đã ghép.");
}
inline bool announce(int n,char**a){
 if(eq(a[0],"STATE")&&n==9){
  State s{};
  if(!take(s.tag,a[1])||!usbinfo::detail::hex(s.tag,16)||!take(s.ip,a[2])||
     !number(a[3],s.linked)||!number(a[4],s.usb)||!number(a[5],s.printers)||
     !number(a[6],s.ap,1)||!number(a[7],s.seconds)||!number(a[8],s.tasks))return false;
  if(*state.tag&&!eq(state.tag,s.tag)){forget();return true;}
  lastState=m.now;
  bool icons=bool(state.linked)!=bool(s.linked)||bool(state.usb)!=bool(s.usb)||bool(state.printers)!=bool(s.printers);
  bool changed=memcmp(&state,&s,sizeof s)!=0;
  state=s;
  return (icons&&m.page==HOME)||(changed&&m.page==CONNECT);
 }
 if(eq(a[0],"PAIR")&&(n==1||n==6)){
  Invitation p{};
  if(n==6&&(!*state.tag||!id(a[1])||!take(p.id,a[1])||!take(p.name,a[2])||!take(p.ip,a[3])||
             !take(p.method,a[4])||!take(p.code,a[5])||strlen(p.code)!=8||strspn(p.code,"0123456789")!=8))return false;
  if(!memcmp(&request,&p,sizeof p))return false;
  // A bare PAIR also follows expiry or too many wrong codes. Require
  // the broker's subsequent LIST before closing the confirmation screen.
  if(!p.active()&&panelNow==Pair){
   if(approved&&m.page==CONNECT)confirmDevice(request.id,1,false);
   else setPanel(Center);
  }
  shared.valid=false;request=p;approved=false;
  pairDeadline=p.active()?m.now+125000:0;
  if(p.active()){
   wakeLocal();
   if(m.page==CONNECT)setPanel(Pair);
   else if(m.page==HOME){m.asleep=false;m.touched=m.now;}
  }
  return true;
 }
 if(eq(a[0],"LIST")&&n>=1&&n<=65&&!((n-1)%4)){
  Device copy[16]{};int size=(n-1)/4;
  for(int i=0;i<size;++i){
   auto&q=copy[i];int j=i*4+1;
   if(!id(a[j])||!take(q.id,a[j])||!take(q.name,a[j+1])||
      !number(a[j+2],q.control,1)||!number(a[j+3],q.reconnect,1))return false;
   for(int k=0;k<i;++k)if(eq(copy[k].id,q.id))return false;
  }
  bool changed=false;
  if(panelNow==Checking){
   const Device*match=nullptr;
   for(int i=0;i<size;++i)if(eq(copy[i].id,check.id))match=&copy[i];
   // An old view-only row may still be present while the local grant
   // is in flight. It must keep its original persistence setting.
   if(!match||match->reconnect!=check.saved||(!match->control&&(!check.grant||check.listed))){
    unconfirmed();changed=true;
   }else if(match->control&&!check.listed){
    check.listed=true;++revision;changed=true;
   }
  }
  if(count==size&&!memcmp(devices,copy,sizeof devices))return changed;
  count=size;memcpy(devices,copy,sizeof devices);
  if(panelNow==ConfirmRevoke)setPanel(Devices);
  if(panelNow==Devices){offset=bound(offset,0,count?(count-1)/3:0);++revision;}
  return m.page==CONNECT;
 }
 if(eq(a[0],"USB")&&n==2&&take(feedback,a[1]))return m.page==CONNECT;
 return false;
}
inline bool process(char*buffer,bool busy){
 char*a[66]{};int n=0;
 while(buffer&&n<66)a[n++]=strsep(&buffer,"\t");
 if(buffer||!n)return false;
 auto cmd=a[0];
 if(eq(cmd,"STATE")||eq(cmd,"PAIR")||eq(cmd,"LIST")||eq(cmd,"USB"))return announce(n,a);
 if(n<2||!id(a[1]))return false;
 auto rid=a[1];
 if(locked()){shared.valid=false;ack(rid,"denied");return false;}
 if(eq(cmd,"FRAME")&&n==2){
  if(*shot.id){ack(rid,"busy");return false;}
  if(m.asleep||(busy&&masked())){ack(rid,"busy");return false;}
  shared.valid=false;take(shot.id,rid);shot.queued=true;shot.deadline=m.now+900;
  return false;
 }
 if(busy||assist::hand.n||workingScan||
    ((m.page==TRIAL||field.directActive||assist::ui.phase!=assist::Off)&&!eq(cmd,"TAP"))){
  ack(rid,"busy");return false;
 }
 if((eq(cmd,"TAP")||eq(cmd,"TEXT"))&&(*shot.id||!shared.consume())){
  ack(rid,"stale");return false;
 }
 shared.valid=false;
 bool ok=false;
 if(eq(cmd,"OPEN")&&n==3)ok=openApp(a[2]);
 if(eq(cmd,"TEXT")&&n==3)ok=input(a[2]);
 if(eq(cmd,"TAP")&&n==4){
  int x=0,y=0;
  ok=number(a[2],x,479)&&number(a[3],y,319)&&tapRemote(x,y);
 }
 if(eq(cmd,"LIGHT")&&n==3&&(!strcmp(a[2],"0")||!strcmp(a[2],"1")))ok=light(*a[2]=='1');
 if(ok)m.touched=m.now;
 ack(rid,ok?"ok":"denied");return ok;
}
inline bool pump(bool local){
 if(local)shared.valid=false;
 bool dirty=readUsb(m.now);
 int result=phonegrant::poll(); // Reap even if the user left or the link dropped.
 if(panelNow==Checking){
  if(m.page!=CONNECT||m.now>=check.deadline||(check.grant&&result<0)){
   unconfirmed();dirty=true;
  }else if(check.grant&&result>0){
   check.done=true;dirty=true;
  }
 }
 if(request.active()&&m.now>=pairDeadline){
  request=Invitation{};approved=false;pairDeadline=0;setPanel(Center);dirty=true;
 }
 link();
 if(fd<0)return dirty;
 if(m.now>=lastState+14000){forget();return true;}
 for(int i=0;i<6;i++){
  char packet[8193]{};
  ssize_t n=recv(fd,packet,sizeof packet-1,MSG_DONTWAIT|MSG_TRUNC);
  if(n<0&&(errno==EAGAIN||errno==EWOULDBLOCK||errno==EINTR))break;
  if(n<=0||size_t(n)>=sizeof packet||memchr(packet,0,size_t(n))||strpbrk(packet,"\r\n")){
   forget();return true;
  }
  dirty|=process(packet,local||dirty);
  clearSensitive(packet,size_t(n));
  if(fd<0)break;
 }
 // Finish pairing only after the broker confirms the device and local input is idle.
 if(!local&&!assist::hand.n&&m.page==CONNECT&&panelNow==Checking&&
    check.done&&check.listed&&!request.active()){
  setPanel(Center);m.set(HOME);return true;
 }
 return dirty;
}
// Freeze one rendered frame for the whole transfer. A changed layout
// invalidates its touch token even if a slow reader is still receiving it.
inline void flush(){
 if(fd<0)return;
 status();
 if(!shot.id[0])return;
 if(locked()||m.asleep||m.now>=shot.deadline){
  ack(shot.id,locked()?"denied":"busy");shot.stop();return;
 }
 if(shot.queued){shared.remember();memcpy(shot.copy,pixels,sizeof pixels);shot.queued=false;}
 for(int i=0;i<4&&shot.row<H;++i){
  char head[96];
  int len=snprintf(head,sizeof head,"RGB\t%.64s\t%d\n",shot.id,shot.row);
  iovec parts[]={{head,size_t(len)},{shot.copy+shot.row*W,40*W*sizeof(Color)}};
  msghdr msg{};msg.msg_iov=parts;msg.msg_iovlen=2;
  ssize_t n=sendmsg(fd,&msg,MSG_DONTWAIT|MSG_NOSIGNAL);
  if(n<0&&(errno==EAGAIN||errno==EWOULDBLOCK||errno==EINTR))return;
  if(n!=ssize_t(size_t(len)+parts[1].iov_len)){forget();return;}
  shot.row+=40;
 }
 if(shot.row==H)shot.stop();
}
}
