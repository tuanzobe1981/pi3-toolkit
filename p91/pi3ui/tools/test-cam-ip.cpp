#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST) || !defined(PI3_AI_TEST)
#error "Only synthetic input, display and service."
#endif
#ifdef NDEBUG
#undef NDEBUG
#endif
#define main pi_main
#include "../main.cpp"
#undef main
#include <cassert>
#include <initializer_list>
bool catchField(bool,const char*){assert(false);return false;}
namespace {
using namespace camip;
constexpr Ms time0=(Ms(1)<<35)+12;
constexpr uint32_t sampleIP=0xc0a85b27u;
static Cable wire(){
 Cable c{};c.checked=c.online=true;c.index=2;c.local[0]=2;c.local[5]=1;
 c.own[c.count++]=0x0a000032u;return c;
}
// In-memory ARP fixture only. Nothing here opens a socket.
struct Announcement {
 sockaddr_ll origin{};
 uint8_t payload[28]{0,1,8,0,6,4,0,1,2,0,0,0,0,8};
 Announcement(uint32_t ip=sampleIP){
  origin.sll_family=AF_PACKET;origin.sll_ifindex=2;origin.sll_halen=6;
  origin.sll_hatype=1;origin.sll_pkttype=PACKET_BROADCAST;origin.sll_protocol=htons(0x0806);
  memcpy(origin.sll_addr,payload+8,6);ip=htonl(ip);
  memcpy(payload+14,&ip,4);memcpy(payload+24,&ip,4);
 }
 void observe(Session&s)const{s.notice(origin,payload,sizeof payload);}
};
void guards(){
 Session s{};auto c=wire();
 c.online=false;s.begin(c,time0);assert(s.stage==NoCable);
 c=wire();c.checked=false;s.begin(c,time0);assert(s.stage==Uncertain);
 c=wire();c.shared=true;s.begin(c,time0);assert(s.stage==Shared);
 c=wire();assert(c.route("wlan0 00000000 010200C0 0003")&&!c.shared);
 assert(c.route("eth0 00000000 010200C0 0003")&&c.shared);
 c=wire();assert(c.route("eth0 000200C0 00000000 0001")&&c.shared);
 assert(!c.route("bad"));
 c=wire();
 assert(c.route6("fe800000000000000000000000000000 40 00000000000000000000000000000000 00 "
                 "00000000000000000000000000000000 00000100 00000001 00000000 00000001 eth0")&&!c.shared);
 assert(c.route6("00000000000000000000000000000000 00 00000000000000000000000000000000 00 "
                 "fe800000000000000000000000000001 00000100 00000001 00000000 00000003 eth0")&&c.shared);
 c=wire();assert(c.neighbor("192.168.1.1 0x1 0x2 02:00:00:00:00:08 * eth0"));
 assert(c.neighbor("192.168.1.2 0x1 0x2 02:00:00:00:00:09 * wlan0")&&!c.shared);
 s.begin(c,time0);assert(!s.candidate&&s.stage==Listening);
 assert(c.neighbor("192.168.1.3 0x1 0x2 02:00:00:00:00:09 * eth0")&&c.shared);
 assert(s.tick(c,time0+1000)&&s.stage==Shared);
 assert(!c.neighbor("unexpected"));
 puts("PASS direct camera requires isolated eth0, no gateway, active route, bridge or second LAN peer");
}
void announcements(){
 Session s{};Cable c=wire();s.begin(c,time0);
 Announcement a;
 for(size_t n=0;n<28;n++)s.notice(a.origin,a.payload,n);
 assert(!s.candidate&&s.stage==Listening);
 for(auto type:{PACKET_OUTGOING,PACKET_HOST,PACKET_MULTICAST,PACKET_OTHERHOST}){
  Announcement f;f.origin.sll_pkttype=type;f.observe(s);
 }
 {Announcement f;f.origin.sll_ifindex=3;f.observe(s);}
 {Announcement f;f.origin.sll_protocol=htons(0x0800);f.observe(s);}
 {Announcement f;f.origin.sll_halen=4;f.observe(s);}
 {Announcement f;f.origin.sll_addr[5]=f.payload[13]=1;f.observe(s);}
 {Announcement f;f.payload[13]=7;f.observe(s);}
 {Announcement f;f.payload[7]=4;f.observe(s);}
 {Announcement f;f.payload[24]=10;f.observe(s);}
 assert(!s.candidate&&s.stage==Listening);
 a.observe(s);a.observe(s);
 assert(s.stage==Listening&&s.candidate==sampleIP&&s.seconds==60);
 for(int i=0;i<60;i++){
  s.tick(c,time0+i*1000+999);
  assert(s.stage==Listening&&s.seconds==60-i);
 }
 assert(s.tick(c,time0+60000)&&s.stage==Found&&s.candidate==sampleIP);
 assert(!memcmp(s.candidateMac,a.origin.sll_addr,6));
 assert(!s.tick(c,time0+66000)&&s.fd<0);
 for(uint32_t ip:{0xc0a85b27u,0xac10000au,0xac1ffffeu,0x0a020133u,0xa9fe0101u,0xa9fefeffu}){
  Announcement next(ip);next.payload[7]=2;
  s.begin(c,time0);next.observe(s);s.tick(c,time0+60000);assert(s.stage==Found&&s.candidate==ip);
 }
 for(uint32_t ip:{0x7f000001u,0x08080808u,0xe0000001u,0xa9fe0001u,0xa9feff01u,c.own[0]}){
  s.begin(c,time0);Announcement next(ip);next.observe(s);assert(s.stage==Changed&&!s.candidate);
 }
 puts("PASS camera private and link-local announcements, own IP, hardware identity, foreign packet rejection and full 60 seconds");
}
void armBeforePlug(){
 Session s;auto online=wire();Cable down{};Announcement a;
 s.arm(down,time0);assert(s.stage==Armed&&s.fd<0&&s.seconds==60);
 a.observe(s);assert(!s.candidate&&!validMac(s.candidateMac));
 assert(!s.tick(down,time0+999)&&s.stage==Armed);
 assert(s.tick(down,time0+15000)&&s.seconds==45&&s.stage==Armed);
 assert(s.tick(online,time0+20000)&&s.stage==Listening&&s.seconds==40&&s.start==time0);
 a.observe(s);assert(s.candidate==sampleIP&&!memcmp(s.candidateMac,a.origin.sll_addr,6));
 s.tick(online,time0+59999);assert(s.stage==Listening&&s.seconds==1);
 assert(s.tick(online,time0+60000)&&s.stage==Found&&!memcmp(s.candidateMac,a.origin.sll_addr,6));
 s.arm(down,time0);assert(!s.candidate&&!validMac(s.candidateMac));
 s.tick(online,time0+60000);assert(s.stage==NoCable&&s.seconds==0&&s.fd<0);
 s.arm(down,time0);s.tick(down,time0+60000);assert(s.stage==NoCable);
 s.arm(down,time0);s.tick(online,time0+1);a.observe(s);s.tick(down,time0+250);
 assert(s.stage==NoCable&&!s.candidate&&!validMac(s.candidateMac));
 s.arm(online,time0);assert(s.stage==Listening);a.observe(s);
 Announcement second;second.origin.sll_addr[5]=second.payload[13]=7;second.observe(s);
 assert(s.stage==Shared&&!validMac(s.candidateMac));
 online.shared=true;s.arm(down,time0);s.tick(online,time0+50);
 assert(s.stage==Shared&&s.fd<0&&!s.candidate);
 puts("PASS pre-insertion wait, original deadline, route checks, unplug and volatile MAC cleanup");
}
void failures(){
 Session s;auto c=wire();
 s.begin(c,time0);s.tick(c,time0+60000);assert(s.stage==Silent);
 s.begin(c,time0);Announcement probe;memset(probe.payload+14,0,4);probe.observe(s);
 s.tick(c,time0+60000);assert(s.stage==NoAddress&&!s.candidate);
 s.begin(c,time0);Announcement a;a.observe(s);
 Announcement b;b.payload[13]=b.origin.sll_addr[5]=9;b.observe(s);assert(s.stage==Shared&&!s.candidate);
 s.begin(c,time0);a.observe(s);Announcement changed(sampleIP+1);changed.observe(s);
 assert(s.stage==Changed&&!s.candidate);
 s.begin(c,time0);a.observe(s);c.online=false;s.tick(c,time0+1001);assert(s.stage==NoCable&&!s.candidate);
 c=wire();s.begin(c,time0);a.observe(s);c.index++;s.tick(c,time0+1100);assert(s.stage==Changed);
 c=wire();s.begin(c,time0);a.observe(s);c.shared=true;s.tick(c,time0+60000);assert(s.stage==Shared&&!s.candidate);
 c=wire();s.begin(c,time0);s.tick(c,time0-1);assert(s.stage==Changed);
 puts("PASS camera silent device, DHCP probe, ambiguous cable, changing IP, link replacement, unplug, route added at deadline");
}
void ordinaryRequests(){
 Session s;auto c=wire();
 for(uint32_t ip:{sampleIP,0x0a010207u}){
  Announcement req(ip);req.payload[27]=1;
  s.begin(c,time0);req.observe(s);assert(!s.candidate);
  req.observe(s);s.tick(c,time0+Window);
  assert(s.stage==Found&&s.candidate==ip);
  s.begin(c,time0);req.observe(s);s.tick(c,time0+Window);
  assert(s.stage==Silent&&!s.candidate);
 }
 Announcement a(sampleIP),b(sampleIP+1);a.payload[27]=b.payload[27]=1;
 s.begin(c,time0);a.observe(s);b.observe(s);assert(s.stage==Changed&&!s.candidate);
 s.begin(c,time0);a.observe(s);b.origin.sll_addr[5]=b.payload[13]=9;b.observe(s);
 assert(s.stage==Shared&&!s.candidate);
 m.set(CAMERA);cameraHomeTap(350,27);session.begin(c,time0);
 a.observe(session);a.observe(session);session.tick(c,time0+Window);
 camip::tap(240,97);assert(m.page==CAMERA&&!strcmp(device::preset,"192.168.91.39"));
 camerabar::lost(time0+Window+10);assert(!*device::preset);m.set(HOME);
 puts("PASS repeated sender, replacement, conflict, IP selection and unplug");
}
void badgeSession(){
 m.set(HOME);plug::attached=true;plug::begin(plug::Route::Wire,time0);
 camerabar::attach(time0);session.begin(wire(),time0);
 Announcement a;a.observe(session);
 camerabar::step(time0+59999);assert(camerabar::badge==camerabar::Checking);
 camerabar::step(time0+60000);camerabar::complete({});
 assert(camerabar::badge==camerabar::UnknownIP&&camerabar::address==sampleIP);
 assert(plug::finishScan(time0+60000,false,{})&&m.page==HOME);
 act(CAM_BADGE,220);assert(m.page==CAMIP&&session.stage==Found);
 camip::tap(38,18);assert(m.page==HOME&&camerabar::badge==camerabar::UnknownIP);
 plug::cableDown(time0+60300);assert(!plug::attached&&!camerabar::address);
 m.set(CAMERA);cameraHomeTap(350,27);assert(m.page==CAMIP);
 session.arm(Cable{},time0);session.tick(wire(),time0+20000);a.observe(session);
 camerabar::step(time0+59999);camerabar::step(time0+60000);assert(session.stage==Found);
 camip::tap(30,24);assert(m.page==CAMERA&&plug::attached&&!plug::run.running());
 m.set(HOME);assert(camerabar::badge==camerabar::UnknownIP&&camerabar::address==sampleIP);
 camerabar::lost(time0+61000);assert(!plug::attached&&!camerabar::address);
 // Model a unique video Hello received on a link with no ARP announcement.
 m.set(CAMERA);cameraHomeTap(350,27);session.begin(wire(),time0);
 camerabar::step(time0+20);camerabar::helloInput.source=sampleIP;
 camerabar::step(time0+60000);
 assert(session.stage==Found&&!validMac(session.candidateMac)&&!session.videoIP);
 assert(camerabar::badge==camerabar::VideoHint&&camerabar::address==sampleIP&&!field.watch);
 camip::tap(39,17);m.set(HOME);camerabar::lost(time0+61200);
 Session local;
 for(uint32_t ip:{0u,wire().own[0],0x08080808u}){
  local.begin(wire(),time0);local.videoIP=ip;local.tick(wire(),time0+60000);
  assert(local.stage==Silent&&!local.candidate);
 }
 local.begin(wire(),time0);local.videoIP=sampleIP;local.line.other(a.origin.sll_addr);
 local.tick(wire(),time0+60000);assert(local.stage==Silent);
 puts("PASS isolated ONVIF hint without ARP, no saved identity, local, unrelated and public address vetoes");
 puts("PASS camera badge automatic and armed sessions, detail to home, no repeated cycle and unplug");
}
void controls(){
 field.live=true;m.tick(time0);m.set(CAMERA);assert(field.camera.brand<0);
 cameraHomeTap(350,27);assert(m.page==CAMIP&&session.stage==Confirm&&hit(300,280)==APP_TAP);
 camip::tap(200,190);assert(session.stage==Confirm&&session.fd<0);
 camip::tap(300,280);assert(session.stage==Denied&&session.fd<0);
 camip::tap(300,280);assert(session.stage==Confirm);
 session.begin(wire(),time0);Announcement a;a.observe(session);
 assert(camip::poll(time0+59999)&&session.stage==Listening);
 assert(camip::poll(time0+60000)&&session.stage==Found&&session.candidate==sampleIP);
 for(auto stage:{Confirm,Armed,Listening,Found,Silent,NoAddress,NoCable,Shared,Changed,Denied,Uncertain,Other}){
  session.stage=stage;render();assist::draw();hw_show(pixels);assert(!hw_fault());
 }
 session.arm(Cable{},time0);assert(camip::active());
 camip::tap(300,280);assert(!camip::active()&&session.stage==Confirm&&session.fd<0);
 session.begin(wire(),time0);a.observe(session);
 camip::tap(300,280);assert(m.page==CAMIP&&session.stage==Confirm&&!session.candidate);
 session.begin(wire(),time0);a.observe(session);
 camip::tap(30,26);assert(m.page==CAMERA&&session.stage==Confirm&&!session.candidate);
 assert(!field.watch&&!field.directActive&&!field.camera.address[0]);
 cameraHomeTap(350,27);session.begin(wire(),time0);a.observe(session);m.set(HOME);
 assert(session.stage==Confirm&&!session.candidate&&!field.watch&&session.fd<0);
 puts("PASS TFT camera entry, confirmation required, twelve views, stop, back and close without connecting or changing settings");
}
}
int main(){
 badgeSession();
 char app[]="sim",dev[]="--spi-ili9488";char*args[]={app,dev};
 assert(hw_open(2,args)==0);guards();announcements();armBeforePlug();failures();controls();ordinaryRequests();hw_close();
}
