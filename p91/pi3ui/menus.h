#pragma once
static constexpr Color violet=rgb(0xb59bff), ice=rgb(0x8ad6ff);
static void outlineCard(int x,int y,int w,int h,int r,Color fill,Color border){
 card(x,y,w,h,r,border);card(x+1,y+1,w-2,h-2,r-1,fill);
}
static void settingsIcon(int x,int y,Color c,Color fill){
 for(int j=0;j<3;j++){
  int cy=y+(j-1)*16,cx=x+(j==1?10:-9);
  line(x-22,cy,x+22,cy,2,c);disc(cx,cy,8,fill);disc(cx,cy,6,c);disc(cx,cy,2,fill);
 }
}
static void iconSun(int x,int y,Color c){
 disc(x,y,7,c);
 for(int j=0;j<8;++j){float a=j*.78539816f;
  line(x+lroundf(11*cosf(a)),y+lroundf(11*sinf(a)),x+lroundf(15*cosf(a)),y+lroundf(15*sinf(a)),1,c);}
}
static void iconAudio(int x,int y,Color c){
 card(x-14,y-5,9,11,2,c);
 for(int i=0;i<=7;++i)box(x-9+i,y-5-i,1,11+2*i,c);
 for(int j=0;j<2;++j){
  int r=j?14:8;
  for(int k=-9;k<=9;++k)disc(x+lroundf(r*cosf(k*.095f)),y+lroundf(r*sinf(k*.095f)),1,c);
 }
}
static void printerIcon(int x,int y,Color ink,Color paper){
 card(x-17,y-23,34,17,3,ink);
 box(x-14,y-20,28,8,paper);
 card(x-26,y-10,52,26,5,ink);
 disc(x+17,y-2,2,paper);
 card(x-20,y+4,40,12,2,paper);
 card(x-17,y+7,34,16,3,ink);
 box(x-11,y+11,22,2,paper);box(x-11,y+16,15,2,paper);
}
static void menu(bool more){
 back("");
 pill(126,5,116,44,"",violet,rgb(0x2b2653),6);
 for(int j=-10;j<=10;j++){
  int height=1+(10-abs(j))*(10-abs(j))/12;
  box(158+j,27-height,1,1+2*height,violet);
 }
 disc(168,18,2,white);txt(201,27,6,"AI",white);
 pill(250,5,150,44,"",cyan,rgb(0x103746),5);
 disc(273,27,11,cyan);disc(273,27,9,rgb(0x103746));
 line(273,27,279,21,1,cyan);disc(273,27,2,white);disc(268,30,1,cyan);
 txt(340,27,5,"IP Scanner",cyan,0,108);
 const char*titles[]={"Cáp LAN","Wi-Fi","Camera IP","Máy tính","Hệ thống","Quản lý tệp","Cài đặt","Thử jack","Thư viện ảnh","Tải tệp lên","Máy in","Máy chấm công"};
 const Color palette[]={cyan,blue,gold,violet,ice,cyan};
 const int order[]={0,1,2,3,5,8,4,7,6,9,10,11};
 if(m.page==EXTRAS){
  const Color shades[]={cyan,ice,gold,violet};
  const char*name[]={"Thư mục mạng","Thiết bị USB","Lịch âm dương","Máy tính cầm tay"};
  for(int i=0;i<4;i++){
   int x=10+i%2*294,y=61+i/2*102,c=x+83,h=y+30;Color a=shades[i];
   press::mark(x,y,166,94,14);
   outlineCard(x,y,166,94,14,mix(panel,a,14),mix(panel,a,86));
   if(!i){
    card(c-23,h-15,22,12,3,a);card(c-23,h-9,46,26,3,a);
    for(int j=-1;j<=1;j++)disc(c+11*j,h+4,3,panel);
   }else if(i==1){
    card(c-13,h-21,26,17,3,a);
    for(int j:{-1,1})box(c+5*j-2,h-17,4,7,panel);
    card(c-19,h-6,38,24,5,a);card(c-5,h+15,10,8,2,a);
    box(c-12,h+1,24,3,panel);disc(c+10,h+10,2,panel);
   }else if(i==2){
    card(c-21,h-17,42,36,6,a);card(c-18,h-8,36,24,3,panel);
    txt(c,h+4,5,"15",a);for(int j=-1;j<=1;j+=2)box(c+j*10,h-21,4,9,a);
   }else{
    outlineCard(c-17,h-20,34,41,5,panel,a);box(c-12,h-15,24,8,a);
    for(int j=0;j<6;j++)card(c-12+j%3*9,h-2+(j/3)*9,6,6,1,a);
   }
   txt(c,y+72,6,name[i],white,0,153);
  }
  Color tint=phone::request.active()?gold:cyan;
  press::mark(184,61,112,196,14);
  outlineCard(184,61,112,196,14,mix(panel,tint,24),mix(panel,tint,145));
  card(219,86,43,74,9,tint);
  card(222,90,37,66,6,panel);
  card(234,90,13,4,2,tint);card(234,151,13,2,1,tint);
  disc(240,122,11,tint);disc(240,122,8,panel);
  line(236,122,239,125,1,tint);line(239,125,245,118,1,tint);
  txt(240,186,5,"Pi Connect",white,0,104);
  txt(240,217,3,phone::request.active()?"Xác nhận":"Điện thoại",tint,0,104);
 }else for(int i=0;i<6;i++){
  int x=9+i%3*157,y=61+(i/3)*102,c=x+74,cy=y+33;Color a=palette[i];
  Color base=mix(panel,a,14),hue=mix(panel,a,38);
  press::mark(x,y,148,94,14);outlineCard(x,y,148,94,14,base,mix(hue,a,65));
  int k=order[i+(more?6:0)];
  if(k==0){
   card(c-24,cy-16,48,34,5,a);card(c-21,cy-13,42,28,3,base);
   for(int n=-3;n<=3;n++)box(c+n*5-1,cy-10,3,9,gold);
   box(c-11,cy+6,22,10,a);box(c-7,cy+2,14,8,a);
   box(c-7,cy+10,14,9,base);box(c-4,cy+7,8,8,base);
  }else if(k==1){
   for(int j=0;j<3;j++)for(int v=-25;v<=25;v++){
    float ang=v*.038f;int r=13+j*9;
    disc(c+lroundf(r*sinf(ang)),cy+16-lroundf(r*cosf(ang)),2,a);
   }
   disc(c,cy+14,4,a);
  }else if(k==2){
   card(c-24,cy-17,48,31,7,a);card(c-21,cy-14,42,25,5,base);
   disc(c,cy-2,11,a);disc(c,cy-2,8,hue);disc(c+2,cy-4,3,a);
   disc(c+16,cy-8,2,a);box(c-5,cy+13,10,7,a);card(c-15,cy+19,30,4,2,a);
  }else if(k==3){
   card(c-28,cy-19,56,36,5,a);card(c-25,cy-16,50,27,3,base);
   box(c-5,cy+16,10,5,a);card(c-16,cy+21,32,4,2,a);
   line(c-11,cy-8,c-5,cy-2,1,a);line(c-11,cy+4,c-5,cy-2,1,a);
   box(c,cy+3,11,3,a);
  }else if(k==4){
   for(int n=0;n<6;n++){int h=12+(7*n)%20;card(c-24+n*9,cy+13-h,5,h,2,a);}
   box(c-26,cy+18,53,3,a);
  }else if(k==5){
   card(c-29,cy-20,27,18,6,a);card(c-29,cy-14,58,34,6,a);
   card(c-25,cy-10,50,5,2,white);card(c-29,cy-6,58,26,6,mix(a,blue,80));
  }else if(k==6)settingsIcon(c,cy,a,hue);
  else if(k==7){
   for(int v=-40;v<=40;v++){
    float ang=v*.04f;disc(c+lroundf(20*sinf(ang)),cy-lroundf(20*cosf(ang)),2,a);
   }
   for(int side=-1;side<=1;side+=2)card(c+side*18-5,cy-2,11,21,4,a);
  }
  else if(k==8){
   outlineCard(c-25,cy-18,50,37,6,hue,a);
   disc(c+12,cy-8,5,gold);
   for(int j=-19;j<=19;j++){
    int h=bound(21-abs(j+7)*3/2,0,21);
    h=bound(14-abs(j-9)*5/4,h,21);
    box(c+j,cy+13-h,1,h,a);
   }
  }else if(k==9){
   line(c,cy-18,c,cy+6,2,a);line(c,cy-18,c-12,cy-6,2,a);line(c,cy-18,c+12,cy-6,2,a);
   card(c-23,cy+1,46,19,4,a);box(c-19,cy+1,38,15,base);
  }else if(k==10){
   printerIcon(c,cy,a,base);
  }else{
   outlineCard(c-25,cy-21,50,44,6,base,a);
   card(c-19,cy-15,38,9,2,a);box(c-15,cy-12,19,3,base);
   for(int j=0;j<9;j++)card(c-18+6*(j%3),cy+6*(j/3),4,4,1,a);
   disc(c+11,cy+7,8,a);disc(c+11,cy+7,6,base);
   line(c+11,cy+4,c+11,cy+7,1,a);line(c+11,cy+7,c+14,cy+9,1,a);
  }
  txt(c,y+73,5,titles[k],white,0,139);
 }
 pill(9,264,146,50,"Trước",white,panel,5);chevron(34,289,blue,false);
 pill(325,264,146,50,"Sau",white,panel,5);chevron(446,289,blue);
 pill(160,264,160,50,"",cyan,rgb(0x103746),5);
 txt(240,284,5,">_  Terminal",cyan);
 int current=m.page==EXTRAS?2:more?1:0;
 for(int k=0;k<3;k++)card(208+22*k,302,18,4,2,k==current?cyan:edge);
}
static void saveNotice(){
 if(!saveIssue)return;
 card(7,6,112,42,12,rgb(0x502a30));txt(63,27,1,"Lỗi lưu · Về",white);
}
static void settings(){
 back("Cài đặt");
 bool online=wifiState.is("online")||(*wifiState.ip&&wifiState.is("error"));
 for(int row=0;row<3;row++){
  int y=64+84*row,cy=y+37;
  Color accent=row==0?cyan:row==1?gold:violet;
  press::mark(10,y,460,75,15);outlineCard(10,y,460,75,15,panel,edge);
  card(23,y+12,51,51,14,mix(panel,accent,36));
  char detail[196]{},value[28]{};
  if(!row){
   netSymbol(48,cy+9,accent);
   const char* label=online?wifiState.name:wifiState.is("ap")?"Quét mã QR trên điện thoại":
    wifiState.is("idle")?(*wifiState.note?wifiState.note:"Chưa bật dịch vụ"):wifiState.is("offline")?"Chọn mạng hoặc quét QR":wifiState.note;
   snprintf(detail,sizeof detail,"%s",label);
   snprintf(value,sizeof value,"%s",online?"Đã kết nối":wifiState.is("ap")?"Đang phát":wifiState.is("offline")?"Ngoại tuyến":"Chi tiết");
  }else if(row==1){
   iconSun(48,cy,accent);
   char rate[44];
   if(!speed.available)snprintf(rate,sizeof rate,"Tự động");
   else if(indexHz(speed.current)<0)snprintf(rate,sizeof rate,"Phục hồi");
   else snprintf(rate,sizeof rate,"%d MHz",speed.current);
   if(m.sleepChoice==4)snprintf(detail,sizeof detail,"Luôn bật  ·  %s",rate);
   else snprintf(detail,sizeof detail,"Tắt sau %s  ·  %s",periods[m.sleepChoice],rate);
   snprintf(value,sizeof value,"%d%%",m.bright);
  }else{
   iconAudio(48,cy,accent);
   snprintf(detail,sizeof detail,"Jack 3,5 mm  ·  %s",m.speaker&&m.volume?"bật":"tắt");
   snprintf(value,sizeof value,"%d%%",m.volume);
  }
  txt(89,cy-12,6,!row?"Wi-Fi":row==1?"Màn hình":"Âm thanh",white,-1,237);
  txt(89,cy+14,3,detail,muted,-1,235);
  txt(423,cy,row?6:3,value,accent,1,102);chevron(446,cy,muted);
 }
 saveNotice();
}
static void slide(int y,int v,bool lamp){
 Color accent=lamp?gold:violet;
 outlineCard(10,y,460,91,15,panel,edge);
 txt(25,y+19,5,lamp?"Độ sáng":"Âm lượng",white,-1);
 char b[16];snprintf(b,sizeof b,"%d%%",v);txt(450,y+19,6,b,accent,1);
 int cy=y+60;
 for(int i=0;i<2;++i){int x=46+i*388;card(x-26,cy-23,52,46,11,edge);
  line(x-8,cy,x+8,cy,1,white);if(i)line(x,cy-8,x,cy+8,1,white);}
 int xx=93+(lamp?(v-10)*294/90:v*294/100);
 card(93,cy-5,294,10,5,edge);card(93,cy-5,xx-92,10,5,accent);disc(xx,cy,12,white);disc(xx,cy,7,accent);
}
static void displaySettings(){
 back("Màn hình");slide(63,m.bright,true);
 txt(14,175,5,"Tắt màn hình sau",white,-1);
 txt(463,175,2,hwLight?"Đèn nền PWM":"Độ sáng phần mềm",muted,1);
 for(int i=0;i<5;i++){
  int x=10+i*93;
  pill(x,191,88,48,periods[i],i==m.sleepChoice?bg:muted,i==m.sleepChoice?gold:panel,3);
 }
 outlineCard(10,250,460,60,13,panel,edge);
 txt(26,280,5,"Tốc độ màn hình",white,-1);
 char b[40];
 if(indexHz(speed.current)<0)snprintf(b,sizeof b,"Chế độ phục hồi");
 else snprintf(b,sizeof b,"%d MHz",speed.current);
 txt(424,280,5,speed.available?b:"Hệ thống quản lý",blue,1,172);
 if(speed.available)chevron(446,280,blue);
 saveNotice();
}
static void audioSettings(){
 back("Thử jack 3,5 mm");
 slide(63,m.volume,false);
 bool on=m.speaker&&m.volume;
 outlineCard(10,163,460,63,14,panel,m.speaker?mix(panel,violet,140):edge);
 iconAudio(46,194,on?violet:muted);
 txt(80,194,6,!m.speaker?"Đã tắt âm thanh":on?"Đã bật âm thanh":"Âm lượng 0%",white,-1,282);
 card(385,178,62,33,16,m.speaker?violet:edge);
 disc(m.speaker?430:401,194,12,m.speaker?bg:white);
 const char*hint=!m.speaker?"Chạm công tắc để bật lại":!m.volume?"Tăng âm lượng để thử":
  field.failed?"Chưa kết nối dịch vụ kiểm tra":*field.current.rows[0]?field.current.rows[0]:"Cắm tai nghe và bắt đầu với âm lượng nhỏ";
 txt(240,242,3,hint,field.failed||field.current.status==Field::Error?gold:muted,0,455);
 pill(10,262,460,48,"Thử jack",on?bg:muted,on?cyan:edge,6);saveNotice();
}
static void speedSettings(){
 back("Tốc độ màn hình");
 char b[80];
 if(indexHz(speed.current)<0)snprintf(b,sizeof b,"Chế độ phục hồi");
 else snprintf(b,sizeof b,"Đang dùng %d MHz",speed.current);
 txt(12,79,5,b,cyan,-1);
 txt(466,79,2,"Cảm ứng 1 MHz",muted,1);
 for(int i=0;i<6;i++){
  int x=10+(i%3)*155,y=100+(i/3)*57;
  bool active=speed.selected==rates[i],allowed=i<=indexHz(speed.saved)+1;
  snprintf(b,sizeof b,"%d MHz",rates[i]);
  outlineCard(x,y,149,50,12,active?cyan:allowed?panel:bg,active?cyan:allowed?edge:rgb(0x192b41));
  txt(x+74,y+25,5,b,active?bg:allowed?white:rgb(0x658099));
 }
 bool can=speed.selected!=speed.saved,recovery=indexHz(speed.saved)<0;
 txt(240,230,3,speed.message?speed.message:can?"Không xác nhận sau 15 giây sẽ tự hoàn tác.":recovery?"Thử 10 MHz để trở lại chế độ bình thường.":"Tăng từng mức và kiểm tra hình trước khi lưu.",muted,0,452);
 pill(10,255,179,54,recovery?"Thử 10 MHz":"Về 10 MHz",white,panel,5);
 pill(199,255,271,54,can?"Thử tốc độ đã chọn":"Chọn mức khác",can?bg:muted,can?cyan:edge,5);
 saveNotice();
}
static void trial(){
 box(0,0,W,H,bg);
 char b[80];snprintf(b,sizeof b,"Đang thử %d MHz",speed.selected);
 txt(17,28,7,b,white,-1);
 unsigned left=m.now<speed.deadline?unsigned((speed.deadline-m.now+999)/1000):0;
 snprintf(b,sizeof b,"Còn %u giây",left);txt(460,28,5,b,gold,1);
 constexpr Color colors[]={0xf800,0x07e0,0x001f,0xffe0,0x07ff,0xf81f,0xffff};
 for(int i=0;i<7;i++)box(16+64*i,58,64,53,colors[i]);
 for(int i=0;i<448;i++)box(16+i,117,1,22,mix(0,0xffff,i*256/447));
 for(int i=0;i<56;++i)for(int j=0;j<3;++j)box(16+i*8,145+j*8,8,8,(i+j)%2?0:0xffff);
 box(16,183,448,3,edge);int x=int(((m.now-speed.started)%3000)*828/3000);
 card(16+(x>414?828-x:x),177,34,15,7,cyan);
 txt(240,219,5,"Chỉ giữ nếu màu đúng, hình rõ và không sọc.",white,0,452);
 pill(10,250,220,58,"Hoàn tác",white,panel,5);
 bool ok=speed.canKeep(m.now);
 pill(240,250,230,58,ok?"Giữ mức này":"Đang kiểm tra...",ok?bg:muted,ok?cyan:edge,5);
}
