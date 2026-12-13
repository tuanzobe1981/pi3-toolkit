#if !defined(PI3UI_FAKE_SPI)||!defined(PI3_FIELD_TEST)||!defined(PI3_AI_TEST)
#error "Only isolated test sockets"
#endif
#include <cassert>
#include <string>
#include <sys/socket.h>
#include <unistd.h>
#define PI3UI_STUB_GRANT_LOCAL 1
namespace phonegrant {
static std::string target;
static int result=0;
static bool refuse=false;
inline bool start(const char*id){
 if(refuse||!target.empty())return false;
 target=id;return true;
}
inline int poll(){
 int rc=result;
 if(rc){assert(!target.empty());target.clear();result=0;}
 return rc;
}
}
namespace phone {
// Only supply the sender from an isolated socketpair. Keep the real path
// verification, sendto call and received datagram intact in this test.
static int testSender=-1;
inline int socket(int family,int type,int protocol){
 assert(family==AF_UNIX&&type==(SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK)&&protocol==0);
 assert(testSender>=0);
 return dup(testSender);
}
}
#define main startDisplay
#include "../main.cpp"
#undef main
bool catchField(bool,const char*){return false;}
namespace {
int peer=-1;
void snap(const char*name){
 render();assist::draw();
 const char*dir=getenv("CONNECT_PREVIEWS");
 if(dir&&*dir)assert(ppm(dir,name));
}
std::string receive(){
 char data[48000]{};ssize_t n=recv(peer,data,sizeof data,MSG_DONTWAIT);
 assert(n>0);return std::string(data,n);
}
bool feed(const char*msg,bool local=false,bool simulateFrame=true){
 if(simulateFrame&&(!strncmp(msg,"TAP\t",4)||!strncmp(msg,"TEXT\t",5)))phone::shared.remember();
 size_t len=strlen(msg);
 assert(send(peer,msg,len,MSG_DONTWAIT|MSG_NOSIGNAL)==ssize_t(len));
 return phone::pump(local);
}
void backlight(){
 // Only an unprivileged, private datagram receiver in the test working directory.
 auto owner=getuid();assert(owner&&owner!=uid_t(-1));
 char dir[]="lamp-XXXXXX";assert(mkdtemp(dir));
 std::string file=std::string(dir)+"/control.sock";
 sockaddr_un addr{};addr.sun_family=AF_UNIX;
 assert(file.size()<sizeof addr.sun_path);strcpy(addr.sun_path,file.c_str());
 int pair[2];assert(!socketpair(AF_UNIX,SOCK_DGRAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0,pair));
 int s=pair[0];phone::testSender=pair[1];
 assert(!bind(s,(sockaddr*)&addr,sizeof addr));
 assert(!chmod(dir,0700)&&!chmod(file.c_str(),0600));
 char buf[2]{};
 for(bool on:{false,true}){
  assert(phone::sendLight(dir,owner,on));
  assert(recv(s,buf,sizeof buf,MSG_DONTWAIT)==1&&buf[0]==(on?'1':'0'));
 }
 assert(!phone::sendLight(dir,0,true)&&!phone::sendLight(dir,owner+1,true));
 assert(!chmod(dir,0750)&&!phone::sendLight(dir,owner,true)&&!chmod(dir,0700));
 assert(!chmod(file.c_str(),0660)&&!phone::sendLight(dir,owner,true)&&!chmod(file.c_str(),0600));
 std::string alias=std::string(dir)+"-link";
 assert(!symlink(dir,alias.c_str())&&!phone::sendLight(alias.c_str(),owner,true)&&!unlink(alias.c_str()));
 std::string real=std::string(dir)+"/other.sock";
 assert(!rename(file.c_str(),real.c_str())&&!symlink("other.sock",file.c_str()));
 assert(!phone::sendLight(dir,owner,true)&&!unlink(file.c_str()));
 assert(!phone::sendLight(dir,owner,true));
 assert(recv(s,buf,sizeof buf,MSG_DONTWAIT)<0&&errno==EAGAIN);
 assert(!close(s)&&!close(phone::testSender)&&!unlink(real.c_str())&&!rmdir(dir));
 phone::testSender=-1;
 puts("PASS private backlight datagrams 0/1, wrong owner, permissions, links and missing socket");
}
void display(View);
void pair(){
 using namespace phone;
 m.set(EXTRAS);m.now=1000;::snap("connect-menu");
 assert(hit(240,115)==OPEN_CONNECT);act(OPEN_CONNECT,240);
 assert(m.page==CONNECT&&panelNow==Center&&!assist::eligible());
 assert(feed("STATE\tABCDEF0123456789\t192.0.2.12\t1\t2\t1\t0\t0\t2"));
 ::snap("connect-center");
 m.now+=400;tap(70,176);assert(receive()=="ARM");
 assert(feed("PAIR\t0123456789abcdef\tGalaxy A17\t192.0.2.42\tLAN/Wi-Fi\t01234567"));
 assert(request.active()&&!locked()&&panelNow==Pair);
 assert(!feed("LIGHT\tlock\t0")&&receive()=="ACK\tlock\tdenied"&&!blank);
 display(CONNECT);
 assert(feed("TAP\tsecond\t309\t278",false,false)&&receive()=="ACK\tsecond\tok"&&!approved);
 tap(311,279);assert(!approved);
 m.now+=400;
 ::snap("connect-pair");
 display(CONNECT);assert(feed("TAP\tpair\t311\t279",false,false));assert(receive()=="ACCEPT\t0123456789abcdef\t1\t1\t1"&&approved&&receive()=="ACK\tpair\tok");
 ::snap("connect-code");
 tap(311,279);assert(approved);
 assert(feed("PAIR"));assert(!request.active()&&!locked()&&panelNow==Checking);
 assert(feed("LIST\t0123456789abcdef\tGalaxy A17\t1\t1",true)&&m.page==CONNECT);
 assert(!feed("TAP\ttest\t40\t287",true)&&receive()=="ACK\ttest\tbusy");
 assert(pump(false)&&m.page==HOME&&!locked());
 act(OPEN_CONNECT,240);
 m.now+=400;tap(362,173);assert(panelNow==Devices&&count==1);::snap("connect-list");
 m.now+=400;tap(33,91);assert(panelNow==ConfirmRevoke);
 m.now+=400;display(CONNECT);assert(feed("TAP\trevoke\t335\t274",false,false));assert(receive()=="REVOKE\t0123456789abcdef"&&panelNow==Devices&&receive()=="ACK\trevoke\tok");
 assert(feed("LIST")&&count==0);
 tap(25,23);m.now+=401;tap(333,213);assert(panelNow==Android);
 m.now+=401;tap(352,273);assert(receive()=="AOA");
 assert(feed("USB\tĐang kết nối điện thoại."));::snap("connect-usb");
 tap(35,26);m.now+=401;tap(45,220);assert(m.page==WIFI&&m.wifiFrom==CONNECT);
 act(BACK,12);assert(m.page==CONNECT&&!locked()&&panelNow==Center);
 m.now+=400;Touch t{};t.locked=false;
 t.sample(1,350,277);t.sample(1,350,277);
 assert(feed("PAIR\tb1\tSamsung\t192.0.2.11\tUSB\t12345678"));
 m.now+=500;for(int i=0;i<4;++i)t.sample(0);
 assert(!approved&&panelNow==Pair);
 tap(50,277);assert(receive()=="DENY\tb1"&&!request.active());
 assert(!feed("PAIR\tb1\tSamsung\t192.0.2.11\tUSB\t9999999"));
 assert(!feed("PAIR\tb1\tSamsung\t192.0.2.11\tUSB\t01-AA-99"));
 assert(!feed("PAIR\t%_\tSamsung\t192.0.2.11\tUSB\t11112222"));
 assert(!feed("LIST\t1\tA\t1\t0\t1\tB\t1\t1"));
 assert(!feed("STATE\tBadTag\t192.0.2.12\t0\t0\t0\t1\t0\t0"));
 assert(state.linked==1&&!request.active()&&!count);
 puts("PASS phone center, ARM, code zeros, single acceptance, stale touch, USB consent, Wi-Fi, deny and revoke");
}
void confirmation(){
 using namespace phone;
 for(const char*list:{"LIST","LIST\tother\tGalaxy\t1\t1","LIST\tb1\tGalaxy\t1\t0","LIST\tb1\tGalaxy\t0\t1"}){
  assert(feed("PAIR\tb1\tGalaxy\t192.0.2.11\tUSB\t12345678"));
  m.now+=400;tap(368,278);assert(receive()=="ACCEPT\tb1\t1\t1\t1");
  assert(feed("PAIR")&&panelNow==Checking&&!locked());
  assert(feed(list)&&m.page==CONNECT&&panelNow==Center&&!locked());
 }
 assert(feed("PAIR\tb2\tGalaxy\t192.0.2.11\tUSB\t12345678"));
 m.now+=400;tap(368,278);assert(receive()=="ACCEPT\tb2\t1\t1\t1");
 assert(feed("PAIR")&&panelNow==Checking);
 m.now+=7600;lastState=m.now;assert(pump(false)&&panelNow==Center);
 assert(feed("LIST\tb2\tGalaxy\t1\t1")&&m.page==CONNECT);
 assert(feed("PAIR\tb3\tGalaxy\t192.0.2.11\tUSB\t12345678"));
 m.now=pairDeadline;lastState=m.now;tap(368,278);assert(!approved);
 assert(pump(false)&&!request.active()&&panelNow==Center);
 assert(feed("PAIR\tb4\tGalaxy\t192.0.2.11\tUSB\t12345678"));
 m.now+=400;tap(368,278);assert(receive()=="ACCEPT\tb4\t1\t1\t1");
 assert(feed("PAIR")&&panelNow==Checking);
 assert(feed("PAIR\tb5\tGalaxy\t192.0.2.11\tUSB\t12345678"));
 assert(feed("LIST\tb4\tGalaxy\t1\t1")&&m.page==CONNECT&&panelNow==Pair);
 m.now+=400;tap(55,276);assert(receive()=="DENY\tb5");
 puts("PASS wrong or missing device, wrong grants, late LIST, expired approval and superseded request");
}
void legacy(){
 using namespace phone;
 const char*view="LIST\t12345678abcdef01\tGalaxy A17\t0\t0";
 const char*allowed="LIST\t12345678abcdef01\tGalaxy A17\t1\t0";
 auto choose=[](){
  m.now+=400;tap(362,173);assert(panelNow==Devices);
  m.now+=400;tap(33,91);assert(panelNow==ConfirmRevoke);
  tap(235,209);assert(phonegrant::target.empty());
  m.now+=400;
 };
 assert(feed(view));choose();::snap("connect-grant");
 display(CONNECT);
 Touch t{};t.locked=false;t.sample(1,235,209);t.sample(1,235,209);
 assert(feed("LIST\t12345678abcdef02\tGalaxy A17\t0\t0",true)&&panelNow==Devices);
 m.now+=400;for(int i=0;i<4;++i)t.sample(0);
 assert(!feed("TAP\tgrant\t240\t209",false,false)&&receive()=="ACK\tgrant\tstale");
 assert(phonegrant::target.empty()&&panelNow==Devices);
 assert(feed(view));::snap("connect-view-only");
 tap(33,91);m.now+=400;display(CONNECT);assert(feed("TAP\tgrant\t235\t209",false,false)&&receive()=="ACK\tgrant\tok");
 assert(phonegrant::target=="12345678abcdef01"&&panelNow==Checking);
 assert(!feed(view)&&!locked());
 assert(feed(allowed)&&m.page==CONNECT&&!locked());
 phonegrant::result=1;assert(pump(true)&&m.page==CONNECT);
 assert(pump(false)&&m.page==HOME&&!devices[0].reconnect&&devices[0].control);
 act(OPEN_CONNECT,240);
 assert(feed("LIST\t12345678abcdef01\tGalaxy A17\t0\t1"));choose();
 tap(235,209);phonegrant::result=1;assert(pump(false)&&m.page==CONNECT);
 assert(feed("LIST\t12345678abcdef01\tGalaxy A17\t1\t1")&&m.page==HOME);
 act(OPEN_CONNECT,240);
 assert(feed(view));choose();phonegrant::refuse=true;tap(235,209);
 assert(panelNow==Center&&phonegrant::target.empty());phonegrant::refuse=false;
 choose();tap(235,209);phonegrant::result=-1;
 assert(pump(false)&&panelNow==Center&&m.page==CONNECT);
 choose();tap(235,209);phonegrant::result=1;
 assert(feed("LIST\t12345678abcdef01\tGalaxy A17\t1\t1")&&m.page==CONNECT&&panelNow==Center);
 assert(feed(view));choose();tap(235,209);tap(30,25);phonegrant::result=1;
 assert(feed(allowed)&&m.page==CONNECT&&phonegrant::target.empty());
 assert(feed(view));choose();tap(335,274);
 assert(receive()=="REVOKE\t12345678abcdef01"&&panelNow==Devices&&phonegrant::target.empty());
 assert(feed("LIST"));
 puts("PASS isolated legacy grants in either order, saved flag preserved, failure, back, stale touch, revoke");
}
void controls(){
 using namespace phone;
 m.set(HOME);camerabar::badge=camerabar::VideoHint;camerabar::address=0xc0a85107u;
 top.bars=4;top.lan=true;strcpy(top.ssid,"Mạng minh họa");strcpy(clockText,"08:35");
 uplink::current=uplink::Wireless;
 assert(hit(224,11)==CAM_BADGE&&hit(179,11)==OPEN_CONNECT&&hit(139,11)==OPEN_USB_LIST&&hit(99,11)==OPEN_PRINTER);
 ::snap("connect-home");status();assert(receive()=="STATUS\thome\t0\t0\tvideo\t192.168.81.7");
 assert(!feed("OPEN\t0\tcalc",true)&&receive()=="ACK\t0\tbusy");
 assert(!feed("LIGHT\tlamp\t0",true)&&receive()=="ACK\tlamp\tbusy"&&!blank);
 assert(!feed("LIGHT\tlamp\t2")&&receive()=="ACK\tlamp\tdenied"&&!blank);
 assert(feed("OPEN\t1\tmenu")&&receive()=="ACK\t1\tok"&&m.page==MENU);
 assert(feed("TAP\t2\t40\t287")&&receive()=="ACK\t2\tok"&&m.page==EXTRAS);
 assert(feed("TAP\t3\t228\t135")&&receive()=="ACK\t3\tok"&&m.page==CONNECT&&panelNow==Center);
 assert(feed("OPEN\t4\tcalc")&&receive()=="ACK\t4\tok");
 assert(feed("TEXT\t5\t8*6=")&&receive()=="ACK\t5\tok");
 assert(!feed("TEXT\t6\t1*3!x")&&receive()=="ACK\t6\tdenied");
 assert(!feed("OPEN\t7\tkeyboard")&&receive()=="ACK\t7\tdenied");
 m.set(KEYPAD);entry.revealUntil=m.now+2000;display(KEYPAD);
 entry.diagnostic=true;assert(locked());
 assert(!feed("FRAME\t9")&&receive()=="ACK\t9\tdenied");entry.diagnostic=false;
 entry.revealUntil=0; m.set(CAMERA);field.camera.choose(0);field.camera.begin(CameraForm::Address);
 assert(feed("TEXT\ta\t192.168.2.41")&&receive()=="ACK\ta\tok");
 assert(!strcmp(field.camera.draft,"192.168.2.41"));
 field.camera.begin(CameraForm::Password);assert(masked()&&!locked());
 assert(feed("TEXT\tb\tx")&&receive()=="ACK\tb\tok"&&field.camera.draft[0]=='x'&&!*field.camera.password);
 assert(!feed(("TEXT\tlen\t"+std::string(65,'x')).c_str())&&receive()=="ACK\tlen\tdenied");
 puts("PASS badge actions, overlay coordinates, isolated text input, private credential handling");
}
void remote(int x,int y,bool permit=true){
 auto packet="TAP\tui\t"+std::to_string(x)+"\t"+std::to_string(y);
 bool changed=feed(packet.c_str());
 auto response=receive();
 if(changed!=permit)fprintf(stderr,"Unexpected %s on %s (%d,%d)\n",response.c_str(),ids[m.page],x,y);
 assert(changed==permit&&response==(permit?"ACK\tui\tok":"ACK\tui\tdenied"));
}
void display(View page){
 using namespace phone;
 if(m.page!=page||locked())fprintf(stderr,"PAGE expected %s got %s\n",ids[page],ids[m.page]);
 assert(m.page==page&&!locked());
 render();assist::draw();
 assert(!feed("FRAME\tmenu")&&shot.queued);
 nextStatus=0;flush();
 assert(receive().find(std::string("STATUS\t")+ids[page]+"\t0\t0")==0);
 for(int row=0;row<H;row+=40){
  if(row==160)flush();
  auto data=receive();std::string key="RGB\tmenu\t"+std::to_string(row)+"\n";
  assert(data.size()==key.size()+38400&&data.compare(0,key.size(),key)==0);
  assert(!memcmp(data.data()+key.size(),pixels+row*W,38400));
 }
 assert(!shot.queued&&!*shot.id);
}
void menus(){
 using namespace phone;
 aiui::stateFile="isolated-ai";entry.root="isolated-wifi";
 m.set(HOME);m.asleep=false;
 remote(232,285);display(MENU);::snap("mirror-menu");
 const View first[]={LAN,WIFI_TEST,CAMERA,PC,FILES,PHOTO};
 const View second[]={SYSINFO,AUDIO,SETTINGS,IMPORT,PRINTER,ATTENDANCE};
 const View third[]={SHARE,CONNECT,CALENDAR,CALC};
 for(auto group:{MENU,UTILITIES,EXTRAS}){
  display(group);
  for(int i=0;i<(group==EXTRAS?4:6);++i){
   int x=group==EXTRAS?70+320*(i%2):80+157*(i%3);
   int y=105+102*(i/(group==EXTRAS?2:3));
   remote(x,y);display(group==EXTRAS?third[i]:group==MENU?first[i]:second[i]);
   if(group==EXTRAS&&i==1){assert(panelNow==Usb);remote(32,25);display(CONNECT);}
   remote(32,25);display(group);
  }
  remote(185,24);display(AIMENU);remote(275,126);remote(340,285);
  remote(32,25);display(group);
  remote(332,24);display(IPSCAN);remote(32,25);display(group);
  remote(225,288);display(TERMINAL);remote(414,292);
  assert(!feed("TEXT\tcmd\tx")&&receive()=="ACK\tcmd\tdenied");
  remote(32,25);display(group);
  if(group==MENU){remote(392,290);::snap("mirror-utilities");}
  else if(group==UTILITIES){remote(392,290);::snap("mirror-extras");}
 }
 remote(235,130);display(CONNECT);m.now+=400;
 assert(feed("TAP\tarm\t60\t170")&&receive()=="ARM"&&receive()=="ACK\tarm\tok");m.now+=1300;lastState=m.now;assert(!request.active()&&panelNow==Center);
 remote(340,170);display(CONNECT);assert(panelNow==Devices);
 m.now+=400;remote(220,90);remote(40,25);m.now+=400;
 remote(340,218);display(CONNECT);assert(panelNow==Android);
 m.now+=400;assert(feed("TAP\taoa\t340\t274")&&receive()=="AOA"&&receive()=="ACK\taoa\tok");remote(40,25);m.now+=400;
 remote(90,285);display(CONNECT);assert(panelNow==Usb);
 remote(40,25);m.now+=400;remote(80,218);display(WIFI);
 remote(40,25);display(CONNECT);remote(40,25);display(EXTRAS);
 remote(435,25);display(HOME);remote(139,11);assert(panelNow==Usb);display(CONNECT);
 remote(435,25);display(HOME);
 puts("PASS all three native menu grids and header/footer paths with pixel-identical TFT frames, Back, USB, AI, Connect");
}
void launcher(){
 using namespace phone;
 struct Route{const char*name;View view;};
 const Route routes[]={
  {"home",HOME},{"system",SYSINFO},{"menu",MENU},{"utilities",UTILITIES},{"settings",SETTINGS},
  {"wifi",WIFI},{"display",DISPLAY},{"audio",AUDIO},{"speed",SPEED},{"import",IMPORT},
  {"files",FILES},{"network",LAN},{"camera",CAMERA},{"pc",PC},{"wifi-test",WIFI_TEST},
  {"photo",PHOTO},{"printer",PRINTER},{"attendance",ATTENDANCE},{"ipscan",IPSCAN},{"ai",AIMENU},
  {"terminal",TERMINAL},{"share",SHARE},{"extras",EXTRAS},{"calendar",CALENDAR},
  {"calc",CALC},{"camip",CAMIP},{"connect",CONNECT}
 };
 for(auto&r:routes){
  auto packet=std::string("OPEN\tgo\t")+r.name;
  assert(feed(packet.c_str())&&receive()=="ACK\tgo\tok");display(r.view);
 }
 for(auto name:{"web","boot","trial","keyboard","verify","usbinfo","saved","networks","shell","lan"}){
  auto packet=std::string("OPEN\tdeny\t")+name;
  assert(!feed(packet.c_str())&&receive()=="ACK\tdeny\tdenied"&&m.page==CONNECT);
 }
 puts("PASS browser removed, 27 launcher names mapped to distinct native TFT pages with live frame validation");
}
void boundaries(){
 using namespace phone;
 m.set(SETTINGS);strcpy(wifiState.state,"online");remote(115,100);display(WIFI);
 remote(340,273);assert(confirmNetwork);remote(100,276);assert(!confirmNetwork);remote(247,215);display(SAVED);
 savedWifi.count=1;savedWifi.error=false;remote(391,85);remote(32,25);display(WIFI);
 remote(110,273);display(NETLIST);entry.count=1;strcpy(entry.names[0],"Lab");
 remote(68,85);display(KEYPAD);remote(372,28);assert(entry.revealUntil);display(KEYPAD);remote(372,28);assert(!entry.revealUntil);
 assert(feed("TEXT\tsecret\tx")&&receive()=="ACK\tsecret\tok"&&masked()&&entry.length==1);
 remote(32,121);assert(entry.length==2&&masked());remote(28,22);display(NETLIST);
 remote(67,273);display(KEYPAD);assert(entry.naming);
 assert(feed("TEXT\tname\tLab")&&receive()=="ACK\tname\tok");
 remote(360,275);assert(masked());remote(360,275);display(VERIFY_WIFI);
 remote(60,275);display(KEYPAD);remote(30,22);display(NETLIST);
 remote(32,25);display(WIFI);remote(32,25);display(SETTINGS);
 remote(220,188);display(DISPLAY);
 bool wasAvailable=speed.available;speed.available=true;
 remote(250,285);display(SPEED);remote(70,115);remote(260,285);display(TRIAL);
 remote(360,275,false);remote(125,275);display(SPEED);
 remote(32,25);display(DISPLAY);speed.available=wasAvailable;
 m.set(TRIAL);display(TRIAL);assert(!feed("OPEN\tleave\thome")&&receive()=="ACK\tleave\tbusy");
 m.set(WIFI);strcpy(wifiState.state,"ap");wifiState.n=29;display(WIFI);wifiState=Network{};
 assert(!feed("TAP\tapchanged\t401\t280",false,false)&&receive()=="ACK\tapchanged\tstale");
 m.set(IMPORT);transfer.ok=true;display(IMPORT);remote(230,270);
 transfer.info.ttl=30;strcpy(transfer.info.pin,"01234567");transfer.linkQR.n=29;
 display(IMPORT);remote(230,270);transfer.clear();
 m.set(FILES);fm.view=fm.LIST;fm.current.count=1;remote(87,100);display(FILES);
 assert(fm.view==fm.ACTIONS);remote(355,250);display(FILES);assert(fm.view==fm.REMOVE);
 remote(55,285);assert(fm.view==fm.REMOVE);remote(344,285);assert(fm.view==fm.ACTIONS);
 remote(34,25);assert(fm.view==fm.LIST);
 m.set(TERMINAL);
 char term[]="H 0 -1 0 0 0\ninput\trun\t\ntext\t\tTitle\ntext\t\t-\ntext\t\t-\ntriple\tprev|resume|next\tA|B|C\ntriple\tsamples|clear|run\tD|E|F";
 assert(apps::ui.parse(term));display(TERMINAL);
 remote(45,77);assert(apps::pad);apps::ui.edit[0]='a';display(TERMINAL);
 apps::ui.edit[0]=0;apps::ui.rc=0;apps::ui.cmd=1;++apps::version;display(TERMINAL);
 m.set(SHARE);
 char share[]="H 0 -1 0 0 0\ntext\t\tMenu\npair\tlan|new\tA|B\npair\tsaved|Net\tC|D\npair\tPi|USB\tE|F\nbutton\texport\tG\npair\tdrop|disconnect\tH|I";
 assert(apps::ui.parse(share));display(SHARE);remote(230,250);apps::confirm=1;
 display(SHARE);remote(310,270);assert(!apps::confirm&&apps::ui.failed); // Fake build cannot spawn SMB.
 apps::publish=true;display(SHARE);apps::publish=false;apps::ui.input=0;
 strcpy(apps::ui.rows[0].type,"secret");assert(masked());remote(45,75);
 remote(32,121);assert(*apps::ui.edit);display(SHARE);
 assert(feed("TEXT\tedit\tx")&&receive()=="ACK\tedit\tok");assert(masked());
 m.set(CONNECT);setPanel(ConfirmRevoke);display(CONNECT);confirmDevice("0011223344556677",1,false);display(CONNECT);setPanel(Center);
 puts("PASS Wi-Fi, QR, PIN, masking and reveal, local terminal takeover, SMB confirmation, stale AP layout, device controls");
}
void sharedDesktop(){
 using namespace phone;
 m.set(AUDIO);m.volume=30;m.speaker=true;remote(218,280);
 remote(440,22);assert(assist::ui.phase==assist::Choices);display(AUDIO);
 remote(440,22);assert(assist::ui.phase==assist::Off);
 m.set(AIMENU);aiui::available=true;
 aiui::sendHook=[](const char*){return true;};
 aiui::st.sets[0].count=1;strcpy(aiui::st.sets[0].ids[0],"gpt-4o");
 remote(145,128);assert(eq(aiui::st.sets[0].selected,"gpt-4o"));
 remote(300,285);assert(aiui::screen==aiui::Confirm);remote(55,285);
 aiui::sendHook=nullptr;
 m.set(USBINFO);remote(230,285);assert(workingScan&&m.page==HOME);plug::cancel();
 m.set(ATTENDANCE);field.printerMode=Field::Setup;
 strcpy(field.printInput.address,"192.168.1.9");remote(355,275);
 assert(field.printInput.edit==CameraForm::Confirm);remote(56,275);
 assert(field.printInput.edit==CameraForm::None);
 m.set(CAMERA);field.camera.choose(0);remote(90,188);assert(masked());
 remote(32,121);assert(*field.camera.draft);remote(345,285);assert(*field.camera.password);
 m.set(TERMINAL);
 // Capture the original worker protocol on an isolated socket. No executable
 // is started, even for the ten built-in diagnostics.
 int pair[2];assert(!socketpair(AF_UNIX,SOCK_SEQPACKET|SOCK_NONBLOCK|SOCK_CLOEXEC,0,pair));
 apps::sock=pair[0];
 auto reply=[&](const std::string&data){
  assert(send(pair[1],data.data(),data.size(),MSG_NOSIGNAL)==ssize_t(data.size()));
  assert(apps::poll(m.now)&&!apps::busy);
 };
 auto expect=[&](const std::string&command){
  char packet[320]{};auto n=recv(pair[1],packet,sizeof packet,MSG_DONTWAIT);
  assert(n==ssize_t(command.size())&&!memcmp(packet,command.data(),command.size()));
 };
 auto standard=[](int cmd,const std::string&edit){
  return std::string("H ")+std::to_string(cmd)+(cmd?" 0":" -1")+" 0 0 0\ninput\trun\t"+edit+
   "\ntext\t\t--\ntext\t\t--\ntext\t\t--\ntriple\tprev|resume|next\tA|B|C\ntriple\tsamples|clear|run\tD|E|F";
 };
 const char*samples[]={"uptime","free -h","df -h /","ip -br addr","ip route","lsusb",
    "systemctl --failed --no-pager","uname -a","lsblk","date"};
 const char*grid="H 0 -1 0 0 0\npair\tc2|c3\tA|B\npair\tc4|c5\tC|D\npair\tc6|c7\tE|F\npair\tc8|c9\tG|H\npair\tc10|c11\tI|J\nbutton\tresume\tK";
 reply(standard(0,""));
 for(int i=0;i<10;++i){
  remote(77,295);expect("samples\t");reply(grid);
  remote(i%2?354:93,77+43*(i/2));expect("c"+std::to_string(i+2)+"\t");reply(standard(0,samples[i]));
  remote(385,295);expect(std::string("run\t")+samples[i]);reply(standard(i+2,samples[i]));
  remote(205,295);expect(std::string("clear\t")+samples[i]);reply(standard(0,""));
 }
 assert(!feed("TEXT\tcmd\tlocal draft")&&receive()=="ACK\tcmd\tdenied");
 remote(32,75);assert(apps::pad);
 assert(feed("TEXT\tcmd\tlocal draft")&&receive()=="ACK\tcmd\tok");
 remote(358,277);assert(!apps::busy&&!apps::pad);
 char noData[2];assert(recv(pair[1],noData,sizeof noData,MSG_DONTWAIT)<0&&errno==EAGAIN);
 remote(370,295);expect("run\tlocal draft");reply(standard(1,"local draft"));display(TERMINAL);
 reply(standard(1,"local draft 2"));display(TERMINAL);
 m.set(HOME);close(pair[1]);
 puts("PASS shared touch, audio, USB, AI, masked camera, printer confirmation, 10 terminal samples and explicit Run only");
}
void staleFrame(){
 using namespace phone;
 m.set(SETTINGS);display(SETTINGS);
 m.touched=++m.now;
 assert(!feed("TAP\tstale\t60\t90",false,false)&&receive()=="ACK\tstale\tstale"&&m.page==SETTINGS);
 display(SETTINGS);m.set(AUDIO);render();
 assert(!feed("TAP\twrong\t90\t120",false,false)&&receive()=="ACK\twrong\tstale");
 display(AUDIO);lastState=m.now;m.now+=3100;
 assert(!feed("TAP\texpired\t90\t120",false,false)&&receive()=="ACK\texpired\tstale");
 display(AUDIO);
 assert(feed("TAP\tgood\t90\t120",false,false)&&receive()=="ACK\tgood\tok");
 assert(!feed("TAP\tsecond\t90\t120",false,false)&&receive()=="ACK\tsecond\tstale");
 puts("PASS physical touch invalidation, page transition, stale frame expiry and one contact per displayed frame");
}
void mirror(){
 using namespace phone;
 m.set(CALC);render();
 assert(!feed("FRAME\timg1")&&shot.queued);
 flush();assert(receive().find("STATUS\tcalc\t0\t0")==0);
 for(int row=0;row<H;row+=40){
  if(row==160)flush();
  auto data=receive();std::string key="RGB\timg1\t"+std::to_string(row)+"\n";
  assert(data.size()==key.size()+38400&&data.compare(0,key.size(),key)==0);
  assert(!memcmp(data.data()+key.size(),pixels+row*W,38400));
 }
 assert(!shot.queued&&!*shot.id);
 assert(!feed("FRAME\tdrop")&&shot.queued);
 m.set(CONNECT);entry.diagnostic=true;render();flush();entry.diagnostic=false;
 assert(receive().find("STATUS\tconnect\t1\t0")==0&&receive()=="ACK\tdrop\tdenied");
 close(peer);assert(pump(false)&&fd<0&&!*state.tag&&!count&&!*shot.id);
 puts("PASS 8 full RGB565 row chunks, diagnostic transition before capture and broker disconnect");
}
}
int main(){
 backlight();
 int ends[2];assert(!socketpair(AF_UNIX,SOCK_SEQPACKET|SOCK_NONBLOCK|SOCK_CLOEXEC,0,ends));
 phone::fd=ends[0];peer=ends[1];
 pair();confirmation();legacy();controls();menus();launcher();boundaries();sharedDesktop();staleFrame();mirror();
}
