#pragma once
#include "usb-info.h"
namespace usbpage {
static usbinfo::Info info;
inline const char*title(usbinfo::Kind k){
 using namespace usbinfo;
 switch(k){
 case Storage:return "USB dữ liệu";
 case Wifi:return "USB Wi-Fi";
 case Ethernet:return "USB Ethernet";
 case Camera:return "Webcam USB";
 case Audio:return "Âm thanh USB";
 case Keyboard:return "Bàn phím USB";
 case Mouse:return "Chuột USB";
 case Hid:return "USB HID";
 case Serial:return "USB nối tiếp";
 case Bluetooth:return "USB Bluetooth";
 case Phone:return "Điện thoại";
 case Composite:return "USB đa chức năng";
 case Printer:return "Máy in USB";
 default:return "Thiết bị USB";
 }
}
inline void draw(){
 const auto&i=info;
 back(title(i.kind));char b[136]{};
 outlineCard(10,61,460,66,13,mix(panel,cyan,15),mix(edge,cyan,85));
 line(41,111,41,78,1,cyan);line(35,83,41,76,1,cyan);line(47,83,41,76,1,cyan);
 disc(41,110,4,cyan);line(31,92,41,101,1,cyan);disc(31,91,3,cyan);
 line(41,99,52,90,1,cyan);box(49,85,6,6,cyan);
 brief(73,82,6,i.model[0]?i.model:title(i.kind),white,381);
 snprintf(b,sizeof b,"%.63s%s%.11s",*i.maker?i.maker:"Chưa rõ hãng",*i.vidpid?"  ·  ":"",i.vidpid);
 brief(73,106,3,b,cyan,376);
 auto row=[](int y,const char*key,const char*value){
  txt(17,y,4,key,muted,-1,125);brief(148,y,5,*value?value:"Chưa có dữ liệu",white,315);
 };
 snprintf(b,sizeof b,"%.47s%s%.19s%s",i.port,*i.speed?"  ·  ":"",i.speed,*i.speed?" Mb/s":"");
 row(147,"Cổng USB",b);
 row(177,"Driver",*i.driver?i.driver:"Chưa thấy driver");
 if(i.kind==usbinfo::Storage){
  if(i.bytes)snprintf(b,sizeof b,"%llu,%llu GiB",(unsigned long long)(i.bytes>>30),
        (unsigned long long)(((i.bytes&0x3fffffffULL)*10)>>30));
  else strcpy(b,"Chưa đọc được dung lượng");
  row(207,"Dung lượng",b);
 }else if(i.kind==usbinfo::Wifi||i.kind==usbinfo::Ethernet)row(207,"Giao diện",*i.iface?i.iface:"Chưa thấy giao diện mạng");
 else row(207,"Phân loại",title(i.kind));
 const char*status=!*i.driver?"Kiểm tra driver phù hợp với mẫu thiết bị.":
   i.kind==usbinfo::Storage?"Chỉ đọc thông tin ổ, không mở tệp.":
   i.kind==usbinfo::Wifi||i.kind==usbinfo::Ethernet?"Giữ nguyên kết nối mạng hiện tại.":
   i.kind==usbinfo::Camera?"Đã nhận webcam. Chưa bật camera.":
   i.kind==usbinfo::Audio?"Đã nhận thiết bị. Chưa thu hoặc phát âm.":
   "Đã nhận thiết bị. Chưa thử truyền dữ liệu.";
 txt(240,240,4,status,*i.driver?cyan:gold,0,450);
 pill(10,264,460,48,"Kiểm tra lại",bg,cyan,5);
}
inline void demo(int k){
 info=usbinfo::Info{};
 const usbinfo::Kind kinds[]={usbinfo::Storage,usbinfo::Wifi,usbinfo::Camera,usbinfo::Audio};
 const char*labels[]={"Ổ USB mẫu","Bộ thu Wi-Fi mẫu","Webcam mẫu","Bộ âm thanh mẫu"};
 const char*drivers[]={"usb-storage","rtl8xxxu","uvcvideo","snd-usb-audio"};
 info.kind=kinds[k];strcpy(info.model,labels[k]);strcpy(info.maker,"Minh họa");
 strcpy(info.driver,drivers[k]);strcpy(info.vidpid,"0000:0000");strcpy(info.speed,k==3?"12":"480");
 strcpy(info.port,"1-1.3");info.number=5;if(!k)info.bytes=32000000000ULL;
 if(k==1)strcpy(info.iface,"wlan1");
}
}
