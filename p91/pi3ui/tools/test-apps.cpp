#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST) || !defined(PI3_AI_TEST)
#error "Mock only"
#endif
#define main applicationMain
#include "../main.cpp"
#undef main
#include <cassert>
bool catchField(bool,const char*){return false;}
int main(){
 m.set(MENU);assert(hit(237,283)==OPEN_TERMINAL);act(OPEN_TERMINAL,0);assert(m.page==TERMINAL);
 assert(apps::sock<0&&apps::child<0);
 char response[]="H 1 127 2 0 1\ninput\trun\tPRIVATE\ntext\t\tCommand not found\nbutton\tclear\tXóa";
 assert(apps::ui.parse(response));render();
 captureAI(TERMINAL,true);assert(!strcmp(aiui::app,"terminal")&&strstr(aiui::facts,"cmd=1,rc=127,issue=2")&&!strstr(aiui::facts,"PRIVATE"));
 assert(terminal::key(KEY_U,0,true));assert(!*apps::ui.edit);
 apps::tap(142,75);assert(apps::pad);render();apps::tap(25,122);apps::tap(368,281);
 assert(!apps::pad&&!strcmp(apps::ui.edit,"q"));assert(terminal::key(KEY_U,0,true));
 assert(terminal::key(KEY_A,'a',false));assert(!strcmp(apps::ui.edit,"a"));
 assist::start();assert(assist::ui.items[0]==assist::Suggest);
 assist::agree();assert(assist::ui.phase==assist::CommandPreview);
 assist::act(assist::Exit);assert(!strcmp(apps::ui.edit,"a"));
 assist::start();assist::agree();assist::ui.shown=assist::ui.chars;
 assist::agree();assert(assist::ui.phase==assist::Off&&!strcmp(apps::ui.edit,"uname -a")&&!apps::busy);
 apps::tap(39,17);assert(m.page==MENU&&!apps::ui.edit[0]);
 act(hit(38,280),38);assert(m.page==EXTRAS);render();
 assert(hit(80,105)==OPEN_SHARE&&hit(364,121)==OPEN_USB_LIST);
 assert(hit(80,205)==OPEN_CALENDAR&&hit(364,210)==OPEN_CALC);
 act(hit(80,105),80);assert(m.page==SHARE);
 char screen[]="H 0 -1 0 0 0\nsecret\tsignin\t\npair\tpublishpi|publishusb\tShare|USB";
 assert(apps::ui.parse(screen));
 assert(apps::key(KEY_J,'j',false));render();captureAI(SHARE,true);assert(!strcmp(aiui::facts,"screen=28,busy=0,failed=0"));
 apps::tap(353,118);assert(apps::confirm==2&&!apps::publish);apps::tap(45,258);assert(!apps::confirm);
 apps::tap(40,24);assert(m.page==EXTRAS&&!apps::ui.edit[0]);
 act(hit(380,90),380);assert(m.page==CONNECT&&phone::panelNow==phone::Usb);
 char malformed[]="H 1 256 0 0 0\ninput\trun\t";assert(!apps::ui.parse(malformed));
 phone::tap(33,23);phone::tap(33,23);act(hit(120,205),120);render();assert(m.page==CALENDAR);
 captureAI(CALENDAR,true);assert(!strcmp(aiui::app,"calendar"));
 m.set(CALC);render();captureAI(CALC,true);assert(!strcmp(aiui::app,"calc"));
 m.set(CAMERA);cameraHomeTap(381,29);assert(m.page==CAMIP);render();camip::tap(32,24);assert(m.page==CAMERA);
 m.set(HOME);camerabar::reset();assert(hit(224,17)==NONE);
 uint8_t mac[]={2,70,1,151,12,46};uint32_t model=0xc0a85b27;
 camerabar::identify({},model,mac,false);assert(camerabar::badge==camerabar::UnknownIP);
 assert(hit(229,18)==CAM_BADGE);render();act(CAM_BADGE,230);
 assert(m.page==CAMIP&&camip::session.stage==camip::Found);camip::tap(29,24);
 assert(m.page==HOME&&camerabar::badge==camerabar::UnknownIP&&camerabar::address==model&&plug::attached);
 camerabar::identify({},model,mac,true);
 assert(camerabar::badge==camerabar::VideoHint);render();
 act(CAM_BADGE,230);assert(m.page==CAMIP);camip::tap(41,285);
 assert(m.page==HOME&&camerabar::badge==camerabar::VideoHint&&camerabar::address==model);
 act(CAM_BADGE,230);assert(camerabar::lost(m.now));
 assert(camip::session.stage==camip::NoCable&&!camip::session.candidate);
 assert(camerabar::badge==camerabar::Hidden&&!camerabar::address&&!plug::attached);
 camip::tap(39,23);assert(m.page==HOME);
 camerabar::identify(inventory::sample(mac),model,mac,false);render();assert(camerabar::badge==camerabar::Identified);
 act(CAM_BADGE,232);assert(m.page==CAMERA&&!strcmp(device::preset,"192.168.91.39"));
 camerabar::lost(m.now);assert(camerabar::badge==camerabar::Hidden&&!camerabar::address&&!device::preset[0]);
 m.set(HOME);mac[4]=13;mac[5]=82;camerabar::identify(inventory::sample(mac),model,mac,false);
 assert(camerabar::badge==camerabar::Hidden);
 puts("PASS apps: menu, Terminal, safe AI hints, authenticated share, USB shortcut, calendar, calculator and camera entry");
}
