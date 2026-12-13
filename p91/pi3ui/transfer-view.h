#pragma once
static void brief(int x,int y,int size,const char*name,Color c,int maxWidth){
 char out[280]{};
 auto rest=name;auto len=tw(size,name);
 if(len>maxWidth){
  int w=tw(size,"...");
  while(*rest){
   auto prev=rest;w+=glyph(size,rune(rest)).adv;
   if(w>maxWidth||rest-name>265){rest=prev;break;}
  }
  memcpy(out,name,rest-name);strcat(out,"...");name=out;
 }
 txt(x,y,size,name,c,-1,maxWidth);
}
static void importView(){
 auto& t=transfer.info;
 back("Tải tệp lên",false);
 char b[88];snprintf(b,sizeof b,"Trống %d,%d GiB",t.space/10,t.space%10);
 txt(467,28,3,transfer.ok?b:"",blue,1,122);
 if(t.ttl){
  auto& qr=transfer.linkQR;
  if(qr.n){
   int z=178/qr.n;
   card(10,62,184,184,9,0xffff);
   for(int y=0;y<qr.n;y++)for(int x=0;x<qr.n;x++)if(qr.cells[y*qr.n+x])
     box(102-qr.n*z/2+x*z,154-qr.n*z/2+y*z,z,z,0);
  }else{txt(104,134,5,"Mở địa chỉ",muted);txt(104,162,5,"bên phải",muted);}
  txt(332,80,4,"Quét QR hoặc mở địa chỉ",white,0,268);
  txt(332,111,5,t.address,cyan,0,270);
  card(202,134,268,60,12,panel);
  txt(236,164,4,"PIN",muted);
  txt(366,164,8,t.pin,white,0,185);
  snprintf(b,sizeof b,"Chung  ·  %02d:%02d",t.ttl/60,t.ttl%60);
  txt(335,222,4,t.ttl==1?"Đang kết thúc phiên":b,gold,0,259);
  pill(10,254,460,56,"Đóng phiên nhận",white,edge,5);
 }else{
  txt(240,93,7,"Tải vào thư mục Chung",white);
  txt(240,138,5,"Gửi tệp từ điện thoại hoặc máy tính",cyan);
  txt(240,178,4,"Chỉ mở trên mạng tin cậy trong 10 phút.",muted);
  txt(240,217,3,!transfer.ok?"Chưa kết nối dịch vụ tệp":transfer.failed?"Chưa gửi được yêu cầu":
      *t.reason?t.reason:"Pi dành 2 GiB trống cho hệ thống.",gold,0,449);
  pill(10,249,460,60,"Mở trang nhận tệp",transfer.ok?bg:muted,transfer.ok?cyan:edge,5);
 }
}
