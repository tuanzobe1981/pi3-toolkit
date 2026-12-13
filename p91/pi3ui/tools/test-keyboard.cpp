#if !defined(PI3UI_TEST_KEYS) || !defined(PI3UI_FAKE_SPI)
#error Use the fake transport and fake display for these tests.
#endif
#define main app_main
#include "../main.cpp"
#undef main
#include <assert.h>
static char envelope[110]{};
static int joins=0,scans=0,releases=0;
static bool canSend=true;
bool mockPacket(const char*buf,size_t n){
 if(!canSend)return false;
 if(n==4&&!memcmp(buf,"scan",4)){++scans;return true;}
 if(n==7&&!memcmp(buf,"release",7)){++releases;return true;}
 if(n==4&&!memcmp(buf,"hold",4))return true;
 assert(n>=6&&n<=102);
 assert(!memcmp(buf,"join\n",5)||!memcmp(buf,"open\n",5));
 ++joins;memcpy(envelope,buf,n);envelope[n]=0;return true;
}
static void push(int i){
 KeyRect k=keyBox(i);int x=k.x+k.w/2,y=k.y+k.h/2;
 assert(hit(x,y)==Hit(KEY_FIRST+i));act(hit(x,y),x);
}
static bool cleanField(){
 for(char c:entry.field)if(c)return false;
 return !entry.length&&!entry.revealUntil;
}
int main(int argc,char**argv){
 assert(argc==2);assert(!mkdir(argv[1],0700));
 entry.root=argv[1];entry.enabled=true;startArt();m.set(WIFI);
 strcpy(wifiState.state,"online");
 strcpy(wifiState.state,"ap");wifiState.n=0;render();
 assert(hit(272,280)==LOCAL_WIFI&&hit(410,280)==STOP_AP);
 wifiState.n=41;render();assert(hit(272,280)==LOCAL_WIFI&&hit(410,280)==STOP_AP);
 strcpy(wifiState.state,"online");wifiState.n=0;
 entry.diagnostic=true;assert(hit(32,270)==NONE);act(LOCAL_WIFI,10);
 assert(m.page==WIFI&&!scans);entry.diagnostic=false;
 char p[256];assert(entry.path(p,sizeof p,"networks"));
 auto writeList=[&](const char*body){FILE*f=fopen(p,"w");assert(f);fputs(body,f);assert(!fclose(f));};
 writeList("ready\nOld\n");act(LOCAL_WIFI,30);assert(m.page==NETLIST&&scans==1);
 assert(!entry.readScan(1));usleep(20000);
 writeList("ready\nNhà bếp\nPhòng 2\nTest\nPhòng khách\n\n");
 assert(entry.readScan(33)&&entry.count==4&&entry.pages()==2);
 assert(hit(438,280)==NET_NEXT);act(NET_NEXT,435);assert(hit(41,158)==NONE);
 act(NET_0,41);assert(m.page==KEYPAD&&!strcmp(entry.ssid,"Phòng khách"));
 for(int i=0;i<33;i++){
  KeyRect k=keyBox(i);assert(k.x>=0&&k.y>=0&&k.x+k.w<=480&&k.y+k.h<=320);
  for(int x=k.x;x<k.x+k.w;++x)for(int y=k.y;y<k.y+k.h;++y)assert(keyAt(x,y)==i);
 }
 bool reached[127]={};reached[' ']=true;
 for(int mode=0;mode<4;++mode){
   entry.clean();if(mode==1)push(29);if(mode==2)push(30);
   for(int i=0;i<28;++i)if(i!=20){
    if(mode==3)push(20);
    push(i);assert(entry.length==1);
    int c=(unsigned char)entry.field[0];assert(c>=32&&c<=126);
    reached[c]=true;assert(!entry.caps);push(28);assert(cleanField());
   }
 }
 for(int i=32;i<=126;++i)assert(reached[i]);
 entry.clean();push(31);push(20);push(0);push(1);push(29);push(0);push(1);push(30);push(7);
 assert(entry.length==6&&!strcmp(entry.field," Qw12\\"));
 push(32);assert(m.page==KEYPAD&&entry.warning&&!joins);
 push(31);push(31);assert(entry.valid());act(REVEAL,0);assert(entry.revealUntil==m.now+4000);
 render();static Color shown[W*H];memcpy(shown,pixels,sizeof shown);
 m.tick(m.now+4000);render();assert(memcmp(shown,pixels,sizeof shown));
 push(32);assert(m.page==VERIFY_WIFI&&!entry.revealUntil&&!joins);act(EDIT_WIFI,0);
 assert(m.page==KEYPAD&&entry.length==8);push(32);act(JOIN_WIFI,0);
 assert(m.page==WIFI&&joins==1&&releases==1&&entry.submitted);
 assert(!strcmp(envelope,"join\nPhòng khách\n Qw12\\  ")&&cleanField()&&!entry.ssid[0]);
 entry.submitted=false;act(LOCAL_WIFI,0);act(NAME_ENTRY,0);push(32);assert(entry.warning);
 for(int i=0;i<33;i++)push(0);
 assert(entry.length==32&&entry.warning);push(32);
 assert(!entry.naming&&cleanField());push(32);assert(joins==1&&m.page==VERIFY_WIFI);
 act(JOIN_WIFI,0);assert(joins==2&&!strncmp(envelope,"open\n",5)&&strlen(envelope)==37);
 entry.submitted=false;act(LOCAL_WIFI,0);act(NAME_ENTRY,0);
 push(1);push(32);for(int n=0;n<64;n++)entry.append('a');
 assert(entry.valid());entry.append('c');assert(entry.warning&&entry.length==64);
 push(28);push(0);push(32);assert(entry.warning&&m.page==KEYPAD&&!entry.valid());
 push(28);assert(entry.valid());act(BACK,0);assert(m.page==NETLIST&&cleanField());
 assert(entry.readScan(entry.scanUntil)&&entry.scanError);
 act(NAME_ENTRY,0);push(2);push(32);push(3);act(REVEAL,0);
 m.tick(m.now+89999);assert(!m.asleep&&m.page==KEYPAD&&entry.length==1);
 m.tick(m.now+1);assert(!m.asleep&&m.page==WIFI&&cleanField()&&joins==2);
 m.tick(m.now+300000);assert(!m.asleep&&m.page==WIFI);
 canSend=false;act(LOCAL_WIFI,0);assert(entry.scanError);
 act(NAME_ENTRY,0);push(3);push(32);for(int i=0;i<9;i++)push(5);
 push(32);act(JOIN_WIFI,0);assert(requestFailed&&cleanField()&&!entry.submitted);
 puts("PASS 33 key zones, 95 printable ASCII characters, UTF-8 scan and pages, manual SSID, 4 s reveal, WPA and open confirmation, erase, timeout, diagnostics and IPC errors (mock)");
}
