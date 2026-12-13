#if !defined(PI3UI_TEST_KEYS) || !defined(PI3UI_FAKE_SPI)
#error Use mock transport and display.
#endif
#define main app_main
#include "../main.cpp"
#undef main
#include <cassert>
#include <string>

static std::string packet;
static int writes=0,holds=0,releases=0;
static bool reachable=true;
bool mockPacket(const char* data,size_t n){
 std::string s(data,n);
 if(s=="hold"){++holds;return true;}
 if(s=="release"){++releases;return true;}
 if(s!="saved"){assert(s.size()==43&&s.compare(0,5,"auto ")==0);++writes;}
 packet=s;return reachable;
}
#define A "00000000-0000-4000-8000-00000000000a"
#define B "00000000-0000-4000-8000-00000000000b"
#define C "00000000-0000-4000-8000-00000000000c"
#define D "00000000-0000-4000-8000-00000000000d"
#define OTHERS B " 0 0 0  Phòng 1 \n" C " 0 0 1 Cafe\n" D " 1 0 0 Khách\n"
static const char ready[]="ready\n" A " 1 1 0 Nhà\n" OTHERS;
static void publish(const std::string& body,mode_t mode=0600){
 char file[160],temp[160];
 assert(entry.path(file,sizeof file,"saved")&&entry.path(temp,sizeof temp,"stage"));
 int fd=open(temp,O_WRONLY|O_CREAT|O_EXCL,0600);
 assert(fd>=0&&fchmod(fd,mode)==0);
 assert(write(fd,body.data(),body.size())==(ssize_t)body.size());
 assert(close(fd)==0&&rename(temp,file)==0);
}
static void reply(const std::string& body,bool error=false){
 assert(savedWifi.waiting);
 publish(body);
 assert(savedWifi.readNew(m.now)&&!savedWifi.waiting&&savedWifi.error==error);
 render();
}
static void savedButton(int x,int y,Hit expected){
 assert(hit(x,y)==expected);
 Touch t;
 for(int i=0;i<4;i++)assert(!t.sample(0));
 assert(!t.sample(1,x,y)&&!t.sample(1,x,y));
 for(int i=0;i<3;i++)assert(!t.sample(0));
 assert(t.sample(0)==(expected!=NONE));
 render();
}
int main(int argc,char** argv){
 assert(argc==2&&!mkdir(argv[1],0700));
 entry.root=argv[1];entry.enabled=true;startArt();m.set(WIFI);
 strcpy(wifiState.state,"ap");wifiState.n=41;
 savedButton(210,210,NONE);
 assert(hit(272,280)==LOCAL_WIFI&&hit(410,280)==STOP_AP&&packet.empty()&&!holds);
 assert(wifiState.is("ap")&&m.page==WIFI);
 strcpy(wifiState.state,"online");wifiState.n=0;entry.diagnostic=true;
 assert(hit(210,210)==NONE);entry.diagnostic=false;
 publish("ready\n" A " 1 0 0 Old\n");
 savedButton(210,210,SEE_SAVED);
 assert(holds==1&&packet=="saved"&&m.page==SAVED&&savedWifi.waiting);
 assert(!savedWifi.readNew(m.now)&&!savedWifi.count);
 savedButton(410,89,NONE);savedButton(420,25,NONE);
 reply(ready);
 assert(savedWifi.count==4&&savedWifi.pages()==2&&savedWifi.page==0);
 assert(savedWifi.items[0].active&&savedWifi.items[0].automatic);
 assert(!strcmp(savedWifi.items[1].name," Phòng 1 ")&&savedWifi.items[2].open);
 assert(hit(140,89)==NONE&&hit(80,280)==NONE);
 assert(hit(410,89)==SV_ROW0&&hit(410,150)==SV_ROW1&&hit(410,211)==SV_ROW2);
 savedButton(410,280,SV_NEXT);
 assert(savedWifi.page==1&&hit(410,150)==NONE&&hit(410,211)==NONE&&hit(410,280)==NONE);
 savedButton(410,89,SV_ROW0);assert(packet=="auto " D " 0");
 reply(ready);assert(savedWifi.page==1);
 savedButton(80,280,SV_PREV);assert(!savedWifi.page);
 savedButton(410,89,SV_ROW0);assert(packet=="auto " A " 0"&&savedWifi.items[0].automatic);
 savedButton(410,89,NONE);assert(writes==2&&!savedWifi.readNew(m.now));
 reply("updated\n" A " 0 1 0 Nhà\n" OTHERS);
 assert(savedWifi.updated&&!savedWifi.items[0].automatic&&savedWifi.items[0].active);
 savedButton(410,150,SV_ROW1);assert(packet=="auto " B " 1");
 reply("updated\n" B " 1 0 0  Phòng 1 \n");assert(savedWifi.items[0].automatic);
 savedButton(420,25,SV_REFRESH);assert(packet=="saved"&&!savedWifi.updated);
 reply(ready);
 savedButton(410,211,SV_ROW2);assert(savedWifi.ask==2&&hit(420,25)==NONE&&hit(410,89)==NONE);
 savedButton(100,280,SV_NO);assert(savedWifi.ask<0&&writes==3);
 savedButton(410,211,SV_ROW2);savedButton(40,25,BACK);
 assert(savedWifi.ask<0&&m.page==SAVED&&writes==3);
 savedButton(410,211,SV_ROW2);savedButton(340,280,SV_YES);
 assert(savedWifi.ask<0&&writes==4&&packet=="auto " C " 1");
 reply("updated\n" C " 1 0 1 Cafe\n");
 savedButton(410,89,SV_ROW0);assert(writes==5&&packet=="auto " C " 0");
 reply("error\n",true);
 const char* malformed[]={
  "ready\n" A " 1 1 0 Valid\n" B " 2 0 1 Bad\n",
  "ready\nF0000000-0000-4000-8000-00000000000a 1 0 0 Test\n",
  "ready\n" A " 0 0 0 \n","ready\n" A " 0 0 0 Wrong\tname\n",
  "ready\n" A " 0 0 0 123456789012345678901234567890123\n",
  "ready\n" A " 0 0 0 Missing newline"};
 for(auto s:malformed){
  savedButton(420,25,SV_REFRESH);reply(s,true);
  assert(!savedWifi.count&&hit(410,89)==NONE);
 }
 savedButton(420,25,SV_REFRESH);reply("ready\n");assert(!savedWifi.count&&hit(410,89)==NONE);
 savedButton(420,25,SV_REFRESH);reply(ready);savedButton(420,25,SV_REFRESH);
 assert(!savedWifi.readNew(savedWifi.until-1));
 assert(savedWifi.readNew(savedWifi.until)&&savedWifi.error&&hit(410,89)==NONE);
 savedButton(420,25,SV_REFRESH);publish(ready,0644);
 assert(!savedWifi.readNew(m.now)&&savedWifi.waiting);
 savedButton(40,25,BACK);assert(m.page==WIFI&&!savedWifi.waiting&&!savedWifi.count&&releases==1);
 publish(ready);assert(!savedWifi.readNew(m.now));
 strcpy(wifiState.state,"offline");savedButton(210,210,SEE_SAVED);
 assert(!savedWifi.readNew(m.now));reply(ready);
 reachable=false;savedButton(420,25,SV_REFRESH);assert(savedWifi.error&&!savedWifi.waiting);
 reachable=true;savedButton(420,25,SV_REFRESH);reply(ready);
 m.tick(m.now+90000);
 assert(!m.asleep&&m.page==WIFI&&releases==2&&!savedWifi.count&&writes==5);
 puts("OK saved Wi-Fi UI, mock transport, paging, toggles, consent, stale data, timeout and AP");
}
