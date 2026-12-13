#pragma once
// Only literal keys and bounded integers. No labels, file names, network or
// device identifiers, QR data, credentials, user input, raw messages or images.
namespace aicontext {
struct Facts {
 char text[161]{};
 size_t used=0;
 void add(const char*key,long long value){
  if(value< -999999999LL||value>999999999LL)return;
  char pair[48];
  int n=snprintf(pair,sizeof pair,"%s%s=%lld",used?",":"",key,value);
  if(n<=0||size_t(n)>=sizeof pair||used+size_t(n)>=sizeof text)return;
  memcpy(text+used,pair,size_t(n)+1);used+=size_t(n);
 }
};
inline const char* application(View page){
 switch(page){
  case BOOT:case HOME:case MENU:case UTILITIES:case EXTRAS:case AIMENU:return "home";
  case CAMIP:return "camera";
  case NETLIST:case KEYPAD:case VERIFY_WIFI:case SAVED:return "wifi";
  case TRIAL:return "speed";
  default:return ids[page];
 }
}
inline int wifiMode(){
 if(entry.submitted)return 4;
 if(wifiState.is("ap"))return 2;
 if(confirmNetwork)return 6;
 if(wifiState.is("online"))return 1;
 if(wifiState.is("starting"))return 3;
 if(wifiState.is("joining"))return 4;
 if(wifiState.is("error"))return 5;
 return 0;
}
inline int cameraMode(){
 if(device::mismatch)return 5;
 if(device::pending.index>=0)return 6;
 if(field.watch)return field.camera.enlarged&&field.frameReady?4:3;
 return field.camera.brand==3?2:field.camera.brand>=0?1:0;
}
}
// screen is the zero-based View index. mode is local to the indicated screen.
// home 0 idle / 1 cable / 2 USB. Wi-Fi 0 idle / 1 online / 2 access point /
// 3 starting / 4 joining / 5 error / 6 confirm. Saved 1 confirm auto-connect.
// files 0 folders / 1 list / 2 actions / 3 copy / 4 move / 5 delete / 6 rename /
// 7 waiting / 8 error. Import 1 session active. LAN and IP scanner 1 details.
// printer and terminal 0 choose / 1 discovered / 2 USB / 3 setup / 4 LAN / 5 cable.
// camera 0 choose / 1 manual / 2 profile / 3 watching / 4 full / 5 mismatch /
// 6 checking profile. Gallery 0 still / 1 enlarged / 2 animation / 3 enlarged animation.
// AI 0 models / 1 confirmation / 2 waiting / 3 result. Speed 1 trial active.
// editing 0 none / 1 IPv4 / 2 username / 3 password / 4 confirm cable /
// 5 TCP port / 6 network name / 7 file name. No input length or value is captured.
inline void captureAI(View page,bool detailed){
 if(unsigned(page)>unsigned(CAMIP))return;
 if(page==CAMIP){aiui::context("camera","unknown","screen=18,ready=0");return;}
 if(page==EXTRAS&&!detailed)return;
 if(page>AIMENU)detailed=true;
 // Background navigation must leave the last meaningful tool available.
 if(!detailed&&(page==BOOT||page==MENU||page==UTILITIES||page==AIMENU||
    (page==HOME&&(plug::note==plug::Idle||plug::note==plug::Waiting))))return;
 if(inLocal(page)||page==TRIAL)detailed=true;
 const char*level="unknown";
 aicontext::Facts data;
 auto add=[&](const char*key,long long value){data.add(key,value);};
 if(detailed)add("screen",int(page));
 switch(page){
  case PRINTER:case ATTENDANCE:case CAMERA:case LAN:case WIFI_TEST:case PC:case PHOTO:case AUDIO:{
   if(field.failed||field.current.status==Field::Error)level="error";
   else if(field.current.status==Field::Warn)level="warn";
   else if(field.received&&(field.current.status==Field::Ok||field.current.status==Field::Live))level="ok";
   if(page==AUDIO){add("volume",m.volume);add("activated",m.speaker);}
   add("failed",field.failed);
   if(page==CAMERA)add("frame",field.frameReady);
   if(page!=AUDIO)add("ready",field.received);
   if(page==PRINTER){
    bool jam=false,paper=false,cover=false;
    if(field.received)for(auto&row:field.current.rows){
     jam|=strstr(row,"Kẹt giấy")!=nullptr;
     paper|=strstr(row,"Khay hết giấy")!=nullptr;
     cover|=strstr(row,"Nắp đang mở")!=nullptr;
    }
    add("usb_mode",field.printerMode==Field::USB);
    add("jam",jam);add("paper_out",paper);add("cover_open",cover);
   }
   if(page==ATTENDANCE)add("port_set",field.tcpPort>0);
   if(page==WIFI_TEST)add("ipv4",*wifiState.ip!=0);
   if(page==LAN)add("link_up",top.lan);
   if(!detailed)break;
   add("state",int(field.current.status)); // idle, busy, ok, warn, error, live
   if(page==PRINTER||page==ATTENDANCE){
    add("mode",int(field.printerMode));
    add("editing",field.portEdit&&field.printInput.edit==CameraForm::Address?5:int(field.printInput.edit));
   }else if(page==CAMERA){
    add("mode",aicontext::cameraMode());add("editing",int(field.camera.edit));
   }else if(page==PHOTO){
    bool animation=nature::view>=0;
    add("mode",animation?2+int(nature::full):int(field.largePhoto&&galleryReady()));
    add("frame",animation||galleryReady());
   }else if(page==LAN)add("mode",field.page==Field::Detail);
   break;
  }
  case USBINFO:{
   auto&i=usbpage::info;
   level=i.driver[0]?"ok":"warn";
   add("usb_type",int(i.kind));add("driver",i.driver[0]!=0);
   add("capacity_mib",(i.bytes>>20)>999999999ULL?999999999LL:static_cast<long long>(i.bytes>>20));
   add("has_iface",*i.iface!=0);
   break;
  }
  case IPSCAN:{
   auto&s=ipscan::state;auto&l=s.link();
   level=s.cache.unavailable?"error":l.online&&l.self?"ok":"warn";
   add("count",l.count);add("has_gateway",l.gateway!=0);add("ipv4",l.self!=0);
   add("link_up",l.online);add("network_type",s.tab);
   if(detailed){add("mode",s.selected.addr!=0);if(s.selected.addr)add("known",s.details.known);}
   break;
  }
  case SYSINFO:add("temp_c",sysInfo.temp<0?-1:sysInfo.temp/10);add("load_pct",sysInfo.load);break;
  case WIFI:case NETLIST:case KEYPAD:case VERIFY_WIFI:case SAVED:{
   add("online",wifiState.is("online"));add("ipv4",*wifiState.ip!=0);
   if(!detailed)break;
   bool failed=false;
   if(page==WIFI){
    add("mode",aicontext::wifiMode());failed=requestFailed||wifiState.is("error");
   }else if(page==NETLIST){
    add("count",entry.count);add("busy",entry.scanPending);failed=entry.scanError;
   }else if(page==SAVED){
    add("mode",savedWifi.ask>=0&&savedWifi.ask<savedWifi.count);add("count",savedWifi.count);
    add("busy",savedWifi.waiting);failed=savedWifi.error;
   }else if(page==KEYPAD){
    add("editing",entry.naming?6:3);failed=entry.warning!=nullptr;
   }
   if(page!=VERIFY_WIFI)add("failed",failed);
   if(failed)level="warn";
   break;
  }
  case FILES:
   if(fm.view==fm.FAIL)level="error";
   add("failed",fm.view==fm.FAIL);
   if(detailed){
    add("mode",int(fm.view));add("editing",fm.view==fm.RENAME?7:0);add("busy",fm.view==fm.WAIT);
   }
   break;
  case IMPORT:{
   add("failed",transfer.failed);
   // P4 reports tenths of GiB. Keep the legacy wire value for the old menu.
   long long mib=static_cast<long long>(transfer.info.space)*1024/10;
   add("free_mb",detailed?(mib>999999999?999999999:mib):transfer.info.space);
   if(detailed){add("mode",transfer.info.ttl>0);add("ready",transfer.ok);}
   break;
  }
  case SETTINGS:case DISPLAY:case SPEED:case TRIAL:
   add("brightness",m.bright);add("volume",m.volume);add("failed",saveIssue);
   if(detailed&&(page==SPEED||page==TRIAL)){
    add("mode",speed.testing);add("mhz",speed.current);add("selected_mhz",speed.selected);
   }
   break;
  case HOME:
   if(plug::note!=plug::Idle&&plug::note!=plug::Waiting){level="warn";add("problem",int(plug::note));}
   if(detailed){add("mode",int(plug::run.route));add("busy",plug::run.running());}
   break;
  case TERMINAL:case SHARE:{
   auto&u=apps::ui;
   add("busy",apps::busy);add("failed",u.failed);
   if(page==TERMINAL){
    add("cmd",u.cmd);add("rc",u.rc);add("issue",u.issue);add("timeout",u.timeout);
   }
   level=u.failed?"error":apps::busy||u.rc<0?"unknown":"ok";break;
  }
  case CALENDAR:case CALC:case EXTRAS:add("busy",0);add("failed",0);break;
  case AIMENU:{
   bool error=aiui::eq(aiui::st.status,"error")||!aiui::available;
   add("mode",int(aiui::screen));add("ready",aiui::available);add("online",aiui::online());
   add("busy",aiui::screen==aiui::Waiting||aiui::eq(aiui::st.status,"loading"));
   add("failed",error);add("count",aiui::st.sets[0].count);
   if(error)level="warn";
   break;
  }
  case BOOT:case CAMIP:case MENU:case UTILITIES:case CONNECT:break;
 }
 aiui::context(aicontext::application(page),level,data.text);
}
inline void captureAI(View page){captureAI(page,false);}
