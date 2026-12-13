#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST) || !defined(PI3_AI_TEST)
#error "All device I/O must be mocked"
#endif
#ifdef NDEBUG
#undef NDEBUG
#endif
#define main pi_main
#include "../main.cpp"
#undef main
#include <cassert>
#include <string>
#include <set>
bool catchField(bool,const char*){assert(false);return false;}
namespace {
using std::string;
static bool noAI(const char*){assert(false);return false;}
static const char*const applications[]={
 "home","home","system","home","home","settings","wifi","display","audio","speed","speed",
 "wifi","wifi","wifi","import","files","wifi","network","camera","pc","wifi-test","photo",
 "printer","attendance","ipscan","usbinfo","home"
};
static_assert(sizeof applications/sizeof *applications==AIMENU+1);
static bool has(const string&expected){
 return (","+string(aiui::facts)+",").find(","+expected+",")!=string::npos;
}
static void check(View page,int mode=-1,int editing=-1){
 m.page=page;captureAI(page,true);
 assert(m.page==page&&!strcmp(aiui::app,applications[int(page)]));
 assert(strlen(aiui::facts)<=160&&aiui::numericFacts(aiui::facts));
 assert(has("screen="+std::to_string(int(page))));
 if(mode>=0)assert(has("mode="+std::to_string(mode)));
 if(editing>=0)assert(has("editing="+std::to_string(editing)));
 for(auto bad:{"PRIVATE","88776655","192.0.2.","12345678","33445566","77889900"})
  assert(!strstr(aiui::facts,bad));
 std::set<string> keys;
 const char*p=aiui::facts;
 while(*p){
  const char*q=strchr(p,'=');assert(q&&keys.insert(string(p,q)).second);
  auto next=strchr(q,',');if(!next)break;
  p=next+1;
 }
}
static void privacy(){
 strcpy(entry.ssid,"PRIVATE");strcpy(entry.field,"88776655");entry.length=8;
 strcpy(wifiState.name,"PRIVATE");strcpy(wifiState.ip,"192.0.2.11");
 strcpy(savedWifi.items[0].name,"PRIVATE");
 strcpy(transfer.info.pin,"88776655");strcpy(transfer.info.address,"http://192.0.2.11");
 strcpy(fm.chosen.name,"PRIVATE");strcpy(fm.stem,"33445566");
 strcpy(field.camera.password,"88776655");strcpy(field.camera.user,"PRIVATE");
 strcpy(field.camera.address,"192.0.2.11");strcpy(field.current.rows[0],"PRIVATE 77889900");
 strcpy(field.printInput.address,"192.0.2.11");strcpy(field.printInput.draft,"88776655");
 strcpy(ipscan::state.details.name,"PRIVATE");strcpy(ipscan::state.details.services,"77889900");
 strcpy(usbpage::info.model,"PRIVATE");strcpy(usbpage::info.vidpid,"12345678");
 strcpy(aiui::st.message,"PRIVATE");strcpy(aiui::st.sets[0].selected,"PRIVATE");
 for(int i=BOOT;i<=AIMENU;++i)check(View(i));
 assert(!strcmp(entry.field,"88776655")&&!strcmp(field.camera.password,"88776655"));
}
static void navigation(){
 for(View v:{SAVED,NETLIST,KEYPAD,VERIFY_WIFI,TRIAL}){
  captureAI(v);
  assert(!strcmp(aiui::app,applications[int(v)])&&has("screen="+std::to_string(int(v))));
 }
 captureAI(PRINTER,true);string previous=aiui::facts;
 for(View v:{BOOT,HOME,MENU,UTILITIES,AIMENU}){
  captureAI(v);assert(previous==aiui::facts&&!strcmp(aiui::app,"printer"));
 }
 plug::run.start(plug::Route::Wire,0);check(HOME,1);assert(has("busy=1"));
 plug::run.start(plug::Route::Usb,1);check(HOME,2);plug::run.stop();
 speed.testing=true;speed.selected=16;speed.current=14;check(TRIAL,1);
 assert(has("selected_mhz=16")&&has("mhz=14"));
 for(int i=0;i<=3;++i){aiui::screen=aiui::Screen(i);check(AIMENU,i);}
}
static void wireless(){
 int mode=0;
 for(auto state:{"idle","online","ap","starting","joining","error"}){
  strcpy(wifiState.state,state);check(WIFI,mode++);
 }
 confirmNetwork=true;check(WIFI,6);
 entry.naming=true;check(KEYPAD,-1,6);
 entry.naming=false;check(KEYPAD,-1,3);
 entry.scanPending=true;check(NETLIST);assert(has("busy=1"));
 savedWifi.ask=0;savedWifi.count=1;check(SAVED,1);
 ipscan::state.selected.addr=0xc000020b;ipscan::state.details.known=true;
 check(IPSCAN,1);assert(has("known=1"));
 field.page=Field::Detail;check(LAN,1);
}
static void equipment(){
 for(int mode=Field::Choose;mode<=Field::ViaCable;mode++){
  field.printerMode=Field::PrinterMode(mode);
  check(PRINTER,mode,0);check(ATTENDANCE,mode,0);
 }
 field.printInput.edit=CameraForm::Address;field.portEdit=true;
 check(ATTENDANCE,5,5);field.portEdit=false;check(PRINTER,5,1);
 field.printInput.edit=CameraForm::Confirm;check(PRINTER,5,4);
 field.camera.brand=-1;check(CAMERA,0);
 field.camera.brand=0;
 for(int i=0;i<=4;++i){field.camera.edit=CameraForm::Edit(i);check(CAMERA,1,i);}
 field.camera.edit=CameraForm::None;field.camera.brand=3;check(CAMERA,2);
 field.watch=true;check(CAMERA,3);field.frameReady=field.camera.enlarged=true;check(CAMERA,4);
 field.watch=false;device::mismatch=true;check(CAMERA,5);device::mismatch=false;
 device::pending.index=1;check(CAMERA,6);device::pending.reset();
 for(int i=Field::Idle;i<=Field::Live;i++){
  field.current.status=Field::State(i);check(CAMERA);assert(has("state="+std::to_string(i)));
 }
 auto&usb=usbpage::info;usb.bytes=UINT64_MAX;usb.kind=usbinfo::Storage;
 check(USBINFO);assert(has("capacity_mib=999999999"));
}
static void media(){
 for(int i=fm.ROOT;i<=fm.FAIL;i++){
  fm.view=FilePage::Page(i);check(FILES,i,i==fm.RENAME?7:0);
 }
 transfer.info.ttl=321;transfer.info.space=20;check(IMPORT,1);assert(has("free_mb=2048"));
 field.received=field.photoReady=true;field.current.status=Field::Ok;check(PHOTO,0);
 field.largePhoto=true;check(PHOTO,1);
 nature::view=0;nature::full=false;check(PHOTO,2);nature::full=true;check(PHOTO,3);
}
}
int main(){
 aiui::sendHook=noAI;assert(!field.live&&!transfer.live&&!entry.enabled);
 privacy();navigation();wireless();equipment();media();
 puts("PASS 27 UI screens, numeric subviews and field states, editing, sensitive data exclusion and offline capture");
}
