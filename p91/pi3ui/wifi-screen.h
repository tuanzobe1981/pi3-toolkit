#pragma once
#include <sys/stat.h>
#include <unistd.h>
#include <fcntl.h>
struct Network {
 char state[18]="idle",name[104]{},ip[52]{},note[180]{};
 int n=0; unsigned char cells[85*85]{};
 bool is(const char*s)const{return !strcmp(state,s);}
 bool qr(const char*file){
  n=0;FILE*f=fopen(file,"r");if(!f)return false;
  int w,h;bool ok=fscanf(f,"P1 %3d %3d",&w,&h)==2&&w>=29&&w<=85&&h==w;
  if(ok)for(int k=0;k<w*h;k++){
   char c;if(fscanf(f," %c",&c)!=1||(c!='0'&&c!='1')){ok=false;break;}
   cells[k]=c=='1';
  }
  fclose(f);if(ok)n=w;return ok;
 }
 void refresh(){
  *this=Network{};
  FILE*f=fopen("/run/pi3ui-wifi/status","r");if(!f)return;
  auto read=[&](char*line,size_t len){
   if(!fgets(line,len,f))return false;
   size_t i=strcspn(line,"\r\n");if(!line[i]&&!feof(f))return false;
   line[i]=0;return true;};
  bool ok=read(state,sizeof state)&&read(name,sizeof name)&&read(ip,sizeof ip)&&read(note,sizeof note);
  fclose(f);if(!ok){*this=Network{};return;}
  if(is("ap")&&!strcmp(ip,"192.168.4.1"))qr("/run/pi3ui-wifi/qr.pbm");
 }
 bool request(bool start){
  const char*temp="/run/pi3ui-wifi/.request-ui";
  int fd=open(temp,O_WRONLY|O_CREAT|O_TRUNC|O_CLOEXEC|O_NOFOLLOW,0600);
  if(fd<0)return false;
  const char*s=start?"start\n":"stop\n";
  bool ok=write(fd,s,strlen(s))==(ssize_t)strlen(s);if(close(fd))ok=false;
  if(!ok||rename(temp,"/run/pi3ui-wifi/request")){unlink(temp);return false;}
  return true;
 }
};
static Network wifiState;
static bool confirmNetwork=false,requestFailed=false;
#include "wifi-local.h"
#include "wifi-saved.h"
static void wifi(){
 back("Wi-Fi");
 auto& nw=wifiState;
 if(entry.diagnostic){
  txt(240,132,6,"Đang hiệu chuẩn cảm ứng",gold);
  txt(240,180,4,"Thoát hiệu chuẩn để thiết lập Wi-Fi.",muted);
  return;
 }
 if(entry.submitted){
  txt(240,142,6,"Đang gửi yêu cầu...",cyan);
  txt(240,184,4,"Vui lòng chờ Pi kiểm tra kết nối.",muted);
  return;
 }
 if(nw.is("ap")&&!nw.n){
  txt(240,120,6,"Chưa đọc được mã QR",gold);
  txt(240,169,4,requestFailed?"Chưa gửi được. Thử lại.":"Có thể nhập mật khẩu trên Pi.",muted);
  pill(241,258,118,49,"Gõ trên Pi",bg,cyan,3);
  pill(366,258,105,49,"Dừng phát",gold,panel,3);
  return;
 }
 if(nw.is("ap")&&nw.n){
  int s=218/nw.n,a=(238-s*nw.n)/2;
  card(10,65,218,218,8,0xffff);
  for(int y=0;y<nw.n;y++)for(int x=0;x<nw.n;x++)
    if(nw.cells[y*nw.n+x])box(a+x*s,55+a+y*s,s,s,0);
  txt(119,301,1,nw.name,cyan,0,214);
  txt(246,84,5,"1  Quét mã để kết nối",white,-1,222);
  txt(246,115,2,"Giữ kết nối khi điện thoại",muted,-1,218);
  txt(246,135,2,"báo không có Internet.",muted,-1,218);
  txt(246,171,5,"2  Mở trình duyệt",white,-1,216);
  txt(246,204,7,nw.ip,cyan,-1,218);
  txt(246,233,2,requestFailed?"Chưa gửi được. Thử lại.":"Chọn mạng và nhập mật khẩu.",requestFailed?gold:muted,-1,218);
  pill(241,258,118,49,"Gõ trên Pi",bg,cyan,3);pill(366,258,105,49,"Dừng phát",gold,panel,3);
  return;
 }
 if(confirmNetwork){
  txt(240,97,7,"Đổi Wi-Fi?",gold);
  txt(240,148,5,"Pi sẽ tạm ngắt Wi-Fi để phát mạng.");
  txt(240,177,4,"Kết nối SSH qua Wi-Fi có thể bị gián đoạn.",muted);
  pill(12,246,210,60,"Hủy",white,panel,5);pill(236,246,232,60,"Phát Wi-Fi",bg,gold,5);
  return;
 }
 bool online=nw.is("online")||(nw.is("error")&&*nw.ip);
 bool busy=nw.is("starting")||nw.is("joining")||nw.is("ap");
 Color a=online?cyan:busy?blue:gold;
 card(10,66,460,85,15,panel);
 disc(53,108,28,mix(panel,a,33));netSymbol(53,117,a);
 const char*what=online?"Đã kết nối":nw.is("joining")?"Đang kết nối...":busy?"Đang mở điểm phát...":
              nw.is("idle")?(*nw.note?"Đang chờ Wi-Fi":"Chưa bật dịch vụ Wi-Fi"):"Chưa kết nối Wi-Fi";
 txt(98,93,6,what,a,-1,355);
 txt(98,123,4,online?nw.name:busy?"Vui lòng chờ":nw.is("idle")?(*nw.note?nw.note:"Cần bật dịch vụ trên Pi"):"Nhập trên Pi hoặc quét mã QR",white,-1,350);
 const char*note=requestFailed?"Chưa gửi được yêu cầu":nw.is("error")?nw.note:busy?nw.note:online?nw.ip:"Kết nối mới sẽ lưu vào Pi";
 txt(240,171,4,note,nw.is("error")||requestFailed?gold:muted,0,454);
 if(!busy&&!nw.is("idle")){
  pill(10,190,460,49,"Mạng đã lưu",white,panel,5);
  chevron(445,214,cyan);
  pill(10,248,225,59,"Nhập trên Pi",bg,cyan,5);
  pill(245,248,225,59,"Quét mã QR",blue,panel,5);
 }
}
