#pragma once
// Local overlay only. Neither these strings nor the preview enter the GPT payload.
// The writable field set is deliberately independent of model replies.
namespace aids {
template<size_t N> inline bool ipv4(const char(&s)[N]){
 return memchr(s,0,N)&&strlen(s)<=15&&field.printInput.validIP(s);
}
template<size_t N> inline bool tcp(const char(&s)[N]){
 if(!memchr(s,0,N)||!*s||*s=='0'||strlen(s)>5||strspn(s,"0123456789")!=strlen(s))return false;
 return atoi(s)<=65535;
}
template<size_t N> inline const char* localIP(const char(&s)[N]){
 if(!*s)return "chưa nhập";
 return ipv4(s)?s:"chưa hợp lệ";
}
inline const char* status(){
 if(field.failed)return "Chưa kết nối dịch vụ.";
 if(field.current.status==Field::Busy)return "Đang chờ phản hồi.";
 if(!field.received)return "Chưa có kết quả.";
 switch(field.current.status){
  case Field::Ok:return "Đã nhận kết quả.";
  case Field::Warn:return "Có cảnh báo.";
  case Field::Error:return "Có lỗi.";
  case Field::Live:return field.frameReady?"Đã có hình.":"Đang chờ hình.";
  default:return "Chưa có kết quả.";
 }
}
inline const char* paperStatus(){
 if(field.received&&!field.failed&&!printerFront()){
  bool empty=false,cover=false;
  for(auto&row:field.current.rows){
   if(!memchr(row,0,sizeof row))continue;
   if(strstr(row,"Kẹt giấy"))return "Kẹt giấy";
   empty|=strstr(row,"Khay hết giấy")!=nullptr;
   cover|=strstr(row,"Nắp đang mở")!=nullptr;
  }
  if(empty)return "Khay hết giấy";
  if(cover)return "Nắp đang mở";
 }
 return nullptr;
}
inline const char* suggestion(){
 switch(m.page){
  case DISPLAY:case SETTINGS:return "Độ sáng phù hợp?";
  case TRIAL:case SPEED:return "Màn hình bị sọc?";
  case AUDIO:return "Loa không kêu?";
  case WIFI:case NETLIST:case WIFI_TEST:return "Wi-Fi chập chờn?";
  case SAVED:return "Tự kết nối Wi-Fi?";
  case KEYPAD:case VERIFY_WIFI:return "Cách vào Wi-Fi?";
  case CAMERA:return device::mismatch?"Sai hồ sơ camera?":field.watch?"Camera mất hình?":"Đặt IP camera?";
  case PRINTER:{
   const char*alarm=paperStatus();
   if(alarm)return alarm;
   return field.printerMode==Field::USB?"Lỗi máy in USB?":"Máy in chưa nhận?";
  }
  case ATTENDANCE:return field.portEdit?"Chọn cổng TCP?":"Máy chưa kết nối?";
  case PC:return "Đọc báo cáo PC?";
  case SYSINFO:return "Pi có quá nóng?";
  case LAN:return "Mất tín hiệu LAN?";
  case IMPORT:return "Tải tệp bị lỗi?";
  case FILES:return fm.view==fm.RENAME?"Cách đặt tên tệp?":"Cách quản lý tệp?";
  case PHOTO:return nature::view>=0?"Đặt nền động?":"Ảnh không hiện?";
  case IPSCAN:return "Thiếu thiết bị?";
  case USBINFO:return *usbpage::info.driver?"USB hoạt động?":"USB thiếu driver?";
  case CAMIP:return "Camera chưa rõ IP?";
  case TERMINAL:return "Vì sao lệnh lỗi?";
  case SHARE:return "Không vào được NAS?";
  case CALENDAR:return "Cách xem lịch âm?";
  case CALC:return "Cách tính phần trăm?";
  case EXTRAS:case AIMENU:return "Chọn mô hình GPT?";
  default:return "Nên thử gì tiếp?";
 }
}
inline void read(char(&text)[512]){
 text[0]=0;
 switch(m.page){
  case SYSINFO:{
   char temp[36]="chưa rõ",load[32]="chưa rõ";
   if(sysInfo.temp>=0)snprintf(temp,sizeof temp,"%d,%d °C",sysInfo.temp/10,sysInfo.temp%10);
   if(sysInfo.load>=0&&sysInfo.load<=100)snprintf(load,sizeof load,"%d%%",sysInfo.load);
   snprintf(text,sizeof text,"Nhiệt độ CPU %s. Tải CPU %s.",temp,load);break;
  }
  case SETTINGS:case DISPLAY:
   snprintf(text,sizeof text,"Độ sáng màn hình %d%%. Hẹn tắt màn hình · %s.",m.bright,
            m.sleepChoice>=0&&m.sleepChoice<5?periods[m.sleepChoice]:"chưa rõ");break;
  case SPEED:case TRIAL:
   snprintf(text,sizeof text,"Tốc độ đang dùng %d MHz. Đã chọn %d MHz. %s",speed.current,speed.selected,
            speed.testing?"Đang thử, chờ xác nhận.":"Chưa chạy thử.");break;
  case AUDIO:
   snprintf(text,sizeof text,"Loa %s. Âm lượng %d%%. %s",m.speaker?"bật":"tắt",m.volume,status());break;
  case WIFI:
   if(confirmNetwork)strcpy(text,"Đang chờ xác nhận đổi Wi-Fi. Thay mạng có thể làm gián đoạn SSH.");
   else if(entry.submitted||wifiState.is("joining"))strcpy(text,"Đang chờ Pi kết nối Wi-Fi.");
   else if(wifiState.is("ap"))strcpy(text,"Pi đang phát Wi-Fi tạm. Mã kết nối được giữ riêng.");
   else if(wifiState.is("online"))snprintf(text,sizeof text,"Wi-Fi đã kết nối. IPv4 của Pi %s.",localIP(wifiState.ip));
   else strcpy(text,"Chưa xác nhận kết nối Wi-Fi.");
   break;
  case NETLIST:snprintf(text,sizeof text,"Tìm thấy %d mạng Wi-Fi. %s",entry.count,
        entry.scanPending?"Đang cập nhật.":entry.scanError?"Có lỗi khi tìm mạng.":"Không đọc tên mạng.");break;
  case SAVED:snprintf(text,sizeof text,"Có %d mạng đã lưu. %s",savedWifi.count,
        savedWifi.error?"Chưa đọc được danh sách.":savedWifi.ask>=0?"Chờ xác nhận tự kết nối.":"Tên mạng được giữ riêng.");break;
  case KEYPAD:case VERIFY_WIFI:strcpy(text,"Đang thiết lập Wi-Fi. Thông tin đăng nhập được giữ riêng.");break;
  case WIFI_TEST:snprintf(text,sizeof text,"Kiểm tra Wi-Fi. %s",status());break;
  case LAN:snprintf(text,sizeof text,"%s. %s",top.lan?"Đã có tín hiệu LAN":"Chưa thấy tín hiệu LAN",status());break;
  case CAMERA:{
   const auto&f=field.camera;
   if(device::mismatch)strcpy(text,"IP và hồ sơ camera không khớp. Đã dừng mở hình.");
   else if(field.watch||f.brand==3)snprintf(text,sizeof text,"Camera IP. %s",status());
   else if(f.brand<0||f.brand>2)strcpy(text,"Chưa chọn hãng hoặc hồ sơ camera.");
   else if(f.edit==CameraForm::User||f.edit==CameraForm::Password)strcpy(text,"Đang nhập thông tin riêng tư. Nội dung được giữ kín.");
   else if(f.edit==CameraForm::Confirm)strcpy(text,"Chờ xác nhận nối cáp LAN trực tiếp đến camera.");
   else snprintf(text,sizeof text,"%s. %s %s.",CameraForm::title(f.brand),
           f.edit==CameraForm::Address?"IPv4 đang nhập":"IPv4 camera",
           f.edit==CameraForm::Address?localIP(f.draft):localIP(f.address));
   break;
  }
  case PRINTER:case ATTENDANCE:{
   const auto&f=field.printInput;
   const char*deviceName=m.page==ATTENDANCE?"Máy chấm công":"Máy in";
   if(f.edit==CameraForm::Address&&field.portEdit){
    snprintf(text,sizeof text,"Cổng TCP đang nhập %s.",!*f.draft?"để trống":tcp(f.draft)?f.draft:"chưa hợp lệ");
   }else if(f.edit==CameraForm::Address){
    snprintf(text,sizeof text,"%s. IPv4 đang nhập %s.",deviceName,localIP(f.draft));
   }else if(field.printerMode==Field::Setup){
    snprintf(text,sizeof text,"%s. IPv4 %s.",deviceName,localIP(f.address));
    if(m.page==ATTENDANCE&&f.edit==CameraForm::None){
     size_t n=strlen(text);
     if(field.tcpPort>0&&field.tcpPort<=65535)snprintf(text+n,sizeof text-n," Cổng TCP %d.",field.tcpPort);
     else if(!field.tcpPort)strcat(text," Chỉ kiểm tra ping.");
    }
   }else if(field.printerMode==Field::Choose)strcpy(text,"Chọn kết nối máy in qua USB hoặc LAN.");
   else{
    const char*alarm=m.page==PRINTER?paperStatus():nullptr;
    snprintf(text,sizeof text,"%s%s. %s",deviceName,field.printerMode==Field::USB?" USB":"",alarm?alarm:status());
   }
   break;
  }
  case IPSCAN:{
   auto&s=ipscan::state;char ip[16]{};
   if(s.selected.addr&&ipscan::validIP(s.selected.addr)){
    ipscan::textIP(s.selected.addr,ip);
    snprintf(text,sizeof text,"IPv4 đang chọn %s. %s",ip,s.details.known?"Đã có hồ sơ.":"Chưa có hồ sơ.");
   }else snprintf(text,sizeof text,"%s. Có %d địa chỉ trong bảng cục bộ.",s.tab?"Wi-Fi":"LAN",s.link().count);
   break;
  }
  case USBINFO:{
   auto&i=usbpage::info;
   snprintf(text,sizeof text,"%s. %s",usbpage::title(i.kind),*i.driver?"Đã thấy driver.":"Chưa thấy driver.");
   if(i.kind==usbinfo::Storage&&i.bytes){
    size_t n=strlen(text);snprintf(text+n,sizeof text-n," Dung lượng %llu MiB.",(unsigned long long)(i.bytes>>20));
   }
   break;
  }
  case IMPORT:
   if(!transfer.ok)strcpy(text,"Chưa nhận được trạng thái dịch vụ tệp.");
   else snprintf(text,sizeof text,"Trống %d,%d GiB. %s",transfer.info.space/10,transfer.info.space%10,
            transfer.info.ttl?"Phiên nhận tệp đang mở. Địa chỉ và mã được giữ kín.":"Chưa mở phiên nhận tệp.");
   break;
  case FILES:{
   const char*labels[]={"Chọn thư mục.","Đang xem danh sách tệp.","Chọn thao tác với tệp.","Chọn nơi sao chép.",
    "Chọn nơi di chuyển.","Chờ xác nhận xóa.","Đang đổi tên tệp.","Đang xử lý tệp.","Thao tác tệp gặp lỗi."};
   strcpy(text,labels[bound(int(fm.view),0,8)]);break;
  }
  case PHOTO:
   strcpy(text,nature::view>=0?"Đang xem ảnh động thiên nhiên.":galleryReady()?"Đã mở ảnh trong thư viện.":"Chưa có ảnh sẵn sàng.");break;
  case PC:snprintf(text,sizeof text,"Báo cáo máy tính. %s",status());break;
  case TERMINAL:terminal::read(text);break;
  case CAMIP:strcpy(text,"Đang ở chế độ tìm IP qua cáp trực tiếp. Chỉ kết nối một camera có nguồn riêng.");break;
  case SHARE:snprintf(text,sizeof text,"%s. %s",apps::title(),apps::busy?"Đang chờ xử lý.":apps::ui.failed?"Có thao tác chưa thành công.":"Đang xem ứng dụng.");break;
  case CALENDAR:strcpy(text,"Dương lịch và âm lịch theo múi giờ Việt Nam.");break;
  case CALC:strcpy(text,"Máy tính cầm tay. Dùng bàn phím số hoặc chạm các phím trên màn hình.");break;
  case EXTRAS:case AIMENU:snprintf(text,sizeof text,"Có %d mô hình GPT. %s",aiui::st.sets[0].count,
             aiui::online()?"Đã chọn GPT.":"Đang dùng chế độ cục bộ.");break;
  case CONNECT:case HOME:case MENU:case UTILITIES:case BOOT:
   strcpy(text,plug::run.running()?"Đang nhận diện thiết bị.":"Chọn một công cụ để đọc thông tin cụ thể.");break;
 }
}

// Snapshot only the field being changed and its safe context. No CameraForm
// or global Model copy. Display text is never interpreted as an action.
struct Edit{
 char name[100]{},preview[512]{};
private:
 enum Action{None,Light,Sound,CameraIP,PrinterIP,Port,Filename};
 Action action=None;
 View page=BOOT;
 Ms entered=0,revision=0,launched=0;
 int initial=0,after=0,brand=-1,port=0;
 bool speaker=false,applied=false;
 Field::Page service=Field::Off;
 Field::State state=Field::Idle;
 bool received=false,failed=false;
 char oldDraft[16]{},newDraft[16]{},source[16]{},preset[16]{};
 // These file identifiers and the old draft stay in the active local dialog.
 FilePage::Item file{};
 int folder=0,listPage=0,slot=-1;
 char priorStem[241]{},nextStem[32]{};
 const char*warning=nullptr;
 static bool available(){return !m.asleep&&!entry.diagnostic&&!illustrationOnly;}
 static const char* fileType(const char*ext){
  static const char*const images[]={".jpg",".jpeg",".png",".gif",".webp",".bmp"};
  static const char*const audio[]={".mp3",".wav",".flac",".m4a",".ogg"};
  static const char*const video[]={".mp4",".mov",".avi",".mkv",".webm"};
  static const char*const docs[]={".pdf",".doc",".docx",".odt",".ppt",".pptx"};
  static const char*const tables[]={".csv",".xls",".xlsx",".ods"};
  for(auto item:images)if(!strcasecmp(ext,item))return "Anh";
  for(auto item:audio)if(!strcasecmp(ext,item))return "Am-thanh";
  for(auto item:video)if(!strcasecmp(ext,item))return "Video";
  for(auto item:docs)if(!strcasecmp(ext,item))return "Tai-lieu";
  for(auto item:tables)if(!strcasecmp(ext,item))return "Bang-tinh";
  if(!strcasecmp(ext,".txt"))return "Ghi-chu";
  return "Tep";
 }
 static bool validFile(const FilePage::Item&item){
  const auto&n=item.name;
  if(!memchr(n,0,sizeof item.name)||!*n||*n=='.'||*n==' '||strpbrk(n,"/\\:")||!FilePage::cleanText(n))return false;
  size_t end=strlen(n)-1;
  return n[end]!='.'&&n[end]!=' '&&item.id[16]==0&&strspn(item.id,"0123456789abcdef")==16;
 }
 static int renameSlot(){
  auto&list=fm.current;
  if(m.page!=FILES||fm.view!=fm.RENAME||list.busy||list.count<1||list.count>3||
     list.folder<0||list.folder>4||list.page<0||list.page>33333333||
     !validFile(fm.chosen)||!memchr(fm.stem,0,sizeof fm.stem)||!memchr(fm.ending,0,sizeof fm.ending)||
     strpbrk(fm.stem,"/\\:")||!FilePage::cleanText(fm.stem))return -1;
  const char*ext=strrchr(fm.chosen.name,'.');
  if(strcmp(fm.ending,ext?ext:""))return -1;
  int found=-1;
  for(int i=0;i<list.count;i++){
   auto&item=list.rows[i];
   if(!validFile(item))return -1;
   if(strcmp(item.id,fm.chosen.id))continue;
   if(found>=0||strcmp(item.name,fm.chosen.name)||item.bytes!=fm.chosen.bytes)return -1;
   found=i;
  }
  return found;
 }
 static bool unused(const char*stem){
  char full[241];
  int n=snprintf(full,sizeof full,"%s%s",stem,fm.ending);
  if(n<=0||n>=int(sizeof full))return false;
  for(int i=0;i<fm.current.count;i++)if(!strcasecmp(full,fm.current.rows[i].name))return false;
  return true;
 }
 bool prepareFilename(){
  slot=renameSlot();if(slot<0)return false;
  const char*type=fileType(fm.ending);
  // Deterministic ordinal, no clock, path access or hidden directory lookup.
  for(int attempt=0;attempt<5;attempt++){
   snprintf(nextStem,sizeof nextStem,"%s-%02d",type,3*fm.current.page+slot+1+attempt);
   if(!strcasecmp(fm.stem,nextStem)||!unused(nextStem))continue;
   action=Filename;folder=fm.current.folder;listPage=fm.current.page;
   file=fm.chosen;warning=fm.warn;strcpy(priorStem,fm.stem);
   strcpy(name,"Gợi ý tên tệp");
   // Only show recognized public extension labels, never arbitrary original text.
   const char*ext=strcmp(type,"Tep")?fm.ending:"";
   snprintf(preview,sizeof preview,"Thay %s bằng %s%.6s và giữ nguyên phần mở rộng. Chỉ sửa ô tên trên Pi. Tệp chỉ đổi tên khi bạn chạm Lưu tên.",
            *priorStem?"tên đang nhập":"ô trống",nextStem,ext);
   return true;
  }
  return false;
 }
 static bool safeForm(bool camera){
  if(field.watch||field.directActive)return false;
  if(camera)return m.page==CAMERA&&field.camera.brand>=0&&field.camera.brand<=2&&
    field.camera.edit==CameraForm::Address&&!device::mismatch&&device::pending.index<0;
  return (m.page==PRINTER||m.page==ATTENDANCE)&&field.printerMode==Field::Setup&&
         field.printInput.edit==CameraForm::Address&&(!field.portEdit||m.page==ATTENDANCE);
 }
 bool prepareDraft(){
  bool cam=m.page==CAMERA;
  if(!safeForm(cam))return false;
  auto&f=cam?field.camera:field.printInput;
  bool tcpEdit=!cam&&field.portEdit;
  if(!memchr(f.draft,0,sizeof f.draft)||strlen(f.draft)>15||
     (*f.draft&&!(tcpEdit?tcp(f.draft):ipv4(f.draft))))return false;
  if(*f.address&&(!ipv4(f.address)||!field.privateHost(f.address)))return false;
  if(cam){
   if(*device::preset&&(!ipv4(device::preset)||!field.privateHost(device::preset)))return false;
   CameraForm hint;hint.choose(f.brand);
   strcpy(preset,device::preset);brand=f.brand;
   strcpy(newDraft,*preset?preset:hint.address);action=CameraIP;
  }else if(tcpEdit){
   if(field.tcpPort<1||field.tcpPort>65535)return false;
   snprintf(newDraft,sizeof newDraft,"%d",field.tcpPort);action=Port;
  }else{
   if(!*f.address)return false;
   strcpy(newDraft,f.address);action=PrinterIP;
  }
  if(!strcmp(f.draft,newDraft))return false;
  port=field.tcpPort;warning=f.warning;
  strcpy(oldDraft,f.draft);strcpy(source,f.address);
  strcpy(name,tcpEdit?"Điền lại cổng TCP":cam?"Điền IP gợi ý":"Điền lại IPv4");
  const char*which=cam?"camera":m.page==PRINTER?"máy in":"máy chấm công";
  snprintf(preview,sizeof preview,"Bản nháp %s %s. Từ %s sang %s. Chỉ điền vào ô đang mở, chưa lưu hoặc kết nối. %s",
           tcpEdit?"cổng TCP":"IPv4",which,*oldDraft?oldDraft:"ô trống",newDraft,
           cam?"Kiểm tra IP trước khi chạm Xong.":"Chạm Xong để xác nhận.");
  return true;
 }
 bool update(bool reverse){
  if(action==None||applied!=reverse||!available()||m.page!=page||m.entered!=entered||
     m.changedAt!=revision)return false;
  if(action==Light){
   if(m.bright!=(reverse?after:initial))return false;
   m.bright=reverse?initial:after;change();
  }else if(action==Sound){
   if(m.volume!=(reverse?after:initial)||m.speaker!=(reverse||speaker))return false;
   m.volume=reverse?initial:after;m.speaker=reverse?speaker:true;change();
  }else if(action==Filename){
   if(renameSlot()!=slot||fm.current.folder!=folder||fm.current.page!=listPage||
      strcmp(file.id,fm.chosen.id)||strcmp(file.name,fm.chosen.name)||file.bytes!=fm.chosen.bytes||
      strcmp(fm.stem,reverse?nextStem:priorStem)||fm.warn!=(reverse?nullptr:warning)||
      (!reverse&&!unused(nextStem)))return false;
   clearSensitive(fm.stem,sizeof fm.stem);
   strcpy(fm.stem,reverse?priorStem:nextStem);fm.warn=reverse?warning:nullptr;
   if(reverse){clearSensitive(priorStem,sizeof priorStem);clearSensitive(&file,sizeof file);}
  }else{
   bool cam=action==CameraIP;
   if(!safeForm(cam)||field.page!=service||field.current.status!=state||field.launched!=launched||
      field.received!=received||field.failed!=failed)return false;
   auto&f=cam?field.camera:field.printInput;
   if(cam?(f.brand!=brand||strncmp(device::preset,preset,sizeof preset)):
          (field.portEdit!=(action==Port)||field.tcpPort!=port))return false;
   if(strncmp(f.address,source,sizeof source)||strncmp(f.draft,reverse?newDraft:oldDraft,sizeof f.draft)||
      f.warning!=(reverse?nullptr:warning))return false;
   clearSensitive(f.draft,sizeof f.draft);strcpy(f.draft,reverse?oldDraft:newDraft);
   f.warning=reverse?warning:nullptr;
  }
  revision=m.changedAt;applied=!reverse;
  if(reverse)action=None;
  return true;
 }
public:
 bool offer(){
  if(applied)return false;
  *this=Edit{};
  if(!available())return false;
  page=m.page;entered=m.entered;revision=m.changedAt;
  service=field.page;state=field.current.status;launched=field.launched;received=field.received;failed=field.failed;
  if(page==DISPLAY||page==SETTINGS){
   if(m.bright<10||m.bright>100)return false;
   action=Light;initial=m.bright;after=initial==70?85:70;
   snprintf(name,sizeof name,"Độ sáng %d%%",after);
   snprintf(preview,sizeof preview,"Màn hình của Pi. Độ sáng từ %d%% sang %d%%. Lưu vào cài đặt, giữ nguyên hẹn tắt màn hình.",initial,after);
   return true;
  }
  if(page==AUDIO){
   if(m.volume<0||m.volume>100||(m.volume==30&&m.speaker))return false;
   action=Sound;initial=m.volume;after=30;speaker=m.speaker;
   strcpy(name,"Bật loa 30%");
   snprintf(preview,sizeof preview,"Âm thanh của Pi. Loa đang %s, âm lượng %d%%. Chuyển sang bật loa ở 30%% và lưu cài đặt. Không phát âm thử.",
            speaker?"bật":"tắt",initial);
   return true;
  }
  if(page==FILES?prepareFilename():prepareDraft())return true;
  *this=Edit{};return false;
 }
 bool apply(){return update(false);}
 bool undo(){return update(true);}
};
}
