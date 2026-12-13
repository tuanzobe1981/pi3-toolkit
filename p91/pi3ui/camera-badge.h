#pragma once
// Bind the badge to the current cable session. An announcement is never a credential or launch request.
namespace camerabar {
static bool automatic=false,watched=false;
static hello::Listener helloInput;
static uint32_t address=0;
static uint8_t matched[6]{};
static bool wasHello=false;
inline void reset(){
 badge=Hidden;address=0;automatic=watched=wasHello=false;memset(matched,0,6);helloInput.stop();
}
inline bool hasCable(){
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
 int f=::open("/sys/class/net/eth0/carrier",O_RDONLY|O_NONBLOCK|O_CLOEXEC);
 if(f<0)return false;
 char mark=0;bool result=read(f,&mark,1)==1&&mark=='1';::close(f);return result;
#else
 return true;
#endif
}
inline void attach(Ms now){
 reset();badge=Checking;automatic=true;
 camip::begin();
 (void)now;
}
inline void entered(View origin){
 if(origin==HOME&&automatic){
  automatic=false;camip::fromPage=HOME;
  if(camip::active()||camip::session.stage==camip::Found)return;
 }
 camip::open(origin);
 if(origin==HOME&&address&&hasCable()){
  camip::session.stage=camip::Found;camip::session.candidate=address;
  memcpy(camip::session.candidateMac,matched,6);
 }
}
inline void leave(){
 // A lead inserted while this screen was open was not seen by the home watcher.
 // Consume it once, including when the user stopped the 60 s session.
 bool connected=hasCable();
 if(camip::session.stage!=camip::Confirm||!connected)plug::attached=connected;
 if(!connected||(camip::session.stage!=camip::Found&&badge!=Identified))reset();
 helloInput.stop();watched=false;camip::close();
}
inline void cancel(){
 if(!automatic)return;
 camip::close();reset();
}
inline void identify(const inventory::Record&r,uint32_t ip,const uint8_t*mac,bool broadcast){
 if(!ip||!mac)return;
 auto kind=device::kind(r);
 if(kind==device::Printer||kind==device::Clock){
  if(camip::session.stage==camip::Found)camip::session.finish(camip::Other);
  reset();return;
 }
 address=ip;memcpy(matched,mac,6);
 badge=kind==device::Camera?Identified:broadcast?VideoHint:UnknownIP;
}
inline bool lost(Ms now){
 if(m.page==CAMIP&&camip::session.stage==camip::Found){
  camip::session.finish(camip::NoCable);plug::attached=false;reset();
 }else{
  if(m.page==CAMERA)device::preset[0]=0;
  plug::cableDown(now);
 }
 return true;
}
inline bool step(Ms now){
 auto&session=camip::session;
 auto old=badge;
 if(automatic&&(!plug::run.running()||plug::run.route!=plug::Route::Wire||plug::run.conflict)){
  cancel();return old!=badge;
 }
 if(!automatic&&(m.page!=CAMIP||session.stage==camip::Found)){
  static Ms next=0;
  if((badge!=Hidden||session.stage==camip::Found)&&now>=next){
   next=now+400;if(!hasCable())return lost(now);
  }
  if(m.page!=CAMIP)return badge!=old;
 }
 if(session.stage==camip::Listening){
  if(!watched){helloInput.begin(session.line.index);watched=true;wasHello=false;}
  helloInput.poll();
  session.videoIP=helloInput.matches(helloInput.source)?helloInput.source:0;
 }
 bool dirty=camip::poll(now);
 if(session.stage==camip::Listening||session.stage==camip::Found){
  if(session.candidate&&watched)wasHello=helloInput.matches(session.candidate);
  if(session.stage==camip::Found&&session.candidate){
   if(address!=session.candidate||memcmp(matched,session.candidateMac,6)){
    auto info=camip::validMac(session.candidateMac)?inventory::lookup(session.candidateMac,false):inventory::Record{};
    identify(info,session.candidate,session.candidateMac,wasHello);
   }
  }else if(session.stage==camip::Listening){badge=Checking;address=0;}
 }else if(session.stage!=camip::Confirm||automatic){
  if(!automatic||session.stage==camip::Shared||session.stage==camip::Changed||session.stage==camip::NoCable)badge=Hidden;
  address=0;
 }else if(badge==Checking){
  if(hasCable())plug::attached=true;
  reset();
 }
 if(session.stage!=camip::Listening&&watched){helloInput.stop();watched=false;}
 return dirty||badge!=old;
}
inline void complete(const inventory::Record&r){
 if(!automatic)return;
 automatic=false;
 if(plug::run.conflict||!plug::attached){reset();}
 else if(plug::monitor.why==plug::Ready&&device::kind(r)==device::Camera)
  identify(r,plug::monitor.host,plug::monitor.mac,false);
 else if(badge==Checking||device::kind(r)==device::Printer||device::kind(r)==device::Clock)reset();
 helloInput.stop();watched=false;camip::close();
}
inline void connection(){
 if(!hasCable()){reset();return;}
 if(badge==Identified&&address){
  char ip[16];ipscan::textIP(address,ip);
  m.set(CAMERA);strcpy(device::preset,ip);return;
 }
 if(badge!=Hidden)m.set(CAMIP);
}
}
