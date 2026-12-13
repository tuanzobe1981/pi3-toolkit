#pragma once
#include "camera-view.h"
#include "album.h"
#include "printer-view.h"
// Snapshot labels are plain UTF-8 text. A report never supplies actions, URLs or paths.
static void fieldView(){
 if(m.page==PHOTO){gallery();return;}
 if((m.page==PRINTER||m.page==ATTENDANCE)&&printerFront()){printerHome();return;}
 if(m.page==CAMERA){
  if(device::mismatch){
   back("Camera IP",false);
   txt(240,113,6,"IP và hồ sơ camera không khớp",gold);
   txt(240,155,5,"Đã dừng trước khi mở hình.",white);
   txt(240,190,4,"Đối chiếu IP, MAC và hồ sơ trên Pi.",muted);
   pill(10,265,460,48,"Về danh sách",bg,cyan,5);return;
  }
  if(!field.watch&&field.camera.brand!=3){cameraHome();return;}
  if(field.watch&&field.frameReady&&field.camera.enlarged){cameraLarge();return;}
 }
 auto &t=field.current;
 bool net=m.page==LAN,wifi=m.page==WIFI_TEST,pc=m.page==PC,detail=field.page==Field::Detail;
 const bool on=field.received&&!field.failed;
 bool busy=t.status==Field::Busy&&!field.failed;
 Color tone=field.failed||t.status==Field::Error?red:t.status==Field::Warn?gold:busy?blue:cyan;
 back(m.page==ATTENDANCE?"Máy chấm công":m.page==PRINTER?printerTitle():net?(detail?"Chi tiết LAN":"Cáp LAN"):wifi?"Kiểm tra Wi-Fi":pc?"Máy tính":"Camera IP",false);
 const char*status=illustrationOnly?"Minh họa":field.failed?"Chưa kết nối":busy?"Đang đo...":
                     t.status==Field::Warn?"Chú ý":t.status==Field::Error?"Có lỗi":t.status==Field::Live?
                     (field.frameReady?"Đang xem":"Chờ hình"):pc?"Báo cáo":"Đã đo";
 if((net||wifi)&&!illustrationOnly&&!field.failed&&!busy){
  status=uplink::caption();
  tone=uplink::current==uplink::Wire||uplink::current==uplink::Wireless?cyan:gold;
 }
 if(m.page==PRINTER&&field.printerMode==Field::Found){
  pill(354,5,116,44,"Chọn cổng",cyan,panel,3);
 }else if(pc){
  pill(354,5,116,44,"Tải tệp lên",cyan,panel,3);
 }else pill(356,8,114,38,status,tone,mix(panel,tone,20),3);
 if(field.watch){
  if(!on||t.status!=Field::Live){
   txt(240,126,6,field.failed?"Chưa nhận được phản hồi":busy?"Đang mở hình...":t.rows[0],gold,0,455);
   if(on)txt(240,173,4,t.rows[1],muted,0,450);
  }else{
   if(field.frameReady)tile(10,63,320,180,field.image);
   else {card(10,63,320,180,10,panel);txt(170,153,5,"Đang chờ hình mới",gold);}
   outlineCard(338,63,132,180,12,panel,edge);
   const char*p=t.rows[1];
   for(int y=84;*p&&y<231;y+=19){
    const char*begin=p;int w=0;
    while(*p){const char*next=p;w+=glyph(3,rune(next)).adv;if(w>116)break;p=next;}
    char text[94]{};memcpy(text,begin,p-begin);txt(404,y,3,text,ice,0,118);
    while(*p==' ')p++;
   }
  }
  txt(12,282,5,on?t.rows[0]:"Camera IP",white,-1,296);
  pill(322,255,148,56,"Dừng",bg,gold,5);
  return;
 }
 if(on){
  for(int i=0;i<6;i++){
   int y=60+31*i;
   if(!i)card(10,y,460,32,9,mix(panel,tone,27));
   else if(i>1)box(18,y,444,1,edge);
   if(!*t.rows[i])continue;
   if(!i)disc(27,y+16,5,tone);
   int x=i?23:43;
   bool concern=(m.page==PRINTER||m.page==ATTENDANCE)&&(t.status==Field::Error||t.status==Field::Warn)&&(i==1||i==2||i==3);
   txt(x,y+16,i?5:6,t.rows[i],i&&!concern?white:tone,-1,464-x);
  }
 }else{
  txt(240,127,6,field.failed?"Chưa nhận được phản hồi":pc?"Đang đọc báo cáo...":"Đang kiểm tra...",field.failed?gold:ice);
  txt(240,170,4,field.failed?"Kiểm tra dịch vụ rồi thử lại.":"Vui lòng chờ",muted);
 }
 if(m.page==PRINTER||m.page==ATTENDANCE){printerFooter(busy);return;}
 if(net||wifi){
  pill(10,255,148,56,wifi?"Đổi Wi-Fi":detail?"Tổng quan":"Chi tiết",white,panel,5);
  pill(166,255,148,56,"Đo tốc độ",busy?muted:bg,busy?panel:cyan,5);
  pill(322,255,148,56,"Đo lại",white,edge,5);
 }else{
  const bool canView=on&&!busy&&t.status==Field::Ok;
  pill(10,255,136,56,"Trước",t.index&&!busy?white:muted,panel,5);
  pill(154,255,172,56,pc?"Làm mới":canView?"Xem trực tiếp":"Thử lại",bg,cyan,5);
  pill(334,255,136,56,"Sau",t.index<99&&!busy?white:muted,panel,5);
 }
}
static void fieldTap(int x,int y){
 if(m.page==CAMERA&&device::mismatch){
  if((x<123&&y<54)||(x>=10&&x<470&&y>=265&&y<313))m.set(IPSCAN);
  return;
 }
 if(m.page==CAMERA&&device::pending.index>=0){
  if(x<123&&y<54)m.set(device::fromScanner?IPSCAN:HOME);
  return;
 }
 if(device::fromScanner&&m.page==device::destination&&y<54&&x<123&&
    (m.page==CAMERA?(!field.watch&&field.camera.edit==CameraForm::None):field.printInput.edit==CameraForm::None)){
  m.set(IPSCAN);return;
 }
 if(m.page==PHOTO){galleryTap(x,y);return;}
 if(m.page==PRINTER||m.page==ATTENDANCE){printerTap(x,y);return;}
 if(m.page==CAMERA){
  auto&cam=field.camera;
  if(!field.watch&&cam.brand!=3){cameraHomeTap(x,y);return;}
  if(field.watch){
   if((cam.enlarged&&field.frameReady&&y<270)||(!cam.enlarged&&field.frameReady&&x>=10&&x<330&&y>=63&&y<243)){
    cam.enlarged=!cam.enlarged;return;
   }
   if((y<54&&x<123)||(x>=322&&y>=(cam.enlarged&&field.frameReady?270:252))){
    cam.enlarged=false;
    if(cam.brand==3)field.start(Field::Cam,field.current.index);
    else field.brandInfo();
   }
   return;
  }
  if(y<54&&x<123){field.stop();cam.clear();return;}
 }
 if(y<54){
  if(x<123)m.set(m.page==LAN?m.lanFrom:MENU);
  else if(m.page==PC&&x>=347)m.set(IMPORT);
  return;
 }
 if(y<252||y>313||x<9||x>=471)return;
 const int ix=field.current.index;
 const bool busy=field.current.status==Field::Busy&&!field.failed;
 if(m.page==LAN||m.page==WIFI_TEST){
  if(x<158){
   if(m.page==WIFI_TEST)m.set(WIFI);
   else field.start(field.page==Field::Net?Field::Detail:Field::Net);
  }else if(x>=166&&x<314&&!busy)field.start(m.page==LAN?Field::Net:Field::Wifi,0,false,-1,true);
  else if(x>=322)field.start(field.page);
  return;
 }
 if(x<146){if(ix>0&&!busy)field.start(field.page,ix-1);}
 else if(x>=334){if(ix<99&&!busy)field.start(field.page,ix+1);}
 else if(x>=154&&x<326)field.start(field.page,ix,m.page==CAMERA&&field.received&&!field.failed&&field.current.status==Field::Ok);
}
void Field::example(View v){
 if(!illustrationOnly||live)return;
 auto fill=[&](const char*a,const char*b,const char*c,const char*d,const char*e,const char*f){
  const char *examples[]={a,b,c,d,e,f};int i=0;for(auto s:examples)snprintf(current.rows[i++],sizeof current.rows[0],"%s",s);
  received=true;current.status=Ok;
 };
 if(v==LAN&&page==Detail)fill("Địa chỉ MAC   02:00:00:00:00:01","Mặt nạ   255.255.255.0","Cấp IP   DHCP","Đã nhận   135,8 MiB","Đã gửi   17,2 MiB","Lỗi nhận   0    ·    Lỗi gửi   0");
 else if(v==LAN)fill("Đã cắm cáp · Có liên kết","Tốc độ   100 Mb/s  ·  Song công toàn phần","IPv4   192.0.2.12/24","Gateway   192.0.2.1  ·  1,4 ms","DNS   192.0.2.1  ·  Phản hồi tốt","Internet   Đã kết nối");
 else if(v==WIFI_TEST)fill("Wi-Fi   Mạng minh họa","IPv4   192.0.2.12/24","Tín hiệu   -58 dBm  ·  2,4 GHz","Gateway   192.0.2.1  ·  4,2 ms","Tải xuống   23,1 Mb/s","Tải lên   8,4 Mb/s");
 else if(v==CAMERA)fill("Camera 1/2 · Cổng chính","192.0.2.14 · HTTPS","Ảnh JPEG · Tối đa 4 ảnh/giây","Chỉ xem trong mạng nội bộ","Không thu âm hay lưu ảnh","Chạm Xem để bắt đầu");
 else if(v==PHOTO){
  fill("Ảnh 1 / 3","Hình nền.png","480 × 320","Hình ảnh","Xem ảnh","3");
  memcpy(album,lakeExample,sizeof album);photoReady=true;
 }
 else if(v==PC)fill("Báo cáo 1/2 A37C · 12/12/26 08:25","Windows 10 · 64 bit · 19045","CPU 18% · 8 luồng","RAM trống 3,2/8,0 GiB","Ổ hệ thống trống 115,0/237,0 GiB","Mạng · 1 kết nối vật lý");
 else if(v==ATTENDANCE&&printerMode==OverLan)fill("LAN · Máy chấm công","IPv4 Pi   192.168.1.82","IPv4 thiết bị   192.168.1.42","Ping   1,6 ms","TCP   Chưa chọn cổng","Đã nhận phản hồi ping");
 else if(v==PRINTER&&printerMode==Found)fill("1/2 USB · Máy in mẫu","Nhận dạng IEEE 1284","Chưa thấy cờ hết giấy","Đang được chọn","Chưa thấy cờ lỗi","Minh họa · Chỉ đọc trạng thái");
 else if(v==PRINTER&&printerMode==USB){
  fill("USB 1/2 · Máy in mẫu","Nhận dạng IEEE 1284","Có cờ hết giấy","Đang được chọn","Có cờ lỗi chung","Cờ USB có thể không đủ thông tin");
  current.status=Warn;
 }
 else if(v==PRINTER&&printerMode==OverLan){
  fill("LAN · Máy in mẫu","IPP · Đã dừng","Kẹt giấy","Xem thêm trên bảng máy in","","");
  current.status=Error;
 }
}
