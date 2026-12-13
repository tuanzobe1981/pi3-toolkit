#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST) || !defined(PI3_AI_TEST)
#error "Simulated LCD, intercepted field and AI transports required."
#endif
#ifdef NDEBUG
#undef NDEBUG
#endif
#define main pi_main
#include "../main.cpp"
#undef main
#include <cassert>
#include <string>
#include <vector>

bool catchField(bool,const char*){assert(false);return false;}
namespace {
using std::string;
namespace ai=aiui;
std::vector<string> sent;
Touch finger;
bool connected=true;
bool sendAI(const char*message){
 assert(!strstr(message,"PRIVATE")&&!strstr(message,"192.0.2.")&&!strstr(message,"88776655"));
 sent.emplace_back(message);return connected;
}
void only(const string&expected){
 assert(sent.size()==1&&sent.front()==expected);sent.clear();
}
void tap(int x,int y){
 for(int i=0;i<4;i++)finger.sample(1,x,y);
 for(int i=0;i<4;i++)finger.sample(0);
 render();
}
void publish(const string&text){
 int fd=open("state.part",O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0600);assert(fd>=0);
 assert(write(fd,text.data(),text.size())==ssize_t(text.size()));
 assert(!close(fd)&&!rename("state.part",ai::stateFile));
}
bool update(){
 m.tick(m.now+400);bool changed=ai::poll(m.now);render();return changed;
}
void captured(const char*app,const char*level,const string&facts){
 m.set(MENU);
 assert(ai::app==string(app)&&ai::level==string(level)&&ai::facts==facts);
 assert(sent.empty());
}
void contexts(){
 m.set(HOME);plug::note=plug::NoDevice;
 captured("home","warn","problem="+std::to_string(int(plug::NoDevice)));
 m.set(SYSINFO);sysInfo.temp=462;sysInfo.load=47;
 captured("system","unknown","temp_c=46,load_pct=47");assert(sysInfo.temp==-1);
 m.set(WIFI);strcpy(wifiState.state,"online");strcpy(wifiState.name,"PRIVATE");
 strcpy(wifiState.ip,"192.0.2.9");captured("wifi","unknown","online=1,ipv4=1");
 for(View v:{SETTINGS,DISPLAY,SPEED}){
  m.set(v);m.bright=77;m.volume=46;
  captured(ids[v],"unknown","brightness=77,volume=46,failed=0");
 }
 m.set(USBINFO);auto&info=usbpage::info;
 info.kind=usbinfo::Storage;info.bytes=8192ULL<<20;
 strcpy(info.driver,"PRIVATE");strcpy(info.model,"PRIVATE");strcpy(info.iface,"PRIVATE");
 captured("usbinfo","ok","usb_type=1,driver=1,capacity_mib=8192,has_iface=1");
 assert(!*info.model&&info.bytes==0);
 m.set(IPSCAN);auto&s=ipscan::state;s.cache=ipscan::Cache{};s.cache.example();s.tab=1;
 strcpy(s.details.name,"PRIVATE");captured("ipscan","ok","count=3,has_gateway=1,ipv4=1,link_up=1,network_type=1");
 assert(!s.link().count&&!*s.details.name);
 m.set(IMPORT);transfer.info.space=674;transfer.failed=true;
 strcpy(transfer.info.pin,"88776655");strcpy(transfer.info.address,"http://192.0.2.13:8766");
 captured("import","unknown","failed=1,free_mb=674");assert(!*transfer.info.pin&&!transfer.info.space);
 m.set(FILES);fm.view=fm.FAIL;strcpy(fm.chosen.name,"PRIVATE.pdf");
 captured("files","error","failed=1");assert(!*fm.chosen.name);
 auto sample=[](View v){
  m.set(v);
  if(v==CAMERA)field.start(Field::Cam,0,true);
  if(v==ATTENDANCE)field.start(Field::ClockIn);
  field.received=true;field.failed=false;field.current.status=Field::Ok;
  strcpy(field.current.rows[0],"PRIVATE 192.0.2.8");
 };
 sample(PC);field.failed=true;captured("pc","error","failed=1,ready=1");
 sample(PHOTO);captured("photo","ok","failed=0,ready=1");
 sample(LAN);top.lan=true;captured("network","ok","failed=0,ready=1,link_up=1");
 sample(WIFI_TEST);captured("wifi-test","ok","failed=0,ready=1,ipv4=1");
 sample(AUDIO);captured("audio","ok","volume=46,activated=1,failed=0");
 sample(ATTENDANCE);field.tcpPort=5001;strcpy(field.printInput.address,"192.0.2.55");
 captured("attendance","ok","failed=0,ready=1,port_set=1");assert(!field.tcpPort);
 sample(CAMERA);field.current.status=Field::Live;field.frameReady=true;
 strcpy(field.camera.password,"PRIVATE");strcpy(field.camera.user,"PRIVATE");
 captured("camera","ok","failed=0,frame=1,ready=1");assert(!*field.camera.password&&!field.frameReady);
 sample(PRINTER);field.current.status=Field::Warn;field.printerMode=Field::USB;
 strcpy(field.current.rows[1],"Kẹt giấy");strcpy(field.current.rows[2],"Khay hết giấy");
 strcpy(field.current.rows[3],"Nắp đang mở");
 captured("printer","warn","failed=0,ready=1,usb_mode=1,jam=1,paper_out=1,cover_open=1");
 assert(field.page==Field::Off&&!*field.current.rows[0]);
}
const string expected="\tprinter\twarn\tfailed=0,ready=1,usb_mode=1,jam=1,paper_out=1,cover_open=1";
const string catalog="status\tidle\nprovider\topenai\nready\topenai\t1\nselected\topenai\tgpt-4.1-mini\n"
 "model\topenai\tgpt-4.1-mini\nmodel\topenai\tgpt-4.1\nmodel\topenai\tgpt-4o\nmodel\topenai\tgpt-5-mini\n"
 "model\tother\tgpt-4o\nmodel\topenai\tbad-name\nmodel\topenai\tgpt-image-1\nmodel\topenai\tgpt-4o-transcribe\n";
void flows(){
 for(int j=0;j<4;j++)finger.sample(0);
 for(auto name:{"gpt-4o-mini","gpt-4.1","gpt-5.4-pro","gpt-5.2-2025-12-11"})assert(ai::allowedModel(name));
 for(auto name:{"gpt-image-1","gpt-4o-mini-tts","o3","gpt-5:other","gpt-5/test"})assert(!ai::allowedModel(name));
 for(auto value:{"name=PRIVATE","ipv4=192.0.2.9","x=1234567890","test=1,","test=--1","x=1\tbad"})assert(!ai::numericFacts(value));
 publish(catalog);tap(173,24);
 assert(m.page==AIMENU&&ai::screen==ai::Models&&ai::available&&ai::online());
 assert(ai::st.sets[0].count==4&&ai::pages()==2&&ai::page==0);
 assert(!update()&&sent.empty());
 tap(402,80);only("refresh\topenai");
 tap(163,285);assert(ai::page==1);tap(220,131);only("select\topenai\tgpt-5-mini");
 tap(60,284);assert(ai::page==0);tap(245,163);only("select\topenai\tgpt-4.1");
 tap(350,284);assert(ai::screen==ai::Confirm&&sent.empty());
 tap(50,286);assert(ai::screen==ai::Models&&sent.empty());
 tap(350,284);assert(sent.empty());tap(335,286);
 only("diagnose\topenai\tgpt-4.1"+expected);
 assert(ai::screen==ai::Waiting);tap(312,285);assert(sent.empty());
 publish("status\tbusy\n");assert(update()&&ai::screen==ai::Waiting);
 string reply="status\tdone\n";
 for(int i=0;i<8;i++)reply+="answer\tĐã kiểm tra máy in.\n";
 publish(reply);assert(update()&&ai::screen==ai::Result&&ai::resultPages()==2);
 tap(403,283);assert(ai::offset==1);tap(46,278);assert(ai::offset==0);
 tap(205,288);assert(ai::screen==ai::Models);
 publish(catalog);assert(update());tap(215,81);only("select\topenai\t-");assert(!ai::online());
 tap(340,282);assert(ai::screen==ai::Confirm&&sent.empty());tap(315,282);
 only("diagnose\topenai\t-"+expected);
 publish("status\tdone\nanswer\tChẩn đoán cục bộ\n");
 assert(update()&&ai::screen==ai::Result&&ai::st.nlines==1);
 tap(26,23);tap(26,23);assert(m.page==MENU&&!ai::available&&!ai::st.nlines);
 tap(397,284);assert(m.page==UTILITIES);
 publish("status\tidle\nready\topenai\t0\n");tap(178,23);assert(m.page==AIMENU&&!ai::online());
 tap(326,282);assert(ai::screen==ai::Confirm&&sent.empty());
 // No stale consent if another action switches from local mode to GPT.
 publish(catalog);tap(338,282);assert(sent.empty()&&ai::screen==ai::Models&&ai::online());
 tap(326,282);assert(ai::screen==ai::Confirm);
 publish("status\tidle\nready\topenai\t0\n");assert(update()&&ai::screen==ai::Models&&sent.empty());
 tap(326,282);assert(ai::screen==ai::Confirm);
 connected=false;tap(338,282);only("diagnose\topenai\t-"+expected);
 assert(ai::screen==ai::Models&&*ai::notice);connected=true;
 tap(39,21);assert(m.page==UTILITIES);
}
void stateChecks(){
 publish("status\tbusy\n");tap(159,28);assert(ai::screen==ai::Waiting);
 m.tick(ai::deadline);assert(ai::poll(m.now)&&ai::screen==ai::Models&&*ai::notice&&!m.asleep);
 for(const auto&bad:{string{},string("model\topenai\tgpt-4o\n"),string("status\tidle\n")+char(0),string(131073,'a')}){
  publish(catalog);assert(update()&&ai::available);
  publish(bad);assert(update()&&!ai::available&&!ai::online());
  tap(320,281);assert(sent.empty()&&ai::screen==ai::Models);
 }
 publish(catalog);assert(update());assert(!chmod(ai::stateFile,0644));assert(update()&&!ai::available);
 publish(catalog);assert(update());assert(!link(ai::stateFile,"duplicate"));assert(update()&&!ai::available);
 publish(catalog);assert(update());assert(!unlink(ai::stateFile)&&!symlink("duplicate",ai::stateFile));
 assert(update()&&!ai::available);
 publish("status\tbusy\n");tap(340,280);assert(update());tap(340,280);
 assert(ai::screen==ai::Waiting&&sent.empty());
 publish("status\terror\nmessage\tKhông có phản hồi\n");
 assert(update()&&ai::screen==ai::Result&&*ai::st.message);
 tap(447,24);assert(m.page==HOME&&!ai::available&&!ai::st.nlines);
 entry.diagnostic=true;m.set(AIMENU);tap(406,78);
 assert(!ai::available&&sent.empty());entry.diagnostic=false;
 illustrationOnly=true;
 for(int i=0;i<8;i++){ai::demo(i);render();tap(327,281);assert(sent.empty());}
}
}
int main(){
 ai::stateFile="ai-state";ai::sendHook=sendAI;
 assert(!field.live&&!transfer.live&&!entry.enabled);
 contexts();flows();stateChecks();
 puts("PASS AI native UI, 18 numeric contexts, GPT model selection, consent, offline mode, pagination, malformed state, permissions, timeout and isolated previews");
}
