#pragma once
enum Hit {NONE,OPEN_CONNECT,OPEN_USB_LIST,CAM_BADGE,OPEN_EXTRAS,OPEN_CALENDAR,OPEN_CALC,OPEN_TERMINAL,OPEN_SHARE,APP_TAP,OPEN_AI,AI_TAP,RECHECK_USB,OPEN_IPSCAN,IPSCAN_TAP,SEE_SAVED,SV_REFRESH,SV_ROW0,SV_ROW1,SV_ROW2,SV_PREV,SV_NEXT,SV_YES,SV_NO,FILE_TAP,FIELD_TAP,OPEN_PHOTOS,OPEN_RECEIVE,OPEN_PRINTER,OPEN_ATTENDANCE,OPEN_FILES,OPEN_LAN,OPEN_WIFI_TEST,OPEN_CAMERA,OPEN_PC,OPEN_UTILITIES,TEST_SOUND,TRANSFER,BACK,OPEN_SYSINFO,OPEN_MENU,OPEN_SETTINGS,OPEN_WIFI,SPEAKER,
 DOWN_LIGHT,UP_LIGHT,BRIGHTNESS,DOWN_VOL,UP_VOL,VOLUME,
 GO_HOME,OPEN_DISPLAY,OPEN_AUDIO,OPEN_SPEED,SLEEP0,SLEEP1,SLEEP2,SLEEP3,SLEEP4,
 RATE0,RATE1,RATE2,RATE3,RATE4,RATE5,RATE_BASE,START_TRIAL,KEEP_TRIAL,CANCEL_TRIAL,
 OPEN_AP,CONFIRM_AP,CANCEL_AP,STOP_AP,LOCAL_WIFI,RESCAN,NAME_ENTRY,NET_PREV,NET_NEXT,
 NET_0,NET_1,NET_2,REVEAL,JOIN_WIFI,EDIT_WIFI,KEY_FIRST,KEY_LAST=KEY_FIRST+32};
