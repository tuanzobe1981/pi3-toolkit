#pragma once
// All actions are read-only. Local address entry never triggers a probe.
static bool printerFront(){
 return field.printerMode==Field::Choose||field.printerMode==Field::Setup||field.printInput.edit!=CameraForm::None;
}
static const char*printerTitle(){
 return field.printerMode==Field::Found?"Máy in":field.printerMode==Field::USB?"Máy in USB":field.printInput.address;
}
static void printerHome(){
 auto&f=field.printInput;bool attendance=m.page==ATTENDANCE;
 if(f.edit==CameraForm::Address){cameraEditor(true);return;}
 if(f.edit==CameraForm::Confirm){
  back("Nối thẳng",false);
  txt(240,83,6,attendance?"Cáp LAN từ Pi đến máy chấm công":"Cáp LAN từ Pi đến máy in",white);
  txt(240,123,7,f.address,cyan);
  txt(240,161,5,"Nếu cổng LAN chưa có IPv4, Pi sẽ thử",muted);
  txt(240,186,5,"dùng địa chỉ tạm để đọc trạng thái.",muted);
  txt(240,220,4,"Chỉ dùng khi nối cáp trực tiếp.",gold);
  pill(10,249,220,61,"Hủy",white,panel,5);
  pill(240,249,230,61,"Kiểm tra",bg,cyan,5);
  return;
 }
 if(field.printerMode==Field::Choose){
  back("Chọn cổng",false);txt(463,27,3,"Chỉ đọc",cyan,1);
  for(int i=0;i<2;i++){
   int x=10+i*235,c=x+112;Color hue=i?ice:cyan;
   Color fill=mix(panel,hue,12);
   outlineCard(x,68,225,177,16,fill,mix(panel,hue,110));
   printerIcon(c,114,hue,fill);
   txt(c,167,7,i?"Qua LAN":"Qua USB",white);
   txt(c,205,3,i?"Nhập địa chỉ IPv4":"Cập nhật mỗi 4 giây",muted);
  }
  txt(240,280,5,"Đọc trạng thái, không gửi lệnh in.",ice);
  return;
 }
 if(attendance){
  back("Máy chấm công",false);txt(463,27,3,"Ethernet",ice,1);
  char port[16]="Chỉ ping";
  if(field.tcpPort)snprintf(port,sizeof port,"%d",field.tcpPort);
  for(int i=0;i<2;i++){
   int y=66+i*76;
   outlineCard(10,y,460,68,13,panel,edge);
   txt(26,y+34,5,i?"Cổng TCP · tùy chọn":"IPv4 thiết bị",muted,-1);
   txt(420,y+34,6,i?port:*f.address?f.address:"Chạm để nhập",i?ice:white,1,205);
   chevron(445,y+34,blue);
  }
  txt(240,231,3,"Để trống cổng nếu chỉ cần kiểm tra ping.",gold);
  bool ok=field.privateHost(f.address);
  pill(10,255,225,56,"Kiểm tra LAN",ok?bg:muted,ok?cyan:edge,5);
  pill(245,255,225,56,"Nối thẳng",ok?bg:muted,ok?gold:edge,5);
  return;
 }
 back("Máy in LAN",false);txt(463,27,3,"Ethernet",ice,1);
 outlineCard(10,66,460,87,14,panel,edge);
 txt(29,91,3,"Địa chỉ IPv4 của máy in",muted,-1);
 txt(29,125,7,*f.address?f.address:"Chạm để nhập",*f.address?white:ice,-1);
 txt(415,110,5,"Sửa IP",blue,1);chevron(445,110,blue);
 txt(240,187,5,"Xem qua LAN khi Pi và máy in cùng mạng.",white);
 txt(240,221,4,"Nối thẳng khi dùng một dây cáp giữa hai máy.",muted);
 bool ok=field.privateHost(f.address);
 pill(10,255,225,56,"Xem qua LAN",ok?bg:muted,ok?cyan:edge,5);
 pill(245,255,225,56,"Nối thẳng",ok?bg:muted,ok?gold:edge,5);
}
static bool printerNext(){
 if(!field.received||field.failed||field.current.index>=99)return false;
 int n=0,total=0;
 const char*t=field.current.rows[0];
 if(!strncmp(t,"USB ",4))t+=4;
 return sscanf(t,"%3d/%3d",&n,&total)==2&&n>=1&&n<total;
}
static void printerFooter(bool busy){
 if(field.printerMode==Field::USB||field.printerMode==Field::Found){
  pill(10,255,136,56,"Trước",field.current.index&&!busy?white:muted,panel,5);
  pill(154,255,172,56,field.printerMode==Field::Found?"Quét máy in":"Làm mới",busy?muted:bg,busy?edge:cyan,5);
  pill(334,255,136,56,"Sau",printerNext()&&!busy?white:muted,panel,5);
 }else{
  pill(10,255,225,56,m.page==ATTENDANCE?"Sửa IP / cổng":"Sửa IP",white,panel,5);
  pill(245,255,225,56,"Làm mới",busy?muted:bg,busy?edge:cyan,5);
 }
}
static void printerTap(int x,int y){
 auto&f=field.printInput;bool attendance=m.page==ATTENDANCE;
 bool goBack=y<54&&x<123;
 if(f.edit==CameraForm::Address){
  if(y<49){
   if(x<95){f.begin(CameraForm::None);field.portEdit=false;}
   else if(x>=362)f.key(33);
   return;
  }
  if(x>=356&&y>=102&&y<310){
   if(field.portEdit){
    int n=atoi(f.draft);
    if(*f.draft&&(n<1||n>65535)){f.warning="Cổng hợp lệ từ 1 đến 65535";return;}
    field.tcpPort=n;field.portEdit=false;f.begin(CameraForm::None);return;
   }
   if(field.privateHost(f.draft))f.key(32);
   else f.warning="Nhập IPv4 riêng hợp lệ";
   return;
  }
  for(int i=0;i<12;i++)if(ipKey(i).contains(x,y)){
   if(field.portEdit){
    if(i==9){f.key(33);return;}
    if(i!=11&&strlen(f.draft)>=5){f.warning="Tối đa 5 chữ số";return;}
   }
   f.key(i==11?28:i);return;
  }
  return;
 }
 if(f.edit==CameraForm::Confirm){
  if(goBack||(x>=10&&x<230&&y>=249&&y<310))f.begin(CameraForm::None);
  else if(x>=240&&x<470&&y>=249&&y<310)field.inspectTarget(true,attendance);
  return;
 }
 if(goBack){
  if(field.printerMode==Field::Found||(attendance&&field.printerMode==Field::Setup)){m.set(UTILITIES);return;}
  if(field.printerMode==Field::Choose){field.discover(0);return;}
  bool result=field.printerMode==Field::OverLan||field.printerMode==Field::ViaCable;
  field.stop();
  if(result)field.printerMode=Field::Setup;
  else field.resetPrinter();
  return;
 }
 if(x<10||x>=470)return;
 if(field.printerMode==Field::Found&&x>=353&&y<54){field.stop();field.resetPrinter();return;}
 if(field.printerMode==Field::Choose){
  if(y<68||y>=245)return;
  if(x<235)field.usbInfo(0);
  else if(x>=245){field.printerMode=Field::Setup;f.begin(CameraForm::Address);}
  return;
 }
 if(field.printerMode==Field::Setup){
  if(attendance&&y>=142&&y<210){
   field.portEdit=true;f.begin(CameraForm::Address);f.key(33);
   if(field.tcpPort)snprintf(f.draft,sizeof f.draft,"%d",field.tcpPort);
   return;
  }
  if((y>=66&&y<(attendance?134:153))||(y>=255&&y<311&&!field.privateHost(f.address))){
   f.begin(CameraForm::Address);return;
  }
  if(y>=255&&y<311){
   if(x<235)field.inspectTarget(false,attendance);
   else if(x>=245)f.begin(CameraForm::Confirm);
  }
  return;
 }
 if(y<255||y>=311)return;
 bool busy=field.current.status==Field::Busy&&!field.failed;
 if(field.printerMode==Field::USB||field.printerMode==Field::Found){
  if(busy)return;
  int ix=field.current.index;
  bool found=field.printerMode==Field::Found;
  if(x<146&&ix>0)--ix;
  else if(x>=334&&printerNext())++ix;
  else if(x>=154&&x<326){if(found)ix=0;}
  else return;
  if(found)field.discover(ix);else field.usbInfo(ix);
 }else if(x<235){
  field.stop();field.printerMode=Field::Setup;if(!attendance)f.begin(CameraForm::Address);
 }else if(x>=245&&!busy){
  if(field.printerMode==Field::ViaCable){
   field.stop();field.printerMode=Field::Setup;f.begin(CameraForm::Confirm);
  }else field.inspectTarget(false,attendance);
 }
}
