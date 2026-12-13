#pragma once
#include <stdlib.h>
#include "canvas.h"
#include <time.h>
#include "BootXp.h"
using Ms=uint64_t;
enum View {BOOT,HOME,SYSINFO,MENU,UTILITIES,SETTINGS,WIFI,DISPLAY,AUDIO,SPEED,TRIAL,NETLIST,KEYPAD,VERIFY_WIFI,IMPORT,FILES,SAVED,LAN,CAMERA,PC,WIFI_TEST,PHOTO,PRINTER,ATTENDANCE,IPSCAN,USBINFO,AIMENU,TERMINAL,SHARE,EXTRAS=30,CALENDAR,CALC,CAMIP,CONNECT};
static constexpr const char* ids[]={"boot","home","system","menu","utilities","settings","wifi","display","audio","speed","trial","networks","keyboard","verify","import","files","saved","network","camera","pc","wifi-test","photo","printer","attendance","ipscan","usbinfo","ai","terminal","share","unused","extras","calendar","calc","camip","connect"};
#include "modes.h"
static char clockText[6]="--:--";
static bool hwLight=false;
static bool illustrationOnly=false;
static bool workingScan=false;
static void netSymbol(int,int,Color);
#include "wifi-screen.h"
#include "transfer.h"
#include "system-info.h"
#ifndef PI3UI_FAKE_SPI
#include "field-direct.h"
#endif
#include "field-ipc.h"
static void fileChange(View,View);
inline void captureAI(View);
struct Model {
 View page=BOOT,settingsFrom=UTILITIES,displayFrom=SETTINGS,audioFrom=SETTINGS,lanFrom=MENU,wifiFrom=SETTINGS,importFrom=FILES;
 int bright=85,volume=55,sleepChoice=1,compat=1;
 bool speaker=true,changed=false,asleep=false;
 Ms now=0,entered=0,touched=0,changedAt=0;
 void set(View v){
   if(page!=v)captureAI(page);
   if(page!=v&&(v==SYSINFO||page==SYSINFO))sysInfo=SystemInfo{};
   if(page!=v)field.changePage(page,v);
   if(page==SAVED&&v!=SAVED)savedWifi=SavedList{};
   if(inLocal(page)&&!inLocal(v))entry.leave();
   if(v==IMPORT&&page!=IMPORT)importFrom=(page==PC||page==PHOTO||page==UTILITIES)?page:FILES;
   if(v==WIFI&&(page==WIFI_TEST||page==SETTINGS||page==CONNECT))wifiFrom=page;
   if(page==IMPORT&&v!=IMPORT){
     transfer.send("close");transfer.send("leave");transfer.clear();
   }
   if(v==IMPORT&&page!=IMPORT){
     transfer.clear();transfer.send("ping 0");transfer.send("open");
   }
   if(v==SETTINGS&&(page==HOME||page==UTILITIES))settingsFrom=page;
   if(v==LAN&&(page==UTILITIES||page==MENU))lanFrom=page;
   if(v==DISPLAY&&(page==UTILITIES||page==SETTINGS))displayFrom=page;
   if(v==AUDIO&&(page==UTILITIES||page==SETTINGS))audioFrom=page;
   if(v==SPEED&&page==DISPLAY){speed.choose(speed.saved);}
   if(v==WIFI){confirmNetwork=false;requestFailed=false;}
   auto old=page;page=v;entered=touched=now;fileChange(old,v);
 }
 void tick(Ms ms){
   now=ms;
   if(inLocal(page)&&now-touched>=90000){Ms lastTouch=touched;set(WIFI);touched=lastTouch;}
   if(page==TRIAL&&speed.expire(now)){set(SPEED);return;}
   if(!asleep&&page==HOME&&!workingScan&&sleepSeconds[sleepChoice]>0&&
      now-touched>=Ms(sleepSeconds[sleepChoice])*1000){
    asleep=true;entry.revealUntil=0;

   }
 }
};
static Model m;
static void bootTile(int x,int y,int w,int h,const Color* p){
 if(y>=284&&x>300)return;
 tile(x,y,w,h,p);
}
static xp_boot::Screen xp(bootTile);
static void startArt(){
 box(0,0,W,H,0);xp.begin();txt(464,295,3,"Raspberry Pi 3",white,1);
}
static void netSymbol(int x,int y,Color c){
 for(int r=6;r<=14;r+=4)for(int k=-12;k<=12;k++){
  float a=k*.073f;disc(x+int(roundf(r*sinf(a))),y-int(roundf(r*cosf(a))),1,c);
 }
 disc(x,y,2,c);
}
#include "home.h"
#include "menus.h"
#include "ip-scanner.h"
#include "camera-direct-ip.h"
#include "camera-hello.h"
#include "direct-watch.h"
#include "camera-badge.h"
#include "system-page.h"
#include "transfer-view.h"
#include "file-page.h"
#include "field-view.h"
#include "ai-menu.h"
#include "apps.h"
#include "calendar-calc.h"
#include "ai-context.h"
#include "connect-center.h"
static void fileChange(View old,View v){
 if(old!=v&&v==CONNECT)phone::enter(old);
 if(old!=v&&(old==TERMINAL||old==SHARE))apps::leave();
 if(old!=v&&(v==TERMINAL||v==SHARE))apps::start(old);
 if(old!=v&&(v==CALENDAR||v==CALC))pocket::open(v);
 if(old==HOME&&v!=HOME){if(v!=CAMIP)camerabar::cancel();plug::cancel();plug::note=plug::Idle;}
 if(old==USBINFO&&v!=USBINFO)usbpage::info=usbinfo::Info{};
 if(old==AIMENU&&v!=AIMENU)aiui::close();
 if(v==AIMENU&&old!=AIMENU)aiui::open(old);
 device::leaving(old,v);
 if(old==CAMIP&&v!=CAMIP)camerabar::leave();
 if(v==CAMIP&&old!=CAMIP)camerabar::entered(old);
 if(old==IPSCAN&&v!=IPSCAN)ipscan::close();
 if(v==IPSCAN&&old!=IPSCAN)ipscan::open(old);
 if(old==PHOTO&&v!=PHOTO)nature::closeView();
 if(old==FILES&&v!=FILES)fm.clear();
 if(v==FILES&&old!=FILES)fm.begin();
}
static void render(){
 switch(m.page){
  case CONNECT:phone::draw();break;
  case TERMINAL:case SHARE:apps::draw();break;
  case CALENDAR:case CALC:pocket::draw();break;
  case CAMIP:camip::draw();break;
  case EXTRAS:menu(true);break;
  case AIMENU:aiui::draw();break;
  case IPSCAN:ipscan::draw();break;case USBINFO:usbpage::draw();break;
  case HOME:home();plug::status();break;case SYSINFO:systemPage();break;case MENU:menu(false);break;case UTILITIES:menu(true);break;
  case DISPLAY:displaySettings();break;case AUDIO:audioSettings();break;case SPEED:speedSettings();break;case TRIAL:trial();break;
  case SETTINGS:settings();break;case WIFI:wifi();break;
  case FILES:fm.draw();break;
  case SAVED:savedWifi.draw();break;
  case LAN:case CAMERA:case WIFI_TEST:case PC:case PHOTO:case PRINTER:case ATTENDANCE:fieldView();break;
  case IMPORT:importView();break;
  case NETLIST:networkList();break;case KEYPAD:keyboard(m.now);break;
  case VERIFY_WIFI:verifyWifi();break;
  case BOOT:xp.frame(uint32_t(m.now%1250));break;
 }
}