static Hit hit(int x,int y){
 if(x<0||x>=480||y<0||y>=320)return NONE;
 if(m.page==AIMENU)return AI_TAP;
 if(m.page==CONNECT||m.page==CAMIP||m.page==CALENDAR||m.page==CALC||m.page==TERMINAL||m.page==SHARE)return APP_TAP;
 if(m.page==EXTRAS){
  if(y<54)return x<123?BACK:x>=405?GO_HOME:x>=250&&x<400?OPEN_IPSCAN:x>=126&&x<242?OPEN_AI:NONE;
  if(y>=264&&y<316)return x>=325?OPEN_MENU:x<155?OPEN_UTILITIES:x>=160&&x<320?OPEN_TERMINAL:NONE;
  if(y<61||y>=257||x<10||x>=470)return NONE;
  if(x>=184&&x<296)return OPEN_CONNECT;
  if((x>=176&&x<304)||(y-61)%102>=94)return NONE;
  return y<163?(x<240?OPEN_SHARE:OPEN_USB_LIST):(x<240?OPEN_CALENDAR:OPEN_CALC);
 }
 if(m.page==MENU||m.page==UTILITIES){
  if(y>=264&&y<316&&x>=160&&x<320)return OPEN_TERMINAL;
 }
 if((m.page==MENU||m.page==UTILITIES)&&x>=126&&x<242&&y>=5&&y<49)return OPEN_AI;
 if(m.page==USBINFO){
  if(y<54&&(x<123||x>=405))return GO_HOME;
  return (x>=10&&x<470&&y>=264&&y<312)?RECHECK_USB:NONE;
 }
 if(m.page==IPSCAN)return IPSCAN_TAP;
 if((m.page==MENU||m.page==UTILITIES)&&x>=250&&x<400&&y>=5&&y<49)return OPEN_IPSCAN;
 if(m.page==FILES)return FILE_TAP;
 if(m.page==LAN||m.page==WIFI_TEST||m.page==CAMERA||m.page==PC||m.page==PHOTO||m.page==PRINTER||m.page==ATTENDANCE)return FIELD_TAP;
 if(m.page==HOME&&!m.asleep){
  auto k=phone::at(x,y);
  if(k==phone::Phone)return OPEN_CONNECT;
  if(k==phone::Paper)return OPEN_PRINTER;
  if(k==phone::Disk)return OPEN_USB_LIST;
 }
 if(m.page==HOME&&!m.asleep&&x>=206&&x<266&&y<43&&camerabar::badge!=camerabar::Hidden)return CAM_BADGE;
 if(m.page==HOME)return y>=252&&y<310&&x>=145&&x<335?OPEN_MENU:NONE;
 if(m.page==BOOT||m.asleep)return NONE;
 if(m.page==TRIAL){
   if(y>=248&&y<311){
     if(x>=10&&x<230)return CANCEL_TRIAL;
     if(x>=240&&x<470&&speed.canKeep(m.now))return KEEP_TRIAL;
   }
   return NONE;
 }
 if(m.page==KEYPAD){
   if(y<49&&x<94)return BACK;
   if(y<49&&x>=389&&!entry.naming)return REVEAL;
   int k=keyAt(x,y);return k<0?NONE:Hit(KEY_FIRST+k);
 }
 if((m.page==MENU||m.page==UTILITIES)&&y<54&&x>=405)return GO_HOME;
 if(y<54&&x<123)return BACK;
 if(m.page==SAVED){
  if(savedWifi.waiting)return NONE;
  if(savedWifi.ask>=0)return y>=248&&y<312?(x<230?SV_NO:SV_YES):NONE;
  if(y<54&&x>=375)return SV_REFRESH;
  if(savedWifi.error)return NONE;
  if(y>=62&&y<245&&x>=260&&x<471&&(y-62)%61<56&&savedWifi.page*3+(y-62)/61<savedWifi.count)
    return Hit(SV_ROW0+(y-62)/61);
  if(y>=248&&y<312){
   if(x<=120&&savedWifi.page)return SV_PREV;
   if(x>=358&&savedWifi.page+1<savedWifi.pages())return SV_NEXT;
  }
  return NONE;
 }
 if(m.page==IMPORT)return y>=247&&y<312&&x>=8&&x<472&&transfer.ok?TRANSFER:NONE;
 if(m.page==NETLIST){
  if(y<54&&x>=367&&!entry.scanPending)return RESCAN;
  if(x>=8&&x<=472&&y>=64&&y<244){
   int row=(y-64)/60;
   if((y-64)%60<55&&entry.page*3+row<entry.count)return Hit(NET_0+row);
  }
  if(y>=250&&y<=312){
   if(x>=8&&x<=194)return NAME_ENTRY;
   if(x>=203&&x<=277&&entry.page>0)return NET_PREV;
   if(x>=400&&x<=474&&entry.page+1<entry.pages())return NET_NEXT;
  }
  return NONE;
 }
 if(m.page==VERIFY_WIFI){
  if(y>=249&&y<310){
   if(x>=8&&x<=201)return EDIT_WIFI;
   if(x>=211&&x<471)return JOIN_WIFI;
  }
  return NONE;
 }
 if(y<54&&x>=405&&(m.page==SETTINGS||m.page==WIFI||m.page==AUDIO||m.page==DISPLAY||m.page==SPEED))return GO_HOME;
 if(m.page==MENU||m.page==UTILITIES){
  if(y>=264&&y<316&&x>=9&&x<471&&(x<155||x>=325))return m.page==MENU?(x<155?OPEN_EXTRAS:OPEN_UTILITIES):(x<155?OPEN_MENU:OPEN_EXTRAS);
  if(y<61||y>=257||(y-61)%102>=94||x<9||x>=471||(x-9)%157>=148)return NONE;
  int i=(y-61)/102*3+(x-9)/157;
  const Hit first[]={OPEN_LAN,OPEN_WIFI_TEST,OPEN_CAMERA,OPEN_PC,OPEN_FILES,OPEN_PHOTOS};
  const Hit next[]={OPEN_SYSINFO,OPEN_AUDIO,OPEN_SETTINGS,OPEN_RECEIVE,OPEN_PRINTER,OPEN_ATTENDANCE};
  return m.page==MENU?first[i]:next[i];
 }else if(m.page==SETTINGS){
  if(x>=8&&x<=472&&y>=62&&y<309){
   int k=(y-62)/84;
   if(k<3&&(y-62)%84<80)return k==0?OPEN_WIFI:k==1?OPEN_DISPLAY:OPEN_AUDIO;
  }
 }else if(m.page==DISPLAY||m.page==AUDIO){
  bool lamp=m.page==DISPLAY;
  if(y>=94&&y<155){
   if(x<=79)return lamp?DOWN_LIGHT:DOWN_VOL;
   if(x>=401)return lamp?UP_LIGHT:UP_VOL;
   return lamp?BRIGHTNESS:VOLUME;
  }
  if(lamp){
   if(y>=188&&y<242&&x>=10&&x<470&&(x-10)%93<88)return Hit(SLEEP0+(x-10)/93);
   if(y>=248&&y<312&&speed.available)return OPEN_SPEED;
  }else if(x>=10&&x<470){
   if(y>=163&&y<231)return SPEAKER;
   if(y>=255&&y<314&&m.volume&&m.speaker&&!entry.diagnostic)return TEST_SOUND;
  }
 }else if(m.page==SPEED){
  if(x>=10&&x<470&&(x-10)%155<149&&y>=100&&y<207&&(y-100)%57<50){
   int i=3*((y-100)/57)+(x-10)/155;
   if(i<=indexHz(speed.saved)+1)return Hit(RATE0+i);
  }
  if(y>=253&&y<311){
    if(x>=10&&x<189)return RATE_BASE;
    if(x>=199&&x<470&&speed.selected!=speed.saved)return START_TRIAL;
  }
 }else if(m.page==WIFI&&y>=188&&y<242&&x>=10&&x<470&&!confirmNetwork&&!entry.submitted&&!entry.diagnostic&&
   (wifiState.is("online")||wifiState.is("offline")||wifiState.is("error")))return SEE_SAVED;
 else if(m.page==WIFI&&y>=246&&y<310){
  if(entry.submitted||entry.diagnostic)return NONE;
  if(wifiState.is("ap")){
   if(y<258)return NONE;
   if(x>=241&&x<359)return LOCAL_WIFI;
   if(x>=366&&x<472)return STOP_AP;
   return NONE;
  }
  if(wifiState.is("starting")||wifiState.is("joining")||wifiState.is("idle"))return NONE;
  if(confirmNetwork)return x<228?CANCEL_AP:CONFIRM_AP;
  if(x>=10&&x<235)return LOCAL_WIFI;
  if(x>=245&&x<470)return OPEN_AP;
 }
 return NONE;
}
static void change(){m.changed=true;m.changedAt=m.now;}
static void act(Hit h,int x){
 if(h==TEST_SOUND&&m.page==AUDIO&&m.speaker&&m.volume){field.jack(m.volume);return;}
 if(m.page==AUDIO&&(h==SPEAKER||h==DOWN_VOL||h==UP_VOL||h==VOLUME))field.stopJack();
 if(h==TRANSFER){transfer.send(transfer.info.ttl?"close":"open");return;}
 if(h==BACK&&m.page==IMPORT){m.set(m.importFrom);return;}
 if(h>=SLEEP0&&h<=SLEEP4){m.sleepChoice=int(h)-SLEEP0;change();return;}
 if(h>=RATE0&&h<=RATE5){speed.choose(rates[int(h)-RATE0]);return;}
 if(h>=KEY_FIRST&&h<=KEY_LAST){
  int i=int(h)-KEY_FIRST;
  if(i!=32){handleKey(i);return;}
  entry.revealUntil=0;
  if(entry.naming){
   if(!entry.valid()){entry.warning="Hãy nhập tên Wi-Fi";return;}
   char tmp[33]{};memcpy(tmp,entry.field,entry.length);entry.choose(tmp);clearSensitive(tmp,sizeof tmp);return;
  }
  if(!entry.length||entry.valid()){m.set(VERIFY_WIFI);return;}
  entry.warning=entry.length==64?"64 ký tự chỉ dùng 0–9 và A–F":"Mật khẩu phải có ít nhất 8 ký tự";return;
 }
 if(h>=NET_0&&h<=NET_2){
  int k=entry.page*3+int(h)-NET_0;
  if(k<entry.count){entry.choose(entry.names[k]);m.set(KEYPAD);}
  return;
 }
 switch(h){
  case SEE_SAVED:m.set(SAVED);entry.hold(m.now);savedWifi.request(m.now);break;
  case SV_REFRESH:savedWifi.request(m.now);break;
  case SV_PREV:if(savedWifi.page)--savedWifi.page;break;
  case SV_NEXT:if(savedWifi.page+1<savedWifi.pages())++savedWifi.page;break;
  case SV_NO:savedWifi.ask=-1;break;
  case SV_YES:if(savedWifi.ask>=0)savedWifi.request(m.now,savedWifi.ask);break;
  case SV_ROW0:case SV_ROW1:case SV_ROW2:{
    int ix=savedWifi.page*3+int(h)-SV_ROW0;
    if(ix<savedWifi.count){
     auto& k=savedWifi.items[ix];
     if(k.open&&!k.automatic)savedWifi.ask=ix;
     else savedWifi.request(m.now,ix);
    }break;}
  case LOCAL_WIFI:if(entry.diagnostic)return;entry.clean();entry.scan(m.now);m.set(NETLIST);break;
  case RESCAN:entry.scan(m.now);break;
  case NET_PREV:if(entry.page>0)--entry.page;break;
  case NET_NEXT:if(entry.page+1<entry.pages())++entry.page;break;
  case NAME_ENTRY:entry.choose(nullptr);m.set(KEYPAD);break;
  case REVEAL:entry.revealUntil=entry.revealUntil>m.now?0:m.now+4000;entry.warning=nullptr;break;
  case EDIT_WIFI:m.set(KEYPAD);break;
  case JOIN_WIFI:{bool sent=entry.submit(m.now);m.set(WIFI);requestFailed=!sent;break;}
  case GO_HOME:m.set(HOME);break;
  case OPEN_DISPLAY:m.set(DISPLAY);break;
  case OPEN_AUDIO:m.set(AUDIO);break;
  case OPEN_SPEED:m.set(SPEED);break;
  case RATE_BASE:if(speed.toBase(m.now))m.set(TRIAL);else change();break;
  case START_TRIAL:if(speed.begin(m.now))m.set(TRIAL);break;
  case KEEP_TRIAL:if(speed.keep(m.now)){change();m.set(SPEED);}break;
  case CANCEL_TRIAL:speed.cancel();m.set(SPEED);break;
  case BACK:
   if(m.page==SAVED){if(savedWifi.ask>=0)savedWifi.ask=-1;else m.set(WIFI);break;}
   if(m.page==NETLIST){m.set(WIFI);break;}
   if(m.page==KEYPAD){entry.clean();entry.ssid[0]=0;m.set(NETLIST);break;}
   if(m.page==VERIFY_WIFI){m.set(KEYPAD);break;}
   if(m.page==WIFI&&confirmNetwork){confirmNetwork=false;break;}
   if(m.page==WIFI){m.set(m.wifiFrom);break;}
   m.set(m.page==EXTRAS?UTILITIES:m.page==SYSINFO?UTILITIES:m.page==UTILITIES?MENU:m.page==SETTINGS?m.settingsFrom:m.page==AUDIO?m.audioFrom:
         m.page==SPEED?DISPLAY:m.page==DISPLAY?m.displayFrom:HOME);break;
  case OPEN_FILES:m.set(FILES);break;
  case RECHECK_USB:plug::recheck();break;
  case CAM_BADGE:camerabar::connection();break;
  case OPEN_CONNECT:m.set(CONNECT);break;
  case OPEN_USB_LIST:m.set(CONNECT);phone::setPanel(phone::Usb);break;
  case OPEN_CALENDAR:m.set(CALENDAR);break;
  case OPEN_CALC:m.set(CALC);break;
  case OPEN_EXTRAS:m.set(EXTRAS);break;
  case OPEN_TERMINAL:m.set(TERMINAL);break;
  case OPEN_SHARE:m.set(SHARE);break;
  case OPEN_AI:m.set(AIMENU);break;
  case OPEN_IPSCAN:m.set(IPSCAN);break;
  case OPEN_PHOTOS:m.set(PHOTO);break;
  case OPEN_RECEIVE:m.set(IMPORT);break;
  case OPEN_PRINTER:m.set(PRINTER);break;
  case OPEN_ATTENDANCE:m.set(ATTENDANCE);break;
  case OPEN_LAN:m.set(LAN);break;
  case OPEN_WIFI_TEST:m.set(WIFI_TEST);break;
  case OPEN_CAMERA:m.set(CAMERA);break;
  case OPEN_PC:m.set(PC);break;
  case OPEN_UTILITIES:m.set(UTILITIES);break;
  case OPEN_SYSINFO:m.set(SYSINFO);break;
  case OPEN_MENU:m.set(MENU);break;

  case OPEN_SETTINGS:m.set(SETTINGS);break;
  case OPEN_WIFI:m.set(WIFI);break;
  case SPEAKER:m.speaker=!m.speaker;change();break;
  case DOWN_LIGHT:case UP_LIGHT:m.bright=bound(m.bright+(h==UP_LIGHT?5:-5),10,100);change();break;
  case DOWN_VOL:case UP_VOL:m.volume=bound(m.volume+(h==UP_VOL?5:-5),0,100);change();break;
  case VOLUME:m.volume=bound((x-93)*100/294,0,100);change();break;
  case BRIGHTNESS:m.bright=bound(10+(x-93)*90/294,10,100);change();break;
  case OPEN_AP:confirmNetwork=true;break;
  case CANCEL_AP:confirmNetwork=false;break;
  case CONFIRM_AP:case STOP_AP:requestFailed=!wifiState.request(h==CONFIRM_AP);confirmNetwork=false;break;
  default:break;
 }
}
// Release before accepting any touch carried over from splash or wake.
struct Touch {
 bool locked=true;int samples=0,up=0,last=0,lastY=0,xStart=0,yStart=0;Hit target=NONE;View origin=BOOT;unsigned atRevision=0;
 bool pressed()const{
  return !locked&&samples>=2&&target!=NONE&&target!=BRIGHTNESS&&target!=VOLUME&&
         origin==m.page&&!m.asleep;
 }
 void preparePress()const{
  press::start();
  if(!pressed())return;
  int x=xStart,y=yStart;
  // Align generous touch margins with the visible button edges.
  if(target==GO_HOME){x=m.page==USBINFO&&xStart<123?56:442;y=27;}
  if(target==BACK&&y<54){x=56;y=25;}
  if(m.page==HOME&&target==OPEN_MENU){x=235;y=278;}
  press::start(x,y);
 }
 bool sample(int state,int x=0,int y=0){
  if(m.page==BOOT||(samples&&origin!=m.page)){*this=Touch{};return false;}
  if(state<0){if(samples)*this=Touch{};up=0;return false;}
  if(state==0){
   if(up<4)++up;
   if(up<4)return false;
   bool click=!locked&&samples>=2&&target!=NONE&&(m.page!=CONNECT||atRevision==phone::revision);
   if(click&&target==AI_TAP)aiui::tap(last,lastY);
   else if(click&&target==APP_TAP){
    if(m.page==CONNECT)phone::tap(last,lastY);else if(m.page==CAMIP)camip::tap(last,lastY);else if(m.page==CALENDAR||m.page==CALC)pocket::tap(last,lastY);else apps::tap(last,lastY);
   }
   else if(click&&target==IPSCAN_TAP)ipscan::tap(last,lastY);
   else if(click&&target==FILE_TAP)fm.tap(last,lastY);
   else if(click&&target==FIELD_TAP)fieldTap(last,lastY);
   else if(click&&target!=VOLUME&&target!=BRIGHTNESS)act(target,last);
   locked=false;samples=0;target=NONE;return click;
  }
  if(locked){up=0;return false;}
  if(samples&&up>=2){*this=Touch{};return false;}
  up=0;
  m.touched=m.now;if(!samples)origin=m.page;
  if(m.asleep){
    if(++samples>=2){m.asleep=false;m.touched=m.now;*this=Touch{};return true;}
    return false;
  }
  Hit h=hit(x,y);
  if(!samples){target=h;xStart=x;yStart=y;atRevision=phone::revision;}
  if((target==APP_TAP||target==FILE_TAP||target==FIELD_TAP||target==AI_TAP||target==IPSCAN_TAP)&&(abs(xStart-x)>23||abs(yStart-y)>23))target=NONE;
  if((m.page==EXTRAS||m.page==MENU||m.page==UTILITIES)&&target!=OPEN_TERMINAL&&yStart>=264&&(xStart<240)!=(x<240))target=NONE;
  lastY=y;
  last=x;samples=bound(samples+1,0,4);
  bool drag=target==VOLUME||target==BRIGHTNESS;
  if(h!=target&&!drag)target=NONE;
  if(drag&&samples>=2){
   if(y<79||y>166){*this=Touch{};return false;}
   int b=m.bright,v=m.volume;
   act(target,x);return b!=m.bright||v!=m.volume;
  }
  return false;
 }
};
