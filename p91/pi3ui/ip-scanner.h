#pragma once
// Local ARP data and DNS-SD announcements. Automatic cable handling uses only
// Cache::readLinux, never the records added by this screen.
#include <sys/wait.h>
#include <signal.h>
#include <grp.h>
#include <errno.h>
#include <strings.h>
#include <ifaddrs.h>
#include <net/if.h>
#include <netpacket/packet.h>
#include <arpa/inet.h>
#include <linux/rtnetlink.h>
#include <sys/socket.h>
#include <unistd.h>
#include "ip-inventory.h"
#include "device-link.h"
#include "ip-catalog.h"
namespace ipscan {
static catalog::Lookup oui;
constexpr int Max=256;
constexpr Ms Interval=5000;
struct Peer {
 uint32_t addr=0; uint8_t mac[6]{}; unsigned state=0;
 bool recent()const{return state==NUD_REACHABLE;}
 bool fixed()const{return state==NUD_PERMANENT;}
};
static inline bool validIP(uint32_t addr){
 return addr>>24 && addr>>24!=127 && addr>>24<224;
}
static inline void textIP(uint32_t a,char (&dst)[16]){
 if(!a){strcpy(dst,"–");return;}
 snprintf(dst,sizeof dst,"%u.%u.%u.%u",unsigned(a>>24),unsigned(a>>16&255),unsigned(a>>8&255),unsigned(a&255));
}
static inline void textMAC(const Peer&p,char (&dst)[18]){
 constexpr char hex[]="0123456789ABCDEF";
 for(int i=0;i<6;i++){dst[3*i]=hex[p.mac[i]>>4];dst[3*i+1]=hex[p.mac[i]&15];dst[3*i+2]=i==5?0:':';}
}
struct Link {
 int idx=0,count=0;bool limited=false,online=false;
 uint32_t self=0,mask=0,gateway=0,metric=~uint32_t(0);
 Peer rows[Max]{};
 bool local(uint32_t ip)const{
  if(!self||!online||!mask||!validIP(ip)||ip==self||((self^ip)&mask))return false;
  return ~mask<=1u||((ip&~mask)!=0&&(ip&~mask)!=~mask);
 }
 void add(const Peer&p){
  if(!local(p.addr)||(p.mac[0]&1)||!memcmp(p.mac,"\0\0\0\0\0\0",6))return;
  if(!p.recent()&&!p.fixed()&&p.state!=NUD_STALE&&p.state!=NUD_DELAY&&p.state!=NUD_PROBE)return;
  int pos=0;
  while(pos<count&&rows[pos].addr<p.addr)++pos;
  if(pos<count&&rows[pos].addr==p.addr){rows[pos]=p;return;}
  if(count==Max){limited=true;return;}
  for(int i=count;i>pos;--i)rows[i]=rows[i-1];
  rows[pos]=p;++count;
 }
 void route(uint32_t gw,uint32_t cost){
  if(local(gw)&&cost<metric){gateway=gw;metric=cost;}
 }
};
static inline void cidr(const Link& l,char (&out)[20]){
 if(!l.self||!l.mask){strcpy(out,"–");return;}
 char net[16];textIP(l.self&l.mask,net);
 int bits=0;
 for(uint32_t mask=l.mask;mask;mask<<=1)++bits;
 snprintf(out,sizeof out,"%s/%u",net,unsigned(bits)&63);
}
struct Cache {
 Link links[2]{};bool unavailable=false,routeRead=false;
 Link* find(const char*name){
  return !name?nullptr:!strcmp(name,"eth0")?links:!strcmp(name,"wlan0")?links+1:nullptr;
 }
 void interfaces(const ifaddrs*head){
  for(auto a=head;a;a=a->ifa_next){
   Link*l=find(a->ifa_name);
   if(!l||!a->ifa_addr||!(a->ifa_flags&IFF_UP))continue;
   l->online=(a->ifa_flags&IFF_RUNNING)!=0;
   if(a->ifa_addr->sa_family==AF_PACKET){
    l->idx=reinterpret_cast<const sockaddr_ll*>(a->ifa_addr)->sll_ifindex;
   }else if(a->ifa_addr->sa_family==AF_INET&&a->ifa_netmask&&a->ifa_netmask->sa_family==AF_INET&&!l->self){
    uint32_t ip=ntohl(reinterpret_cast<const sockaddr_in*>(a->ifa_addr)->sin_addr.s_addr);
    uint32_t mask=ntohl(reinterpret_cast<const sockaddr_in*>(a->ifa_netmask)->sin_addr.s_addr);
    if(validIP(ip)&&mask&&!(~mask&(~mask+1))){l->self=ip;l->mask=mask;}
   }
  }
 }
 void routeLine(const char*line){
  char name[16];unsigned dest,gw,flags,metric,mask;
  if(sscanf(line,"%15s %8x %8x %4x %*u %*u %9u %8x",name,&dest,&gw,&flags,&metric,&mask)!=6||
     dest||mask||(flags&3)!=3||(flags&0x200))return;
  if(Link*l=find(name))l->route(ntohl(gw),metric);
 }
 void neighbor(const ndmsg&msg,const unsigned char*attr,size_t len){
  if(msg.ndm_family!=AF_INET||msg.ndm_ifindex<=0||(msg.ndm_flags&NTF_PROXY)||msg.ndm_type!=RTN_UNICAST)return;
  Link*l=nullptr;for(auto&link:links)if(link.idx==msg.ndm_ifindex)l=&link;
  if(!l)return;
  Peer p{};p.state=msg.ndm_state;
  bool ip=false,mac=false;
  while(len){
   if(len<sizeof(rtattr))return;
   rtattr a{};memcpy(&a,attr,sizeof a);
   if(a.rta_len<sizeof a||RTA_ALIGN(a.rta_len)>len)return;
   if(a.rta_type==NDA_DST){
    if(ip||a.rta_len!=sizeof a+4)return;
    memcpy(&p.addr,attr+sizeof a,4);p.addr=ntohl(p.addr);ip=true;
   }else if(a.rta_type==NDA_LLADDR){
    if(mac||a.rta_len!=sizeof a+6)return;
    memcpy(p.mac,attr+sizeof a,6);mac=true;
   }
   size_t step=RTA_ALIGN(a.rta_len);
   attr+=step;len-=step;
  }
  if(ip&&mac)l->add(p);
 }
 // Read a multipart NETLINK_ROUTE dump. Discard interrupted or partial snapshots.
 int packet(const unsigned char*data,size_t len){
  while(len){
   if(len<sizeof(nlmsghdr))return -1;
   nlmsghdr h{};memcpy(&h,data,sizeof h);
   if(h.nlmsg_seq!=1||h.nlmsg_len<sizeof h||h.nlmsg_len>len||NLMSG_ALIGN(h.nlmsg_len)>len||
      (h.nlmsg_flags&NLM_F_DUMP_INTR))return -1;
   if(h.nlmsg_type==NLMSG_DONE){
    int err=0;
    if(h.nlmsg_len==sizeof h+sizeof err)memcpy(&err,data+sizeof h,sizeof err);
    else if(h.nlmsg_len!=sizeof h)return -1;
    return err?-1:1;
   }
   if(h.nlmsg_type!=RTM_NEWNEIGH||h.nlmsg_len<NLMSG_LENGTH(sizeof(ndmsg)))return -1;
   ndmsg msg{};memcpy(&msg,data+sizeof h,sizeof msg);
   const size_t prefix=NLMSG_LENGTH(sizeof msg);
   neighbor(msg,data+prefix,h.nlmsg_len-prefix);
   size_t step=NLMSG_ALIGN(h.nlmsg_len);data+=step;len-=step;
  }
  return 0;
 }
 bool dump(){
  struct Query {nlmsghdr header;ndmsg neighbor;} q{};
  q.header.nlmsg_len=NLMSG_LENGTH(sizeof(ndmsg));q.header.nlmsg_type=RTM_GETNEIGH;
  q.header.nlmsg_flags=NLM_F_REQUEST|NLM_F_DUMP;q.header.nlmsg_seq=1;q.neighbor.ndm_family=AF_INET;
  sockaddr_nl kernel{};kernel.nl_family=AF_NETLINK;
  int fd=socket(AF_NETLINK,SOCK_DGRAM|SOCK_NONBLOCK|SOCK_CLOEXEC,NETLINK_ROUTE);
  if(fd<0)return false;
  bool ok=false;
  if(sendto(fd,&q,sizeof q,0,reinterpret_cast<const sockaddr*>(&kernel),sizeof kernel)==ssize_t(sizeof q)){
   for(int k=0;k<64;k++){
    unsigned char buf[32768];sockaddr_nl from{};socklen_t n=sizeof from;
    ssize_t size=recvfrom(fd,buf,sizeof buf,MSG_TRUNC,reinterpret_cast<sockaddr*>(&from),&n);
    if(size<=0||size>ssize_t(sizeof buf)||n!=sizeof from||from.nl_family!=AF_NETLINK||from.nl_pid!=0)break;
    int status=packet(buf,size_t(size));if(status){ok=status==1;break;}
   }
  }
  ::close(fd);return ok;
 }
 void readLinux(){
  ifaddrs*head=nullptr;
  if(getifaddrs(&head)!=0){unavailable=true;return;}
  interfaces(head);freeifaddrs(head);
  if(FILE*routes=fopen("/proc/net/route","re")){
   char buf[512];
   for(int n=0;n<1024&&fgets(buf,sizeof buf,routes);++n)routeLine(buf);
   routeRead=feof(routes)&&!ferror(routes);fclose(routes);
  }
  if(!dump()){
   unavailable=true;
   for(auto&l:links){l.count=0;l.limited=false;}
  }
 }
 void example(){
  for(int i=0;i<2;i++){
   Link&l=links[i];l.online=true;l.idx=i+2;l.mask=0xffffff00u;
   uint32_t net=i?0xc6336400u:0xc0000200u;
   l.self=net+(i?12:8);l.gateway=net+1;
   const int ids[]={1,23,46,82,114,216};
   for(int j=0;j<(i?3:6);j++){
    Peer p{};p.addr=net+ids[j];p.state=j%3==2?NUD_STALE:NUD_REACHABLE;
    p.mac[0]=2;p.mac[1]=0x46;p.mac[2]=i+1;p.mac[3]=0x97;p.mac[4]=j+10;p.mac[5]=ids[j];l.add(p);
   }
  }
 }
};
#include "ip-announcements.h"
struct State {
 Cache cache{};View from=MENU;int tab=0,page=0;Ms next=0;
 bool sources=false;Peer selected{};inventory::Record details{};
 void select(const Peer&p){
  selected=p;
  details=p.addr&&p.state?inventory::lookup(p.mac,illustrationOnly):inventory::Record{};
  if(!illustrationOnly&&field.allowed()&&p.addr&&!*details.vendor)oui.select(p.mac);else oui.clear();
 }
 Link& link(){return cache.links[tab];}
 int pages(){return (link().count+2)/3;}
 void constrain(){
  page=bound(page,0,pages()>0?pages()-1:0);
  if(!selected.addr)return;
  for(int i=0;i<link().count;i++){
   auto&p=link().rows[i];
   if(p.addr==selected.addr&&!memcmp(p.mac,selected.mac,6)){select(p);page=i/3;return;}
  }
  select(Peer{});
 }
 void refresh(Ms now){
  next=now+Interval;cache=Cache{};
  if(illustrationOnly)cache.example();
#ifndef PI3_FIELD_TEST
  else if(field.allowed()){
   cache.readLinux();browser.sync(cache,now);
  }
#endif
  else cache.unavailable=true;
  constrain();
 }
};
static State state;
static inline void close(){oui.clear();browser.clear();state=State{};}
static inline void open(View from=MENU){
 close();state.from=from==EXTRAS?EXTRAS:from==UTILITIES?UTILITIES:MENU;state.refresh(m.now);
 if((!state.link().online||!state.link().self)&&state.cache.links[1].online&&state.cache.links[1].self)state.tab=1;
 if(!illustrationOnly&&uplink::current==uplink::Wireless&&!state.link().gateway&&
    state.link().count==0&&state.cache.links[1].online&&state.cache.links[1].self)state.tab=1;
}
static inline bool poll(Ms now){
 if(m.asleep)return false;
 bool changed=!illustrationOnly&&browser.pump(state.cache,now);
 bool redraw=oui.step();
 if(browser.active&&browser.lastSec!=now/1000){browser.lastSec=now/1000;redraw=true;}
 if(!changed&&now<state.next)return redraw;
 state.refresh(now);return true;
}
static inline void demo(int i){
 if(!illustrationOnly)return;
 close();state.next=m.now+Interval;
 if(i==4)return;
 state.cache.example();state.tab=i==2||i>=10;
 int row=i>=5?(i-4)%6:0;
 state.page=i==1||(i>=7&&i<=9);
 if(i==3||(i>=5&&i<=12))state.select(state.link().rows[row]);
}
static inline const char* choice(){
 if(state.tab||!state.selected.addr||state.selected.addr==state.link().gateway)return nullptr;
 if(!state.selected.state||(!illustrationOnly&&!state.details.known))return nullptr;
 const auto&r=state.details;
 char ip[16];textIP(state.selected.addr,ip);
 if(!illustrationOnly&&!field.privateHost(ip))return nullptr;
 switch(device::kind(r)){
  case device::Camera:{
   int ix=device::token(r.services,"CAM");
   return ix<=24&&(ix||device::cameraBrand(r.vendor)>=0)?"Mở camera":nullptr;
  }
  case device::Printer:return device::token(r.services,"IPP")==631?"Kết nối máy in":"Mở máy in";
  case device::Clock:return device::token(r.services,"CHAMCONG")?"Kết nối":"Nhập cổng";
  default:return nullptr;
 }
}
static inline void tap(int x,int y){
 if(m.asleep||x<0||x>=W||y<0||y>=H)return;
 if(y<54&&x>=405){m.set(HOME);return;}
 if(y<54&&x<123){
  if(state.sources)state.sources=false;
  else if(state.selected.addr)state.select(Peer{});
  else m.set(state.from);
  return;
 }
 if(state.sources){
  if(y>=265&&x>=10&&x<470)state.sources=false;
  return;
 }
 if(state.selected.addr){
  if(y>=265&&y<313&&x>=10&&x<470){
   if(!choice()||x<224)state.select(Peer{});
   else if(x>=234){
    const auto item=state.details;
    if(!illustrationOnly&&field.allowed()){
     state.refresh(m.now);
     if(!state.selected.addr||!choice()||strcmp(item.kind,state.details.kind)||
        strcmp(item.vendor,state.details.vendor)||strcmp(item.services,state.details.services))return;
    }
    char ip[16];textIP(state.selected.addr,ip);
    device::launch(item,ip,false);
   }
  }
  return;
 }
 if(y>=60&&y<101){
  if(x>=296&&x<470){
   if(!illustrationOnly){
    if(browser.active)browser.halt(m.now);else {browser.begin(m.now);state.page=0;}
   }else if(!browser.busy())browser.next=0;
   state.refresh(m.now);return;
  }
  if((x>=10&&x<146)||(x>=153&&x<289)){state.tab=x>=153;state.page=0;return;}
 }
 if(y>=137&&y<263&&x>=10&&x<470&&(y-137)%42<40){
  int idx=state.page*3+(y-137)/42;if(idx<state.link().count)state.select(state.link().rows[idx]);
 }
 if(y>=268&&y<314){
  if(x>=149&&x<331&&!illustrationOnly)state.sources=true;
  if(x>=10&&x<142&&state.page)--state.page;
  if(x>=338&&x<470&&state.page+1<state.pages())++state.page;
 }
}
// Up to two wrapped lines of locally reported services. Never treat omission as "closed".
static inline void serviceText(const char*s){
 if(!*s){txt(144,203,3,"Chưa có dữ liệu",muted,-1);return;}
 if(tw(3,s)<=322){txt(144,203,3,s,white,-1);return;}
 int size=3;while(size>0&&tw(size,s)>631)--size;
 int width=0;auto t=s;const char*cut=nullptr;
 while(*t){
  auto prev=t;int w=glyph(size,rune(t)).adv;if(width+w>322){t=prev;break;}
  width+=w;if(*prev==','||*prev==' ')cut=t;
 }
 if(cut&&tw(size,cut)<=322)t=cut;
 char first[128]{};memcpy(first,s,t-s);
 txt(144,202,size,first,white,-1,322);
 while(*t==' ')++t;
 brief(144,221,size,t,white,322);
}
static inline const char*why(){
 if(browser.busy())return "đang tìm";
 const char*id=browser.reason;
 if(!strcmp(id,"ok"))return "hoàn tất";
 if(!strcmp(id,"missing"))return "thiếu avahi-browse";
 if(!strcmp(id,"timeout"))return "hết thời gian";
 if(!strcmp(id,"exit"))return "lỗi dịch vụ";
 if(!strcmp(id,"truncated"))return "chưa hoàn tất";
 if(!strcmp(id,"limit"))return "chạm giới hạn";
 if(!strcmp(id,"no_link"))return "chờ địa chỉ IP";
 if(!strcmp(id,"idle"))return "chưa có dữ liệu";
 return id;
}
static inline void draw(){
 auto&l=state.link();
 char ip[16],mac[18],self[16],net[20],label[80];
 textIP(l.self,self);cidr(l,net);
 const char*name=state.tab?"Wi-Fi":"LAN";
 if(state.sources&&!illustrationOnly){
  back("Nguồn dữ liệu");
  const int t=state.tab;
  const int totals[]={browser.arp[t],Browser::count(browser.shown,t),Browser::count(browser.ads.entries,t),Browser::count(browser.leases,t)};
  const char*keys[]={"ARP","mDNS","SSDP","DHCP"};
  const char*notes[]={"Bảng mạng của Pi",why(),browser.ads.available[t]?"Nhận thông báo":"Chưa nhận được",browser.files[t]?"Tệp còn hiệu lực":"Thiếu tệp cục bộ"};
  snprintf(label,sizeof label,"%s   ·   %d IP khác nhau%s",name,l.count,browser.limited()||l.limited?"   ·   Có giới hạn":"");
  txt(240,74,5,label,cyan);
  for(int i=0;i<4;i++){
   int y=107+34*i;txt(19,y,4,keys[i],white,-1);
   snprintf(label,sizeof label,"%d",totals[i]);txt(163,y,4,label,gold,1);
   brief(189,y,4,notes[i],muted,273);
  }
  txt(240,245,3,"Các nguồn có thể trùng IP hoặc thiếu máy im lặng",muted,0,453);
  pill(10,265,460,48,"Về danh sách",bg,cyan,5);return;
 }
 if(state.selected.addr){
  const auto&p=state.selected;const auto&r=state.details;
  textIP(p.addr,ip);textMAC(p,mac);
  auto*notice=illustrationOnly?nullptr:browser.info(state.tab,p);
  if(!p.state&&!memcmp(p.mac,"\0\0\0\0\0\0",6))strcpy(mac,"Chưa có MAC");
  back(illustrationOnly?"IP · Minh họa":"Chi tiết IPv4");
  outlineCard(10,60,460,58,12,mix(panel,cyan,18),mix(edge,cyan,74));
  brief(21,76,5,*r.name?r.name:notice&&*notice->name?notice->name:"Chưa rõ tên",white,245);
  txt(456,76,3,!p.state?(notice&&(notice->source&(Announced|Beacon))?"Tự giới thiệu":"DHCP · chưa xác nhận"):
              p.recent()?"Vừa xác nhận liên lạc":p.fixed()?"Địa chỉ tĩnh":"Đã lưu trong ARP",p.recent()?cyan:gold,1,182);
  txt(21,101,6,ip,cyan,-1,211);txt(456,101,5,mac,white,1,211);
  bool router=p.addr==l.gateway;
  txt(16,134,3,"Loại thiết bị",muted,-1);
  brief(144,134,4,*r.kind?r.kind:router?"Router":notice&&*notice->kind?notice->kind:*oui.kind()?oui.kind():"Chưa rõ",white,router?214:322);
  if(router)txt(464,134,3,"Cổng mạng",blue,1,102);
  txt(16,157,3,"Hãng",muted,-1);brief(144,157,4,*r.vendor?r.vendor:*oui.vendor()?oui.vendor():oui.busy()?"Đang tra MAC…":"Chưa rõ",white,322);
  txt(16,180,3,"Hệ điều hành",muted,-1);brief(144,180,4,*r.os?r.os:"Chưa rõ",white,322);
  txt(16,203,3,"Dịch vụ và cổng",muted,-1,125);
  char advertised[128]{};if(notice)notice->services(advertised);
  serviceText(*r.services?r.services:advertised);
  box(14,233,452,1,edge);
  if(r.known&&*r.date)snprintf(label,sizeof label,"Hồ sơ  %s",r.date);
  else if(notice)snprintf(label,sizeof label,"%s",notice->source&Announced?"Dịch vụ công bố · mDNS":notice->source&Beacon?"Thiết bị công bố · SSDP":"Danh sách DHCP còn hạn");
  else snprintf(label,sizeof label,"%s",r.known?"Hồ sơ chưa ghi thời gian":"Chưa có hồ sơ thiết bị");
  txt(16,248,3,label,muted,-1,253);
  snprintf(label,sizeof label,"%s  ·  Không dò cổng",name);txt(464,248,3,label,blue,1,193);
  if(const char*action=choice()){
   pill(10,265,214,48,"Về danh sách",white,panel,5);
   pill(234,265,236,48,action,bg,cyan,5);
  }else pill(10,265,460,48,"Về danh sách",bg,cyan,5);
  return;
 }
 back(illustrationOnly?"Quét IP · Minh họa":"Thiết bị mạng");
 pill(10,60,136,41,"LAN",!state.tab?bg:muted,!state.tab?cyan:panel,5);
 pill(153,60,136,41,"Wi-Fi",state.tab?bg:muted,state.tab?cyan:panel,5);
 if(illustrationOnly)pill(296,60,174,41,browser.busy()?"Đang tìm…":"Làm mới",blue,panel,5);
 else{
  int left=browser.remaining(m.now);
  if(browser.active)snprintf(label,sizeof label,"Dừng · %d s",left);else strcpy(label,"Quét lại");
  pill(296,60,174,41,label,blue,panel,5);
  if(browser.active){card(10,130,460,3,1,edge);int n=(60-left)*460/60;if(n>1)card(10,130,n,3,1,cyan);}
 }
 snprintf(label,sizeof label,"Pi   %s",self);txt(13,119,3,label,muted,-1,221);
 snprintf(label,sizeof label,"Mạng   %s",net);txt(466,119,3,label,muted,1,221);
 if(!l.count){
  txt(240,182,6,state.cache.unavailable?"Chưa đọc được bảng mạng":!l.online?"Chưa có liên kết":!l.self?"Pi chưa có IPv4":"Chưa có địa chỉ trong ARP",gold);
  txt(240,216,4,illustrationOnly?"Chỉ hiện thiết bị Pi đã liên lạc":
      browser.busy()?"Đang nhận thông báo thiết bị…":browser.failed?"Chưa nhận được dữ liệu mDNS":"Chưa có thiết bị tự giới thiệu",muted);
 }else for(int row=0;row<3;row++){
  int i=state.page*3+row;if(i>=l.count)break;
  auto&p=l.rows[i];int y=137+row*42;
  textIP(p.addr,ip);textMAC(p,mac);
  press::mark(10,y,460,40,8);card(10,y,460,40,8,panel);
  Color hue=p.recent()?cyan:gold;
  disc(22,y+20,4,hue);
  auto*notice=illustrationOnly?nullptr:browser.info(state.tab,p);
  if(!p.state&&!memcmp(p.mac,"\0\0\0\0\0\0",6))strcpy(mac,"Chưa có MAC");
  bool gateway=!illustrationOnly&&p.addr==l.gateway;
  const char*desc=notice&&*notice->name?notice->name:notice&&*notice->kind?notice->kind:mac;
  const char*source=gateway?"Router":notice?(notice->source&Announced?"mDNS":notice->source&Beacon?"SSDP":"DHCP"):
                     p.recent()?"Gần đây":p.fixed()?"Tĩnh":"Đã lưu";
  txt(34,y+20,5,ip,white,-1,145);
  if(illustrationOnly)txt(184,y+20,3,mac,muted,-1,168);
  else brief(184,y+20,3,desc,muted,168);
  txt(400,y+20,3,source,hue,0,85);
  chevron(454,y+20,blue);
 }
 if(!illustrationOnly&&l.count==1&&l.rows[0].addr==l.gateway){
  txt(240,205,4,browser.busy()?"Đang tìm thêm thiết bị…":"Hiện chỉ thấy router",gold);
  txt(240,235,3,browser.failed?"Kiểm tra dịch vụ Avahi trên Pi":"Thiết bị không tự giới thiệu có thể bị thiếu",muted,0,450);
 }
 pill(10,268,132,46,"Trước",state.page?white:muted,state.page?panel:mix(bg,panel,132),5);
 bool more=state.page+1<state.pages();
 pill(338,268,132,46,"Sau",more?white:muted,more?panel:mix(bg,panel,132),5);
 snprintf(label,sizeof label,"%d%s IP  ·  %d / %d",l.count,l.limited?"+":"",l.count?state.page+1:0,state.pages());
 if(!illustrationOnly){
  pill(149,268,182,46,"",white,panel,4);txt(240,281,4,label,white,0,174);
  txt(240,302,2,"Xem nguồn dữ liệu",cyan,0,172);return;
 }
 txt(240,280,4,label,white,0,188);
 const char*note=illustrationOnly?"Chỉ đọc ARP · Không dò":browser.busy()?"Đang tìm thiết bị":
     browser.failed?"mDNS chưa hoàn tất":(browser.shown.truncated||browser.leases.truncated)?"Đã giới hạn số lượng":
     browser.leases.count?"ARP · mDNS · DHCP":"ARP · mDNS";
 txt(240,303,2,note,muted,0,187);
}
}
