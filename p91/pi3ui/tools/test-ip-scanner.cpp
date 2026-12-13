// Entirely synthetic. The test build cannot reach readLinux() through refresh().
#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST)
#error "Offline tests need mocked display and disabled IPC."
#endif
#define main pi_main
#include "../main.cpp"
#undef main
#include <cassert>
bool catchField(bool,const char*){assert(false);return false;}
namespace {
using ipscan::Cache;
using ipscan::Link;
using ipscan::Peer;
constexpr uint32_t network=0xc0000200u;
static Peer record(uint32_t ip,unsigned status=NUD_REACHABLE){
 return {ip,{2,0x1A,0,0x0F,0,0xF1},status};
}
static void filtering(){
 Link l;l.self=network+10;l.mask=0xffffff00u;
 l.add(record(network+1));assert(!l.count);
 l.online=true;
 l.add(record(network));l.add(record(network+255));l.add(record(l.self));l.add(record(network+257));
 l.add(record(network+1,NUD_INCOMPLETE));l.add(record(network+1,NUD_FAILED));l.add(record(network+1,NUD_NONE));
 l.add(record(network+1,NUD_NOARP));l.add(record(network+1,NUD_REACHABLE|NUD_STALE));
 Peer p{};p.addr=network+1;p.state=NUD_REACHABLE;l.add(p);p.mac[0]=1;l.add(p);
 assert(!l.count);
 l.add(record(network+34,NUD_STALE));l.add(record(network+1));l.add(record(network+10));l.add(record(network+2,NUD_PERMANENT));
 assert(l.count==3&&l.rows[0].recent()&&l.rows[1].fixed()&&!l.rows[2].recent());
 l.add(record(network+1,NUD_DELAY));assert(l.count==3&&!l.rows[0].recent());
 l.add(record(network+1,NUD_PROBE));assert(l.rows[0].state==NUD_PROBE);
 char addr[16],mac[18];ipscan::textIP(l.rows[0].addr,addr);ipscan::textMAC(l.rows[0],mac);
 assert(!strcmp(addr,"192.0.2.1")&&!strcmp(mac,"02:1A:00:0F:00:F1"));
 l=Link{};l.online=true;l.self=network+8;l.mask=0xfffffffeu;
 l.add(record(network+9));assert(l.count==1);
 l.mask=0xffff0000u;
 for(int i=0;i<400;i++)l.add(record(network+i));
 assert(l.count==ipscan::Max&&l.limited);
 for(int i=1;i<l.count;i++)assert(l.rows[i-1].addr<l.rows[i].addr);
}
static void routes(){
 Cache c;
 sockaddr_ll ll{};ll.sll_family=AF_PACKET;ll.sll_ifindex=7;
 sockaddr_in addr{},mask{};addr.sin_family=mask.sin_family=AF_INET;addr.sin_addr.s_addr=htonl(network+9);mask.sin_addr.s_addr=htonl(0xffffff00u);
 ifaddrs a{},b{};char eth[]="eth0";
 a.ifa_name=b.ifa_name=eth;a.ifa_flags=b.ifa_flags=IFF_RUNNING|IFF_UP;
 a.ifa_addr=reinterpret_cast<sockaddr*>(&ll);a.ifa_next=&b;
 b.ifa_addr=reinterpret_cast<sockaddr*>(&addr);b.ifa_netmask=reinterpret_cast<sockaddr*>(&mask);
 c.interfaces(&a);Link&l=c.links[0];
 assert(l.online&&l.idx==7&&l.self==network+9&&l.mask==0xffffff00u&&!c.links[1].self);
 assert(c.find("wlan0")==c.links+1&&!c.find("eth1")&&!c.find("tun0")&&!c.find(nullptr));
 c.routeLine("eth0 00000000 010200C0 0001 0 0 4 00000000");
 c.routeLine("eth0 00000000 010200C0 0203 0 0 4 00000000");
 c.routeLine("eth0 00000000 010200C0 0003 0 0 4 00FFFFFF");
 c.routeLine("eth0 00000000 010300C0 0003 0 0 4 00000000");
 c.routeLine("wlan0 00000000 010200C0 0003 0 0 4 00000000");
 c.routeLine("ppp0 00000000 010200C0 0003 0 0 4 00000000");
 char net[20];ipscan::cidr(l,net);assert(!strcmp(net,"192.0.2.0/24"));
 ipscan::cidr(c.links[1],net);assert(!strcmp(net,"–"));
 Link single{};single.self=0xc0000209u;single.mask=0xffffffffu;
 ipscan::cidr(single,net);assert(!strcmp(net,"192.0.2.9/32"));
 single.mask=0xfffff000u;ipscan::cidr(single,net);assert(!strcmp(net,"192.0.0.0/20"));
 assert(!l.gateway);
 c.routeLine("eth0 00000000 030200C0 0003 0 0 200 00000000 0 0 0");
 c.routeLine("eth0 00000000 010200C0 0003 0 0 10 00000000 0 0 0");
 c.routeLine("eth0 00000000 020200C0 0003 0 0 800 00000000 0 0 0");
 assert(l.gateway==network+1&&l.metric==10&&!c.links[1].gateway);
}
static void packets(){
 Cache c;Link&l=c.links[0];l.idx=7;l.online=true;l.self=network+2;l.mask=0xffffff00;
 struct Packet{
  nlmsghdr head;ndmsg peer;rtattr ip;uint32_t addr;rtattr mac;unsigned char bytes[8];
 } data{};
 data.head.nlmsg_type=RTM_NEWNEIGH;data.head.nlmsg_seq=1;data.head.nlmsg_len=sizeof data;
 data.peer.ndm_family=AF_INET;data.peer.ndm_ifindex=7;data.peer.ndm_type=RTN_UNICAST;data.peer.ndm_state=NUD_STALE;
 data.ip={8,NDA_DST};data.addr=htonl(network+23);data.mac={10,NDA_LLADDR};data.bytes[0]=2;data.bytes[5]=1;
 auto pkt=reinterpret_cast<const unsigned char*>(&data);
 for(size_t n=1;n<sizeof data;n++)assert(c.packet(pkt,n)==-1);
 data.head.nlmsg_flags=NLM_F_DUMP_INTR;assert(c.packet(pkt,sizeof data)==-1);
 data.head.nlmsg_flags=0;data.head.nlmsg_seq=21;assert(c.packet(pkt,sizeof data)==-1);
 data.head.nlmsg_seq=1;data.peer.ndm_ifindex=5;c.packet(pkt,sizeof data);
 data.peer.ndm_ifindex=7;data.peer.ndm_family=AF_INET6;c.packet(pkt,sizeof data);
 data.peer.ndm_family=AF_INET;data.peer.ndm_flags=NTF_PROXY;c.packet(pkt,sizeof data);
 data.peer.ndm_flags=0;data.mac.rta_len=16;c.packet(pkt,sizeof data);
 data.mac.rta_len=0;c.packet(pkt,sizeof data);assert(!l.count);
 data.mac.rta_len=10;assert(!c.packet(pkt,sizeof data)&&l.count==1&&l.rows[0].addr==network+23);
 assert(!l.rows[0].recent()&&l.rows[0].mac[5]==1);
 data.peer.ndm_state=NUD_REACHABLE;assert(!c.packet(pkt,sizeof data)&&l.count==1&&l.rows[0].recent());
 data.head.nlmsg_type=NLMSG_DONE;data.head.nlmsg_len=sizeof(nlmsghdr);assert(c.packet(pkt,data.head.nlmsg_len)==1);
 data.head.nlmsg_type=NLMSG_ERROR;assert(c.packet(pkt,data.head.nlmsg_len)==-1);
}
static void announcements(){
 Cache c;auto&l=c.links[0];l.self=network+3;l.mask=0xffffff00;l.online=true;l.idx=2;
 l.gateway=network+1;l.add(record(network+1));
 auto&w=c.links[1];w.self=0xc633640au;w.mask=0xffffff00;w.online=true;w.idx=3;
 assert(l.count==1&&w.count==0);
 ipscan::Browser br{};
 auto feed=[&](const char*s){for(;*s;s++)br.line(*s,c);br.line('\n',c);};
 feed("+;eth0;IPv4;Fake;_ipp._tcp;local");
 feed("=;eth0;IPv4;X;_ipp._tcp;local;Self.local;192.0.2.3;631;");
 feed("=;eth0;IPv6;X;_ipp._tcp;local;Unknown.local;192.0.2.6;631;");
 feed("=;wlan0;IPv4;X;_ipp._tcp;local;Guest.local;192.0.2.9;631;");
 feed("=;eth0;IPv4;X;_ipp._tcp;other;Wrong.local;192.0.2.9;631;");
 feed("=;eth0;IPv4;X;_ipp._tcp;local;Bad.local;192.0.2.255;631;");
 feed("=;eth0;IPv4;X;_ipp._tcp;local;Bad.local;192.0.3.18;631;");
 assert(!br.pending.count);
 feed("=;eth0;IPv4;A;_ipp._tcp;local;laser.local;192.0.2.77;631;never-keep");
 feed("=;eth0;IPv4;A;_ipps._tcp;local;laser.local.;192.0.2.77;443;");
 feed("=;wlan0;IPv4;Wi;_airplay._tcp;local;screen.local;198.51.100.2;1234;");
 feed("=;eth0;IPv4;B;_custom._tcp;local;?bad!.local;192.0.2.45;7;");
 assert(br.pending.count==3);
 for(int i=0;i<5000;i++)br.line('x',c);
 feed("=;eth0;IPv4;C;_ipp._tcp;local;wrong.local;192.0.2.9;631;");
 assert(br.pending.count==3);
 br.shown=br.pending;br.shown.merge(c);
 assert(l.count==3&&l.rows[1].addr==network+45&&l.rows[2].addr==network+77&&!l.rows[2].state);
 assert(!strcmp(br.info(0,l.rows[2])->name,"laser")&&!strcmp(br.info(0,l.rows[2])->kind,"Máy in"));
 assert(!*br.info(0,l.rows[1])->name&&w.count==1);
 l.add(record(network+77));br.shown.merge(c);
 assert(l.count==3&&l.rows[2].recent()&&l.rows[2].mac[1]==0x1A);
 br.leases.lease("1700000000 02:00:00:00:00:01 192.0.2.33 expired *",c,0,1700000000);
 br.leases.lease("1700000100 01:00:00:00:00:01 192.0.2.33 multicast *",c,0,1700000000);
 br.leases.lease("1700000100 02:00:00:00:00:01 192.0.2.33 mismatch *",c,1,1700000000);
 assert(!br.leases.count);
 br.leases.lease("1700000100 02:00:00:00:00:01 192.0.2.33 desk *",c,0,1700000000);
 br.leases.merge(c);assert(l.count==4&&l.rows[1].addr==network+33&&!l.rows[1].state);
 br.identity.set(c);assert(br.identity.matches(c));l.gateway=0;assert(!br.identity.matches(c));
 br.clear();assert(!br.shown.count&&!br.leases.count);
 ipscan::browser.shown=ipscan::Batch{};ipscan::browser.shown.add({network+45,0,ipscan::Announced,"laser","Máy in"});
 illustrationOnly=false;m.set(IPSCAN);ipscan::state.cache=c;ipscan::state.tab=0;
 ipscan::state.select(l.rows[2]);assert(!ipscan::state.selected.state);
 assert(!ipscan::choice()&&!ipscan::state.details.known&&!*ipscan::state.details.name);
 render();ipscan::state.select(Peer{});render();m.set(HOME);assert(!ipscan::browser.shown.count);
 using namespace uplink;
 assert(parse("N1 15000 eth0 prefer_lan\n",16000)==Wire);
 assert(parse("N1 15000 wlan0 fallback\n",16000)==Wireless);
 assert(parse("N1 15000 none wait\n",16000)==Offline);
 assert(parse("N1 15000 other vpn\n",16000)==Other);
 assert(parse("N1 15000 eth0 prefer_lan\n",35000)==NoData);
 assert(parse("N1 15000 eth0 prefer_lan\n",14500)==NoData);
 assert(parse("N1 15000 wlan0 bad extra\n",16000)==NoData);
}

static Touch finger;
static void tap(int x,int y){
 for(int i=0;i<4;i++)finger.sample(1,x,y);
 for(int i=0;i<4;i++)finger.sample(0);
 render();
}
static void screen(){
 illustrationOnly=true;m=Model{};m.set(MENU);
 for(int i=0;i<4;i++)finger.sample(0);
 tap(324,26);assert(m.page==IPSCAN);
 auto&s=ipscan::state;assert(s.tab==0&&s.page==0&&s.pages()==2);
 tap(40,287);assert(s.page==0);tap(385,290);assert(s.page==1);tap(385,290);assert(s.page==1);
 tap(134,153);assert(s.selected.addr==network+82&&s.details.known&&!strcmp(s.details.vendor,"Canon"));tap(33,27);assert(!s.selected.addr&&s.page==1);
 tap(225,75);assert(s.tab==1&&!s.page&&s.pages()==1);
 tap(165,245);assert(s.selected.addr==0xc633642e);
 assert(!ipscan::poll(s.next-1)&&ipscan::poll(s.next)&&s.selected.addr==0xc633642e);
 s.link().rows[2].mac[1]^=1;s.constrain();assert(!s.selected.addr&&!s.details.known&&!*s.details.services);
 m.asleep=true;assert(!ipscan::poll(s.next));m.asleep=false;
 m.now+=132;tap(376,73);assert(s.next==m.now+ipscan::Interval&&s.tab==1);
 tap(41,78);assert(!s.tab);tap(42,26);assert(m.page==MENU&&!s.link().count);
 m.set(UTILITIES);tap(318,30);assert(m.page==IPSCAN);tap(31,22);assert(m.page==UTILITIES);
 m.set(IPSCAN);
 for(int i=0;i<13;i++){
  ipscan::demo(i);render();
  if(i==4){assert(!s.link().count);tap(170,162);assert(!s.selected.addr);continue;}
  if(i==3||i>=5){
   int row=i==3?0:(i-4)%3;
   assert(s.tab==(i>=10)&&s.selected.addr==s.link().rows[s.page*3+row].addr);
   assert(s.details.known==(i!=9));
   if(i==5)assert(strstr(s.details.services,"3389")&&strstr(s.details.os,"Windows"));
   if(i==9)assert(!*s.details.name&&!*s.details.services&&!*s.details.vendor);
   if(i==12)assert(!strcmp(s.details.vendor,"Dahua"));
   tap(130,290);assert(!s.selected.addr&&!s.details.known);
  }
 }
 tap(446,28);assert(m.page==HOME&&s.cache.links[1].count==0);
 illustrationOnly=false;m.set(IPSCAN);render();assert(s.cache.unavailable&&s.link().count==0);
 ipscan::demo(0);assert(!s.link().count);
}
static void beacons(){
 Cache c{};c.example();ipscan::Beacons b{};b.start(c);
 assert(b.fd<0&&!b.available[0]&&!b.available[1]);
 constexpr auto group=ipscan::Beacons::Group;
 constexpr uint32_t src=network+40;
 const char msg[]="NOTIFY * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
  "NT: urn:schemas-upnp-org:device:Printer:1\r\nNTS: ssdp:alive\r\n"
  "USN: uuid:local::urn:schemas-upnp-org:device:Printer:1\r\n"
  "LOCATION: http://invalid.example/private\r\nCache-control: max-age = 2\r\n\r\n";
 auto add=[&](int index,uint32_t dest,uint32_t ip){return b.observe(c,100,index,dest,ip,msg,sizeof msg-1);};
 assert(!add(2,group,src));
 b.available[0]=b.available[1]=true;
 assert(!add(3,group,src)&&!add(2,group+1,src)&&!add(0,group,src));
 assert(!add(2,group,c.links[0].self)&&!add(2,group,network+255)&&!add(2,group,network+300));
 assert(!b.observe(c,0,2,group,src,msg,4097)&&!b.observe(c,0,2,group,src,msg,sizeof msg-2));
 char bad[sizeof msg];memcpy(bad,msg,sizeof msg);bad[0]='X';
 assert(!b.observe(c,0,2,group,src,bad,sizeof bad-1));
 bad[0]='N';bad[20]=0;assert(!b.observe(c,0,2,group,src,bad,sizeof bad-1));
 assert(add(2,group,src)&&!add(2,group,src)&&b.entries.count==1);
 auto*r=b.entries.lookup(0,src);
 assert(r&&r->source==ipscan::Beacon&&!strcmp(r->kind,"Máy in")&&!*r->name&&!r->mac[0]);
 const char bye[]="NOTIFY * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
  "NT: uuid:local\r\nNTS: ssdp:byebye\r\nUSN: uuid:local\r\n\r\n";
 assert(!b.observe(c,200,3,group,src,bye,sizeof bye-1));
 assert(add(2,group,src+1)&&b.observe(c,200,2,group,src,bye,sizeof bye-1));
 assert(!b.entries.lookup(0,src)&&b.entries.lookup(0,src+1));
 b.stop();assert(!b.pump(c,2099)&&b.pump(c,2100)&&!b.entries.count);
 assert(add(3,group,0xc6336433u)&&b.entries.lookup(1,0xc6336433u));
 b.clear();assert(!b.available[0]&&!b.available[1]&&!b.entries.count&&b.fd<0);
}

static void session84(){
 Cache c{};c.example();ipscan::Browser b{};b.sync(c,100,false);
 assert(b.active&&b.remaining(100)==60&&b.remaining(60099)==1);
 char one[]="=;eth0;IPv4;A;_ipp._tcp;local;laser.local;192.0.2.45;631;hidden";
 char two[]="=;eth0;IPv4;A;_smb._tcp;local;laser.local;192.0.2.45;445;hidden";
 char bad[]="=;eth0;IPv4;A;_ssh._tcp;local;laser.local;192.0.2.45;66000;hidden";
 char*items[]={one,two,bad};for(char*x:items)b.pending.avahi(x,c);
 b.finish(12000,"timeout");assert(b.failed&&b.shown.count==1);
 auto*n=b.shown.lookup(0,network+45);assert(n);
 char sign[128];n->services(sign);assert(!strcmp(sign,"IPP 631, SMB 445"));
 b.pending.count=0;b.finish(20000,"ok");assert(!b.failed&&b.shown.count==1);
 b.leases.lease("1700000100 02:00:00:00:00:01 192.0.2.45 desk *",c,0,1700000000);
 b.leases.merge(c);b.shown.merge(c);bool got=false;
 for(auto&row:c.links[0].rows)if(row.addr==network+45){assert(row.mac[5]==1);got=true;}
 assert(got&&b.pump(c,60100)&&!b.active&&!b.busy());
 b.sync(c,80000);assert(!b.active&&b.shown.count==1);
 b.begin(82000);assert(b.active&&!b.shown.count);b.clear();
 illustrationOnly=false;m.set(IPSCAN);
 ipscan::tap(210,290);assert(ipscan::state.sources);render();ipscan::tap(44,30);
 assert(!ipscan::state.sources);m.set(HOME);
}
}
int main(){session84();beacons();filtering();routes();packets();screen();announcements();puts("PASS ARP + DNS-SD + DHCP, only gateway, trusted identity, route badges, IP cache, CIDR, inventory, interface and routing filters, malformed data, pagination, selection, refresh, sleep, menu and 13 demo states");}
