#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST) || !defined(PI3_AI_TEST)
#error "Simulated hardware and intercepted field and AI transports required"
#endif
#ifdef NDEBUG
#undef NDEBUG
#endif
#define main pi_main
#include "../main.cpp"
#undef main
#include "../ai-fields.h"
#include <cassert>
#include <string>
#include <type_traits>
bool catchField(bool,const char*){assert(false);return false;}
namespace {
using aids::Edit;
static_assert(std::is_trivially_copyable<Edit>::value);
static bool noAI(const char*){assert(false);return false;}
static int chars(const char*s){int n=0;while(*s){rune(s);++n;}return n;}
static bool clean(const char*s){return !strstr(s,"PRIVATE")&&!strstr(s,"88776655")&&!strstr(s,"33445566");}
static std::string local(){
 char text[512];aids::read(text);
 assert(*text&&strlen(text)<sizeof text&&clean(text));
 auto label=aids::suggestion();assert(label&&*label&&clean(label)&&chars(label)<=20);
 return text;
}
static void selectPage(View page){
 m=Model{};m.page=page;m.entered=10;m.now=20;
 field.stop();field.resetPrinter();field.camera.clear();device::pending.reset();
 device::mismatch=false;device::preset[0]=0;
}
static void reject(){
 Edit e;assert(!e.offer()&&!e.apply()&&!e.undo()&&!*e.name&&!*e.preview);
}
static Edit proposal(){
 Edit e;assert(e.offer()&&*e.name&&chars(e.name)<20&&*e.preview&&clean(e.preview));
 assert(!e.undo());return e;
}
static void privacy(){
 strcpy(wifiState.name,"PRIVATE");strcpy(wifiState.ip,"PRIVATE");strcpy(wifiState.state,"online");
 strcpy(entry.field,"88776655");strcpy(entry.ssid,"PRIVATE");strcpy(savedWifi.items[0].name,"PRIVATE");
 strcpy(fm.stem,"PRIVATE");strcpy(fm.chosen.name,"PRIVATE");strcpy(top.ssid,"PRIVATE");
 transfer.ok=true;transfer.info.ttl=300;strcpy(transfer.info.pin,"88776655");strcpy(transfer.info.address,"PRIVATE");
 strcpy(field.current.rows[0],"PRIVATE 88776655");strcpy(field.camera.user,"PRIVATE");strcpy(field.camera.password,"33445566");
 strcpy(field.camera.draft,"88776655");strcpy(field.printInput.draft,"PRIVATE");
 strcpy(usbpage::info.driver,"PRIVATE");strcpy(usbpage::info.model,"PRIVATE");strcpy(aiui::st.message,"PRIVATE");
 strcpy(ipscan::state.details.name,"PRIVATE");strcpy(ipscan::state.details.services,"PRIVATE");
 for(int i=BOOT;i<=AIMENU;i++){
  m.page=View(i);local();
  if(m.page!=DISPLAY&&m.page!=SETTINGS&&m.page!=AUDIO)reject();
 }
 assert(!strcmp(entry.field,"88776655")&&!strcmp(field.camera.password,"33445566"));
 m.page=IPSCAN;ipscan::state.selected.addr=0xc000020a;
 assert(local().find("192.0.2.10")!=std::string::npos);
 captureAI(IPSCAN,true);assert(!strstr(aiui::facts,"192.0.2."));
 m.page=SYSINFO;sysInfo.temp=sysInfo.load=-1;assert(local().find("chưa rõ")!=std::string::npos);
}
static void settingsChecks(){
 for(View v:{DISPLAY,SETTINGS}){
  selectPage(v);
  for(int before:{70,85,10,100}){
   m.bright=before;m.changed=false;int target=before==70?85:70;
   Edit e=proposal();assert(m.bright==before&&!m.changed);
   assert(e.apply()&&!e.apply()&&m.bright==target&&m.changed&&m.changedAt==m.now);
   Edit retained=e;assert(retained.undo()&&m.bright==before&&!retained.undo());
  }
  Edit e=proposal();++m.entered;assert(!e.apply());
  e=proposal();m.bright=44;assert(!e.apply()&&m.bright==44);
  e=proposal();assert(e.apply());m.bright=35;assert(!e.undo()&&m.bright==35);
  e=proposal();m.page=PC;assert(!e.apply());m.page=v;
  m.asleep=true;reject();m.asleep=false;entry.diagnostic=true;reject();entry.diagnostic=false;
  illustrationOnly=true;reject();illustrationOnly=false;
 }
 selectPage(AUDIO);m.volume=0;m.speaker=false;
 auto e=proposal();assert(!m.speaker&&!m.volume&&e.apply()&&m.volume==30&&m.speaker);
 reject();assert(e.undo()&&!m.speaker&&!m.volume);
 m.volume=30;e=proposal();assert(e.apply()&&m.speaker);m.volume=70;assert(!e.undo()&&m.volume==70);
 e=proposal();m.speaker=false;assert(!e.apply()&&m.volume==70);
}
static void camera(){
 selectPage(CAMERA);auto&f=field.camera;
 for(int brand=0;brand<3;brand++){
  f.choose(brand);f.begin(CameraForm::Address);reject();
  strcpy(f.user,"PRIVATE");strcpy(f.password,"88776655");
  f.key(33);f.warning="PRIVATE";
  auto e=proposal();assert(!*f.draft&&f.warning&&strstr(e.preview,f.address));
  assert(e.apply()&&!strcmp(f.draft,f.address)&&!f.warning&&!m.changed);
  assert(!strcmp(f.user,"PRIVATE")&&!strcmp(f.password,"88776655"));
  assert(e.undo()&&!*f.draft&&f.warning);
 }
 f.choose(0);f.begin(CameraForm::Address);strcpy(f.draft,"10.0.0.42");
 auto e=proposal();assert(e.apply()&&!strcmp(f.draft,"192.168.1.64"));
 assert(e.undo()&&!strcmp(f.draft,"10.0.0.42"));
 strcpy(device::preset,"10.0.0.51");e=proposal();assert(e.apply()&&!strcmp(f.draft,"10.0.0.51"));
 strcpy(f.draft,"10.0.0.52");assert(!e.undo()&&!strcmp(f.draft,"10.0.0.52"));
 e=proposal();device::preset[0]=0;assert(!e.apply());
 e=proposal();++field.launched;assert(!e.apply());
 e=proposal();f.brand=1;assert(!e.apply());
 e=proposal();device::mismatch=true;assert(!e.apply());reject();device::mismatch=false;
 e=proposal();field.watch=true;assert(!e.apply());reject();field.watch=false;
 e=proposal();f.begin(CameraForm::User);strcpy(f.draft,"PRIVATE");local();reject();assert(!e.apply());
 f.begin(CameraForm::Password);strcpy(f.draft,"88776655");local();reject();
 f.begin(CameraForm::Confirm);reject();
 f.begin(CameraForm::Address);
 for(auto bad:{"PRIVATE","88776655","10.0.0.999","10.0","0.0.0.0","::1"}){
  strcpy(f.draft,bad);reject();local();
 }
 memset(f.draft,'9',sizeof f.draft);reject();local();f.clear();
}
static void peripherals(){
 for(View v:{PRINTER,ATTENDANCE}){
  selectPage(v);field.printerMode=Field::Setup;auto&f=field.printInput;
  f.begin(CameraForm::Address);reject();
  strcpy(f.address,"10.0.0.12");auto e=proposal();
  assert(!*f.draft&&e.apply()&&!strcmp(f.draft,f.address)&&e.undo()&&!*f.draft);
  e=proposal();strcpy(f.address,"10.0.0.13");assert(!e.apply());
  e=proposal();field.printerMode=Field::OverLan;assert(!e.apply());reject();
  field.printerMode=Field::Setup;strcpy(f.address,"192.0.2.8");reject();
  strcpy(f.address,"10.0.0.12");field.portEdit=true;field.tcpPort=0;reject();
  field.tcpPort=65536;reject();field.tcpPort=5001;
  if(v==PRINTER){reject();continue;}
  e=proposal();assert(e.apply()&&!strcmp(f.draft,"5001")&&e.undo()&&!*f.draft);
  strcpy(f.draft,"9");e=proposal();field.tcpPort=5002;assert(!e.apply()&&!strcmp(f.draft,"9"));
  for(auto bad:{"88776655","PRIVATE","65536","00001","0","-1"}){strcpy(f.draft,bad);local();reject();}
 }
 selectPage(PRINTER);field.printerMode=Field::USB;field.received=true;
 strcpy(field.current.rows[2],"PRIVATE Kẹt giấy");assert(local().find("Kẹt giấy")!=std::string::npos);
}
static void filenameDraft(){
 selectPage(FILES);fm.demo(3);
 auto setup=[](const char*name){
  fm.demo(3);strcpy(fm.current.rows[0].name,name);
  fm.chosen=fm.current.rows[0];fm.renameStart();
 };
 setup("PRIVATE Hình.JpG");
 strcpy(fm.current.rows[1].name,"Anh-01.jpg");
 auto e=proposal();
 assert(strstr(e.preview,"Anh-02.JpG")&&strstr(e.preview,"Lưu tên"));
 assert(!strcmp(fm.stem,"PRIVATE Hình")&&!strcmp(fm.ending,".JpG"));
 assert(e.apply()&&fm.view==fm.RENAME&&fm.validStem()&&!strcmp(fm.stem,"Anh-02"));
 assert(!strcmp(fm.ending,".JpG")&&!strcmp(fm.chosen.name,"PRIVATE Hình.JpG"));
 assert(!m.changed&&local().find("Anh-02")==std::string::npos);
 captureAI(FILES,true);assert(clean(aiui::facts)&&!strstr(aiui::facts,"Anh-02"));
 Edit retained=e;assert(retained.undo()&&!retained.undo()&&!strcmp(fm.stem,"PRIVATE Hình"));
 setup("PRIVATE.pdf");fm.stem[0]=0;fm.warn="PRIVATE";
 e=proposal();assert(e.apply()&&!strcmp(fm.stem,"Tai-lieu-01")&&!fm.warn);
 assert(e.undo()&&!*fm.stem&&fm.warn);
 setup("PRIVATE.xlsx");strcpy(fm.stem," .");
 e=proposal();assert(e.apply()&&!strcmp(fm.stem,"Bang-tinh-01")&&fm.validStem());
 assert(e.undo()&&!strcmp(fm.stem," ."));
 setup("PRIVATE");e=proposal();assert(e.apply()&&!strcmp(fm.stem,"Tep-01")&&!*fm.ending);
 strcpy(fm.stem,"Edited");assert(!e.undo()&&!strcmp(fm.stem,"Edited"));
 setup("PRIVATE.PRIVATE");e=proposal();assert(e.apply()&&!strcmp(fm.ending,".PRIVATE"));
 fm.chosen=fm.current.rows[1];assert(!e.undo());
 setup("PRIVATE.mp4");e=proposal();fm.current.page++;assert(!e.apply());
 setup("PRIVATE.txt");e=proposal();strcpy(fm.stem,"Later");assert(!e.apply());
 setup("PRIVATE.txt");e=proposal();strcpy(fm.current.rows[1].name,"Ghi-chu-01.txt");assert(!e.apply());
 setup("PRIVATE.txt");e=proposal();fm.view=fm.ACTIONS;assert(!e.apply());reject();
 setup("PRIVATE.txt");e=proposal();fm.chosen.bytes++;assert(!e.apply());reject();
 setup("PRIVATE.txt");e=proposal();fm.current.busy=1;assert(!e.apply());reject();
 setup("PRIVATE.txt");e=proposal();strcpy(fm.ending,".exe");assert(!e.apply());reject();
 for(auto bad:{"","../bad",".hidden","a/b","a\nb","a\\b","a:bad","invalid\xff","trailing."}){
  setup(bad);reject();
 }
 setup("PRIVATE.txt");memset(fm.stem,'x',sizeof fm.stem);reject();
 setup("PRIVATE.txt");memset(fm.chosen.id,'x',sizeof fm.chosen.id);reject();
 fm.clear();
}
}
int main(){
 aiui::sendHook=noAI;assert(!field.live&&!entry.enabled&&!transfer.live);
 privacy();settingsChecks();camera();peripherals();filenameDraft();
 puts("PASS local AI readouts, privacy, numeric and text drafts, extension preservation, stale checks, apply and undo without IPC");
}
