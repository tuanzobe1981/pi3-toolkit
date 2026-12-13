#pragma once
// Single use per rendered frame. Compare control state, not animated pixels.
// Never retain copies of form contents, PINs or terminal text in this token.
struct SharedFrame {
 bool valid=false;
 Ms captured=0,contact=0,entered=0;
 View page=BOOT;
 unsigned app=0,panel=0;
 bool appBusy=false;
 int subview=0;
 char network[sizeof wifiState.state]{};
 static int layout(){
  switch(m.page){
   case IMPORT:return (transfer.ok?1:0)|(transfer.info.ttl?2:0);
   case WIFI:return (confirmNetwork?1:0)|(entry.submitted?2:0);
   case KEYPAD:return (entry.naming?1:0)|(entry.revealUntil?2:0);
   case SHARE:case TERMINAL:
    return (apps::pad?1:0)|(apps::publish?2:0)|(apps::confirm<<2);
   case FILES:return int(fm.view);
   case CAMERA:return int(field.camera.edit);
   case PRINTER:case ATTENDANCE:return int(field.printInput.edit);
   case CONNECT:return int(panelNow);
   case SAVED:return savedWifi.waiting?-2:savedWifi.ask;
   default:return 0;
  }
 }
 void remember(){
  valid=true;captured=m.now;contact=m.touched;entered=m.entered;page=m.page;
  app=apps::version;panel=revision;appBusy=apps::busy;
  subview=layout();
  if(page==WIFI)memcpy(network,wifiState.state,sizeof network);
 }
 bool consume(){
  bool same=valid&&m.now>=captured&&m.now-captured<3000&&contact==m.touched&&entered==m.entered&&
   page==m.page&&subview==layout()&&(!apps::app(page)||(app==apps::version&&appBusy==apps::busy))&&
   (page!=CONNECT||panel==revision)&&(page!=WIFI||!memcmp(network,wifiState.state,sizeof network));
  valid=false;
  return same;
 }
};
static SharedFrame shared;
