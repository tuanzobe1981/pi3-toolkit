#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST)
#error "Only simulated hardware and intercepted field requests are allowed."
#endif
#define main pi_main
#include "../main.cpp"
#undef main
#include <cassert>
#include <string>
#include <vector>

static std::vector<std::string> requests;
bool catchField(bool files,const char*data){
 assert(!files);
 requests.emplace_back(data);return true;
}
namespace {
using inventory::Record;
static constexpr uint8_t key[]={2,0,0,0,0,0xaa};
static constexpr const char*host="192.168.1.45";
static Record parseRow(std::string bytes){
 return inventory::parse(bytes.data(),bytes.size(),key);
}
static Record target(const char*kind,const char*services,const char*vendor=""){
 return parseRow(std::string("02:00:00:00:00:AA\tĐiểm A\t")+kind+"\t"+vendor+"\t\t"+services+"\t2026-12-12 10:30\n");
}
static void inventoryChecks(){
 const std::string start="02:00:00:00:00:AA\t",end="\tMáy tính\tDell\tWindows 10\tSSH 22, RDP 3389\t2026-12-12 08:30\n";
 const std::string line=start+"Kế toán"+end;
 Record r=parseRow("02:00:00:00:00:CC\tKhác"+end+line);
 assert(r.known&&!strcmp(r.name,"Kế toán")&&!strcmp(r.kind,"Máy tính")&&!strcmp(r.os,"Windows 10"));
 assert(!strcmp(r.vendor,"Dell")&&!strcmp(r.services,"SSH 22, RDP 3389")&&!strcmp(r.date,"2026-12-12 08:30"));
 assert(device::kind(r)==device::Unknown);
 assert(!parseRow("").known&&!parseRow("02:00:00:00:00:AB\tKhác"+end).known);
 assert(!parseRow(line+line).known&&!parseRow(line+"bad\n").known&&!parseRow(line+"\n").known);
 assert(!parseRow(line.substr(0,line.size()-1)).known&&!parseRow(line.substr(0,line.size()-2)+"\n").known);
 assert(!parseRow(start+"bad\tfield"+end).known&&!parseRow(start+std::string(1,0)+end).known);
 for(const char*bad:{"bad\x01","\x7f","\xc2\x80","\xc0\x80","\xed\xa0\x80","\xf4\x90\x80\x80","\xff","\xe2\x82"})
  assert(!parseRow(start+bad+end).known);
 std::string maxRow=start;
 for(size_t n:{63,47,63,79,127})maxRow+=std::string(n,'a')+"\t";
 maxRow+="2026-12-12 23:59\n";assert(maxRow.size()==419&&parseRow(maxRow).known);
 assert(!parseRow(start+std::string(64,'b')+end).known&&!parseRow(start+"a"+maxRow.substr(start.size())).known);
 assert(!target("Camera",std::string(128,'s').c_str()).known);
 std::string many=line;
 for(int i=0;i<255;i++){
  char addr[24];snprintf(addr,sizeof addr,"02:01:00:00:00:%02X\tB",i);
  many+=addr+end;
 }
 assert(parseRow(many).known&&!parseRow(many+"02:01:00:00:00:FF\tB"+end).known);
 // The mock build never reads a local inventory, even with field.live enabled.
 const uint8_t sample[]={2,70,1,151,12,46};
 assert(!inventory::lookup(sample,false).known&&!inventory::lookup(key,true).known);
 r=inventory::lookup(sample,true);
 assert(r.known&&!strcmp(r.vendor,"Hikvision")&&device::kind(r)==device::Camera);
 r.known=false;assert(device::kind(r)==device::Unknown);
}
static void tokenChecks(){
 using device::token;
 assert(token("SSH 22, CHAMCONG 5001, HTTP 80","CHAMCONG")==5001);
 assert(token(" CAM 24  , HTTP 80","CAM")==24&&token("IPP 631","IPP")==631);
 assert(token("CAM 1","CAM")==1&&token("CHAMCONG 65535","CHAMCONG")==65535);
 for(const char*s:{"","CAM","CAM ","CAM  1","CAM +1","CAM -1","CAM 0","CAM 01","CAM 65536",
  "CAM 9999999999999","CAM 1.0","CAM 1x","CAM 1 HTTP 80","CAM 1, CAM 1","CAM 1,CAM 2","CAM 1,CAM",
  "CAM 0, CAM 1","X-CAM 1","CAMERA 1","cam 1","CAM\t1","CAM 1\n"})
  assert(!token(s,"CAM"));
 assert(!token("IPP 631, IPP 631","IPP")&&!token("CHAMCONG 321, CHAMCONG 5001","CHAMCONG"));
 assert(device::cameraBrand("hikvision")==0&&device::cameraBrand("Dahua")==1&&device::cameraBrand("AXIS")==2);
 assert(device::cameraBrand("Unknown")==-1);
}
static void reset(View page=HOME){
 m.asleep=false;m.set(HOME);
 assert(device::pending.index<0&&!device::fromScanner&&field.page==Field::Off&&!field.watch);
 if(page!=HOME)m.set(page);
 requests.clear();
}
static void only(const char*command){
 assert(requests.size()==1&&requests.front()==command);
}
static void singleTarget(){
 auto printer=target("Máy in","HTTP 80, IPP 631","Canon");
 auto clock=target("Máy chấm công","CHAMCONG 5001");
 for(bool automatic:{false,true}){
  reset(automatic?HOME:IPSCAN);
  assert(device::launch(printer,host,automatic)&&m.page==PRINTER);
  assert(field.printerMode==Field::OverLan&&!field.selectSinglePrinter&&device::fromScanner!=automatic);
  only("printer 192.168.1.45");
  reset(automatic?HOME:IPSCAN);
  assert(device::launch(clock,host,automatic)&&m.page==ATTENDANCE);
  assert(field.printerMode==Field::OverLan&&field.tcpPort==5001&&!strcmp(field.printInput.address,host));
  only("clockin 192.168.1.45 5001");
 }
 reset();
 for(const char*bad:{"","192.0.2.1","172.32.1.5","169.254.1.1","127.0.0.1","10.1.1.0","10.1.1.255","10.01.1.5","10.0.0.1:80"}){
  assert(!device::launch(clock,bad,false)&&!device::launch(printer,bad,true));
 }
 assert(!device::launch(Record{},host,false)&&!device::launch(target("Máy tính","IPP 631"),host,true));
 assert(requests.empty()&&m.page==HOME);
 for(const char*bad:{"","IPP 80","IPP 631, IPP 632","ipp 631"}){
  reset();auto r=target("Máy in",bad);
  assert(!device::launch(r,host,true)&&device::launch(r,host,false));
  assert(m.page==PRINTER&&field.printerMode==Field::Setup&&!strcmp(field.printInput.address,host)&&requests.empty());
 }
 for(const char*bad:{"","TCP 5001","CHAMCONG 0","CHAMCONG 65536","CHAMCONG 1,CHAMCONG 2"}){
  reset();assert(device::launch(target("Máy chấm công",bad),host,false));
  assert(m.page==ATTENDANCE&&field.printerMode==Field::Setup&&!field.tcpPort&&requests.empty());
 }
}
static void descriptor(const char*address,int index=0,const char*status="ok"){
 // Publish a synthetic F6 descriptor, in the temporary test directory only.
 int fd=open("state.part",O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0600);
 assert(fd>=0);
 assert(dprintf(fd,"F6 %llu camera %s %d\nCamera\n%s\nJPEG\nLAN\nThông tin\nXem ảnh\n",
                (unsigned long long)fieldTime(),status,index,address)>0);
 assert(!close(fd)&&!rename("state.part",field.stateFile));
 field.check=0;field.pulse=fieldTime()+5000;
 assert(field.poll(m.page,fieldTime()));device::pending.onReply();render();
}
static void rejectProfile(bool back){
 assert(device::mismatch&&field.page==Field::Off&&field.received&&!field.watch);
 assert(field.current.status==Field::Error&&!*field.current.rows[2]);
 field.check=0;
 assert(!field.poll(m.page,fieldTime())&&!device::pending.onReply());
 fieldTap(222,150);
 assert(device::mismatch&&m.page==CAMERA&&!field.watch);
 fieldTap(back?30:228,back?22:285);
 assert(!device::mismatch&&m.page==IPSCAN);
 assert(requests.size()==2&&requests[0]=="camera 0"&&requests[1]=="close");
}
static void cameraChecks(){
 reset();
 for(const char*bad:{"CAM 0","CAM 25","CAM 1, CAM 1","CAM x","HTTP 80",""})
  assert(!device::launch(target("Camera IP",bad),host,true));
 assert(requests.empty());
 auto manual=target("Camera","HTTP 80, RTSP 554","Hikvision");
 assert(device::launch(manual,host,false)&&field.camera.brand==0&&!strcmp(field.camera.address,host));
 assert(!*field.camera.user&&!*field.camera.password&&!field.watch);only("brand 0");
 const auto profile=target("Camera IP","CAM 1");
 for(const char*addr:{"192.168.1.45 · HTTP","192.168.1.45 · HTTPS","192.168.1.45:8443 · HTTPS","192.168.1.45:65535 · HTTP"}){
  reset(IPSCAN);assert(device::launch(profile,host,false)&&m.page==CAMERA);
  only("camera 0");assert(!field.watch&&!device::pending.onReply());
  descriptor(addr,0,"busy");fieldTap(200,274);fieldTap(430,287);only("camera 0");assert(device::pending.index==0);
  descriptor(addr);
  assert(field.watch&&requests.size()==2&&requests[1]=="view 0"&&device::pending.index<0);
  assert(!*field.camera.password&&!*field.camera.user&&!*field.camera.draft);
  assert(!device::pending.onReply()&&requests.size()==2);
 }
 reset();assert(device::launch(target("Camera","CAM 24"),host,true));only("camera 23");
 descriptor("192.168.1.45:8080 · HTTP",23);
 assert(field.watch&&requests.size()==2&&requests[1]=="view 23");
 for(const char*addr:{"192.168.1.46 · HTTP","192.168.1.450 · HTTP","192.168.1.45:0 · HTTP",
                       "192.168.1.45:65536 · HTTPS","192.168.1.45: · HTTPS","192.168.1.45:abc · HTTP",
                       "192.168.1.45 · RTSP","192.168.1.45 · HTTPS/","192.168.1.45:80/path · HTTP",""}){
  reset();assert(device::launch(profile,host,true));descriptor(addr);
  rejectProfile(false);
 }
 reset();assert(device::launch(profile,host,true));descriptor("192.168.1.45 · HTTP",1);
 rejectProfile(true);
 reset();assert(device::launch(profile,host,true));descriptor("192.168.1.45 · HTTP",0,"error");
 assert(!field.watch);only("camera 0");
 reset();assert(device::launch(profile,host,true));m.asleep=true;
 assert(!device::pending.onReply()&&device::pending.index<0);only("camera 0");
 reset();assert(device::launch(profile,host,true));m.set(MENU);
 assert(device::pending.index<0&&!device::pending.onReply()&&!field.watch);
}
static Touch finger;
static void tap(int x,int y){
 for(int i=0;i<4;i++)finger.sample(1,x,y);
 for(int i=0;i<4;i++)finger.sample(0);
 render();
}
static void demoChecks(){
 reset();illustrationOnly=true;m.set(MENU);
 for(int i=0;i<4;i++)finger.sample(0);
 tap(325,24);assert(m.page==IPSCAN);
 for(int i:{3,5,9,10,11,12}){
  ipscan::demo(i);assert(!ipscan::choice());
  tap(350,287);assert(m.page==IPSCAN&&requests.empty());
 }
 for(int i:{6,7,8}){
  ipscan::demo(i);assert(ipscan::choice());render();
  tap(350,287);
  assert(m.page==(i==6?CAMERA:i==7?PRINTER:ATTENDANCE));
  assert(device::fromScanner&&m.page==device::destination&&!ipscan::state.details.known);
  if(i==6)assert(!strcmp(field.camera.address,"192.0.2.46")&&field.camera.brand==0);
  else{
   assert(field.printerMode==Field::OverLan);
   assert(!strcmp(field.printInput.address,i==7?"192.0.2.82":"192.0.2.114"));
   if(i==8)assert(field.tcpPort==5001);
  }
  tap(32,24);assert(m.page==IPSCAN&&!device::fromScanner&&requests.empty());
 }
}
}
int main(){
 field.live=true;field.stateFile="state";field.picFile="frame";field.reportFile="pc";
 field.photoFile="photo";field.imageFile="image";top.file="top";wallpaper.file="wall";
 illustrationOnly=false;m=Model{};m.set(HOME);
 inventoryChecks();tokenChecks();singleTarget();cameraChecks();demoChecks();
 puts("PASS linked inventory validation, exact tokens, one-target IPC, camera descriptors, scanner routes and offline demo");
}
