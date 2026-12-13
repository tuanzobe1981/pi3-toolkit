#pragma once
// A confirmed point-to-point cable only. A device can announce its own IPv4
// address before the Pi has one. Never infer it from an ARP question's target,
// add an address, alter routing, or feed an observation to the camera service.
#include <sys/stat.h>
namespace camip {
constexpr unsigned Arp=0x0806,Ethernet=1;
constexpr Ms Window=60000;
enum Status {Confirm,Armed,Listening,Found,Silent,NoAddress,NoCable,Shared,Changed,Denied,Uncertain,Other};
inline bool validMac(const uint8_t*a){return !(a[0]&1)&&memcmp(a,"\0\0\0\0\0\0",6);}
inline bool privateIP(uint32_t ip){
 return ip>>24==10||(ip>>20)==0xac1||(ip>>16)==0xc0a8||
        (ip>=0xa9fe0100u&&ip<=0xa9fefeffu);
}
struct Cable {
 int index=0,count=0;
 uint32_t own[32]{};
 uint8_t local[6]{},peer[6]{};
 bool online=false,checked=false,shared=false;
 bool self(uint32_t addr)const{
  for(int i=0;i<count;i++)if(own[i]==addr)return true;
  return false;
 }
 void other(const uint8_t*mac){
  if(!validMac(mac)||!memcmp(mac,local,6))return;
  if(validMac(peer)&&memcmp(peer,mac,6))shared=true;
  else memcpy(peer,mac,6);
 }
 bool route(const char*s){
  char dev[16]{};unsigned dest=0,gw=0,flags=0;
  if(sscanf(s,"%15s %8x %8x %8x",dev,&dest,&gw,&flags)!=4)return false;
  if(!strcmp(dev,"eth0")&&(flags&1u))shared=true;
  return true;
 }
 bool route6(const char*s){
  char dst[33]{},src[33]{},gw[33]{},dev[16]{};
  unsigned prefix=0,origin=0,metric=0,ref=0,use=0,flags=0;
  if(sscanf(s,"%32s %2x %32s %2x %32s %8x %8x %8x %8x %15s",
            dst,&prefix,src,&origin,gw,&metric,&ref,&use,&flags,dev)!=10)return false;
  // Ignore the kernel's local link and multicast IPv6 routes only.
  if(!strcmp(dev,"eth0")&&(flags&1u)&&
     ((!prefix||((strncasecmp(dst,"fe80",4)||prefix<10)&&(strncasecmp(dst,"ff",2)||prefix<8)))||
       strspn(gw,"0")!=32))shared=true;
  return true;
 }
 bool neighbor(const char*s){
  char ip[16]{},addr[18]{},dev[16]{};unsigned hardware=0,flags=0;
  if(sscanf(s,"%15s %x %x %17s %*s %15s",ip,&hardware,&flags,addr,dev)!=5)return false;
  if(strcmp(dev,"eth0")||!(flags&2u))return true;
  if(hardware!=Ethernet||strlen(addr)!=17)return false;
  uint8_t mac[6]{};
  for(int i=0;i<6;i++){
   char octet[3]={addr[3*i],addr[3*i+1],0};
   if((i&&addr[i*3-1]!=':')||strspn(octet,"0123456789abcdefABCDEF")!=2)return false;
   mac[i]=uint8_t(strtoul(octet,nullptr,16));
  }
  // This file is used only as a veto. An old ARP entry is never a result.
  other(mac);return true;
 }
};

#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
inline Cable inspect(){
 Cable c{};
 ifaddrs*head=nullptr;
 if(getifaddrs(&head)!=0)return c;
 bool overflow=false;
 for(auto*a=head;a;a=a->ifa_next){
  if(!a->ifa_addr||!a->ifa_name)continue;
  bool wire=strcmp(a->ifa_name,"eth0")==0;
  if(a->ifa_addr->sa_family==AF_INET){
   if(c.count>=32){overflow=true;continue;}
   c.own[c.count++]=ntohl(reinterpret_cast<const sockaddr_in*>(a->ifa_addr)->sin_addr.s_addr);
   if(wire)c.shared=true; // no existing IPv4 lease or active network
  }
  if(!wire||a->ifa_addr->sa_family!=AF_PACKET)continue;
  auto*ll=reinterpret_cast<const sockaddr_ll*>(a->ifa_addr);
  if(ll->sll_hatype!=Ethernet||ll->sll_halen!=6)continue;
  c.index=ll->sll_ifindex;memcpy(c.local,ll->sll_addr,6);
  c.online=(a->ifa_flags&(IFF_UP|IFF_RUNNING))==(IFF_UP|IFF_RUNNING);
  if(a->ifa_flags&(IFF_MASTER|IFF_SLAVE|IFF_PROMISC))c.shared=true;
 }
 freeifaddrs(head);
 if(overflow||!c.online||!c.index||!validMac(c.local))return c;
 struct stat st{};
 if(stat("/sys/class/net/eth0/device",&st)||!S_ISDIR(st.st_mode))return c;
 if(lstat("/sys/class/net/eth0/master",&st)==0)c.shared=true;
 else if(errno!=ENOENT)return c;
 if(lstat("/sys/class/net/eth0/bridge",&st)==0)c.shared=true;
 else if(errno!=ENOENT)return c;
 auto table=[&](const char*path,bool skip,bool(Cable::*parse)(const char*)){
  FILE*f=fopen(path,"re");
  if(!f)return parse==&Cable::route6&&errno==ENOENT;
  char line[512];
  bool ok=!skip||fgets(line,sizeof line,f)!=nullptr;
  for(int i=0;ok&&i<512&&fgets(line,sizeof line,f);i++)
   ok=strchr(line,'\n')&&(c.*parse)(line);
  ok=ok&&feof(f)&&!ferror(f);fclose(f);return ok;
 };
 c.checked=table("/proc/net/route",true,&Cable::route)&&
           table("/proc/net/ipv6_route",false,&Cable::route6)&&
           table("/proc/net/arp",true,&Cable::neighbor);
 return c;
}
#endif

struct Session {
 Status stage=Confirm;
 Cable line{};
 int fd=-1,seconds=60;
 Ms start=0,inspectAt=0,next=0;
 uint32_t candidate=0,videoIP=0,requestSender=0;
 uint8_t candidateMac[6]{};
 bool probe=false;
 void finish(Status result){
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
  if(fd>=0)::close(fd);
#endif
  fd=-1;stage=result;line=Cable{};videoIP=0;
  if(stage!=Found){candidate=0;memset(candidateMac,0,sizeof candidateMac);}
 }
 bool check(const Cable&c){
  if(!c.online){finish(NoCable);return false;}
  if(c.shared){finish(Shared);return false;}
  if(!c.checked||c.index<=0||!validMac(c.local)){finish(Uncertain);return false;}
  if(line.index&&(c.index!=line.index||memcmp(c.local,line.local,6))){
   finish(Changed);return false;
  }
  Cable fresh=c;fresh.other(line.peer);
  if(fresh.shared){finish(Shared);return false;}
  if(candidate&&fresh.self(candidate)){finish(Changed);return false;}
  line=fresh;return true;
 }
 void begin(const Cable&c,Ms now){
  finish(Confirm);*this=Session{};
  if(!check(c))return;
  stage=Listening;start=now;inspectAt=now+500;
 }
 void arm(const Cable&c,Ms now){
  if(c.online){begin(c,now);return;}
  finish(Confirm);*this=Session{};stage=Armed;start=now;
 }
 // Source hardware address must agree at the link and ARP layers. Accept
 // announcements or repeated broadcast requests from one private sender.
 void notice(const sockaddr_ll&from,const uint8_t*data,size_t len){
  if(stage!=Listening||!data||len<28||from.sll_family!=AF_PACKET||
     from.sll_ifindex!=line.index||from.sll_protocol!=htons(Arp)||
     from.sll_hatype!=Ethernet||from.sll_halen!=6||from.sll_pkttype!=PACKET_BROADCAST||
     !validMac(from.sll_addr)||!memcmp(from.sll_addr,line.local,6))return;
  line.other(from.sll_addr);
  if(line.shared){finish(Shared);return;}
  if(memcmp(data,"\x00\x01\x08\x00\x06\x04\x00",7)||(data[7]!=1&&data[7]!=2)||
     memcmp(from.sll_addr,data+8,6))return;
  uint32_t ip=0;memcpy(&ip,data+14,sizeof ip);ip=ntohl(ip);
  if(!ip){probe=true;return;}
  // Cameras with static addresses often ask for a gateway repeatedly.
  // Only use the sender field. The target is never a camera candidate.
  if(memcmp(data+14,data+24,4)){
   if(data[7]!=1||!privateIP(ip)||line.self(ip))return;
   if(!requestSender&&!candidate){requestSender=ip;return;}
  }
  if(requestSender&&requestSender!=ip){finish(Changed);return;}
  if(!privateIP(ip)||line.self(ip)||(candidate&&candidate!=ip)){finish(Changed);return;}
  candidate=ip;memcpy(candidateMac,from.sll_addr,sizeof candidateMac);
 }
 bool tick(const Cable&c,Ms now){
  if(stage!=Listening&&stage!=Armed)return false;
  if(now<start){finish(Changed);return true;}
  if(stage==Armed){
   if(now-start>=Window){seconds=0;finish(NoCable);return true;}
   int left=int((Window-(now-start)+999)/1000);
   bool changed=left!=seconds;seconds=left;
   if(!c.online)return changed;
   if(!check(c))return true;
   stage=Listening;inspectAt=now+500;return true;
  }
  if(!check(c))return true;
  if(now-start>=Window){
   // A single Hello without an ARP sender is a video hint only. Never
   // invent a MAC or associate such a hint with a saved camera profile.
   if(!candidate&&!probe&&!validMac(line.peer)&&privateIP(videoIP)&&!line.self(videoIP))
    candidate=videoIP;
   seconds=0;finish(candidate?Found:probe?NoAddress:Silent);return true;
  }
  int left=int((Window-(now-start)+999)/1000);
  bool changed=left!=seconds;seconds=left;return changed;
 }
};
static Session session;
static View fromPage=CAMERA;
inline bool active(){return session.stage==Armed||session.stage==Listening;}
inline void close(){session.finish(Confirm);session=Session{};}
inline void open(View origin){close();fromPage=origin;}
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
inline void listenOnCable(){
 if(session.stage!=Listening||session.fd>=0)return;
 // Protocol zero keeps the socket inert until it is bound to this one link.
 session.fd=::socket(AF_PACKET,SOCK_DGRAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0);
 if(session.fd<0){session.finish(Denied);return;}
#ifdef PACKET_IGNORE_OUTGOING
 int yes=1;
 setsockopt(session.fd,SOL_PACKET,PACKET_IGNORE_OUTGOING,&yes,sizeof yes);
#endif
 sockaddr_ll addr{};addr.sll_family=AF_PACKET;addr.sll_ifindex=session.line.index;
 addr.sll_protocol=htons(Arp);
 if(::bind(session.fd,reinterpret_cast<sockaddr*>(&addr),sizeof addr)!=0)
  session.finish(Denied);
}
#endif
inline void begin(){
 close();
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
 if(!field.allowed()||illustrationOnly){session.finish(Denied);return;}
 session.arm(inspect(),m.now);
 listenOnCable();
#else
 session.finish(Denied);
#endif
}
inline bool poll(Ms now){
 auto&s=session;
 if(!active())return false;
 bool changed=false;
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
 if(!field.allowed()||illustrationOnly||m.asleep){s.finish(Denied);return true;}
 if(s.stage==Armed){
  // Wait for carrier only. Open the ARP descriptor after all isolation
  // checks succeed, using the remainder of the original 60-second window.
  if(now<s.inspectAt&&now>=s.start&&now-s.start<Window)return false;
  s.inspectAt=now+30;
  bool connected=false;
  if(FILE*carrier=fopen("/sys/class/net/eth0/carrier","re")){
   connected=fgetc(carrier)=='1';fclose(carrier);
  }
  changed=s.tick(connected?inspect():Cable{},now);
  if(s.stage!=Listening)return changed;
  listenOnCable();
  if(s.stage!=Listening)return true;
 }
 if(now>=s.start&&now-s.start>=Window){
  // Do not confirm a single sender if any late frames remain unexamined.
  uint8_t pending=0;
  if(recv(s.fd,&pending,1,MSG_PEEK|MSG_DONTWAIT)>=0||(errno!=EAGAIN&&errno!=EWOULDBLOCK)){
   s.finish(Uncertain);return true;
  }
 }
 if(now>=s.inspectAt||now<s.start||now-s.start>=Window){
  s.inspectAt=now+500;
  changed=s.tick(inspect(),now)||changed;
  if(s.stage!=Listening)return true;
 }
 if(now<s.next)return changed;
 s.next=now+60;
 bool known=s.candidate!=0;
 for(int n=0;n<9;n++){
  uint8_t payload[28]{};sockaddr_ll from{};socklen_t size=sizeof from;
  ssize_t got=recvfrom(s.fd,payload,sizeof payload,MSG_DONTWAIT,
                       reinterpret_cast<sockaddr*>(&from),&size);
  if(got<0){
   if(errno==EINTR||errno==EAGAIN||errno==EWOULDBLOCK)break;
   s.finish(Uncertain);return true;
  }
  if(n==8){s.finish(Uncertain);return true;}
  if(size>=offsetof(sockaddr_ll,sll_addr)+6)s.notice(from,payload,size_t(got));
  if(s.stage!=Listening)return true;
 }
 changed=changed||known!=(s.candidate!=0);
#else
 changed=s.tick(s.line,now);
#endif
 return changed;
}
inline void tap(int x,int y){
 if(session.stage==Found&&session.candidate&&x>=10&&x<205&&y>=254&&y<311){
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
  auto live=inspect();
  if(!live.online||live.shared||!live.checked||live.self(session.candidate)){
   session.finish(Changed);return;
  }
#endif
  char addr[16];ipscan::textIP(session.candidate,addr);
  m.set(CAMERA);strcpy(device::preset,addr);return;
 }
 bool backKey=(x>=0&&x<123&&y>=0&&y<54);
 if(backKey||(x>=10&&x<205&&y>=254&&y<311)){
  // fileChange commits a completed observation before it clears the session.
  m.set(fromPage);return;
 }
 if(x<215||x>=470||y<254||y>=311)return;
 if(session.stage==Confirm)begin();
 else close(); // A retry must be confirmed again.
}
inline void draw(){
 back("IP camera nối thẳng",false);
 auto&s=session;const char *title="",*one="",*two="",*three="";
 Color tone=gold;char addr[16]{},time[20]{};
 switch(s.stage){
 case Confirm:
  title="Chỉ một camera trên dây LAN";tone=cyan;
  one="Chỉ nối riêng camera với Pi, không qua switch.";
  two="Có thể nhấn Bắt đầu trước khi cắm dây.";
  three="60 giây gồm cả thời gian chờ cắm dây.";
  break;
 case Armed:
  snprintf(time,sizeof time,"%d s",s.seconds);title=time;tone=cyan;
  one="Đang chờ dây LAN. Hãy nối trực tiếp camera.";
  two="Cấp nguồn riêng, không qua router hoặc switch.";
  three="Có tín hiệu, Pi sẽ chờ camera tự báo IP.";
  break;
 case Listening:
  snprintf(time,sizeof time,"%d s",s.seconds);title=time;tone=cyan;
  one=s.candidate?"Đã có thông báo. Đang kiểm tra thêm.":"Đang chờ camera tự báo địa chỉ…";
  two="Giữ nguyên dây LAN và nguồn camera.";
  three="Pi không đổi cấu hình mạng.";
  break;
 case Found:
  ipscan::textIP(s.candidate,addr);title=addr;tone=cyan;
  one=camerabar::badge==camerabar::Identified?"Thiết bị khớp hồ sơ camera đã lưu.":
      camerabar::badge==camerabar::VideoHint?"Có thông báo video ONVIF từ địa chỉ này.":
      "IP nghi là của camera. Chưa xác minh thiết bị.";
  two=s.candidate>>16==0xa9fe?"Địa chỉ liên kết cục bộ có thể tự đổi.":"Đối chiếu địa chỉ với hồ sơ của camera.";
  three="Pi chưa kết nối hoặc đổi địa chỉ mạng.";
  break;
 case NoCable:
  title="Không có tín hiệu LAN";
  one="Kiểm tra đầu cắm, đèn cổng và nguồn camera.";
  two="Giữ dây nối trực tiếp giữa Pi và camera.";
  three="Khi đèn LAN sáng, hãy thử lại.";
  break;
 case Other:
  title="Thiết bị khác";
  one="Hồ sơ đã lưu thuộc thiết bị khác.";
  two="Đối chiếu dây LAN và nhãn camera.";
  three="Pi chưa dùng địa chỉ này cho camera.";
  break;
 case Shared:
  title="Cổng LAN chưa tách riêng";
  one="Có địa chỉ mạng, cầu nối hoặc nhiều thiết bị.";
  two="Dùng dây riêng giữa Pi và một camera.";
  three="Với mạng qua router, xem danh sách DHCP.";
  break;
 case Silent:case NoAddress:
  title=s.stage==Silent?"Camera chưa tự báo IP":"Chưa thấy địa chỉ đã dùng";
  one="Nếu dùng DHCP, kiểm tra danh sách trên router.";
  two="Nếu dùng IP tĩnh, xem hồ sơ hoặc nhãn camera.";
  three="Có thể thử lại khi camera vừa khởi động.";
  break;
 case Denied:
  title="Chưa thể đọc thông báo LAN";
  one="Kiểm tra quyền của ứng dụng trên Pi.";
  two="Có thể đối chiếu hồ sơ hoặc nhãn camera.";
  three="Không cần đổi mạng hoặc đặt lại camera.";
  break;
 case Changed:case Uncertain:
  title="Chưa thể xác định IP";
  one="Liên kết hoặc địa chỉ chưa ổn định.";
  two="Kiểm tra dây riêng và chỉ nối một camera.";
  three="Đối chiếu hồ sơ rồi thử lại.";
  break;
 }
 card(10,66,460,170,16,panel);
 txt(240,97,s.stage==Found||active()?9:6,title,tone,0,432);
 txt(240,141,5,one,white,0,430);txt(240,173,4,two,muted,0,430);txt(240,205,4,three,muted,0,430);
 if(active())card(26,226,1+(60-s.seconds)*427/60,4,2,cyan);
 pill(10,254,195,57,s.stage==Found?"Dùng IP":"Quay lại",white,panel,5);
 pill(215,254,255,57,s.stage==Confirm?"Chỉ nối camera · Bắt đầu":active()?"Dừng":"Kiểm tra lại",
      bg,active()?gold:cyan,5);
}
}
