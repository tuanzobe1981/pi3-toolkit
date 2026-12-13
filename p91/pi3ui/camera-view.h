#pragma once
static KeyRect ipKey(int k){return {6+(k%3)*116,102+(k/3)*53,112,49};}
static void cameraEditor(bool printer=false){
 auto&f=printer?field.printInput:field.camera;
 bool port=printer&&field.portEdit;
 if(f.edit==CameraForm::Confirm){
  back("Nối thẳng",false);
  txt(240,90,6,"Cáp LAN từ Pi đến camera",white);
  txt(240,130,5,"Nếu cổng LAN chưa có IPv4, Pi sẽ thử",muted);
  txt(240,156,5,"dùng địa chỉ tạm khi xem hình.",muted);
  txt(240,201,5,"Camera cần được cấp nguồn riêng.",gold);
  pill(10,249,220,61,"Hủy",white,panel,5);pill(240,249,230,61,"Xem hình",bg,cyan,5);
  return;
 }
 box(0,0,W,H,bg);
 const bool ip=f.edit==CameraForm::Address,pass=f.edit==CameraForm::Password;
 pill(6,4,87,43,"Hủy",blue,panel);pill(364,4,110,43,"Xóa hết",red,panel);
 txt(233,25,6,ip?(printer?(port?"Cổng TCP":m.page==ATTENDANCE?"IPv4 máy chấm công":"IPv4 máy in"):"IPv4 camera"):pass?"Mật khẩu":"Tên đăng nhập",white);
 card(6,51,468,45,10,rgb(0x0d263d));
 auto n=strlen(f.draft);
 if(f.warning)txt(18,73,5,f.warning,gold,-1,330);
 else if(pass){
  int k=bound(int(n),0,27);
  if(n>27)txt(18,73,3,"…",muted,-1);
  for(int i=0;i<k;i++)disc(39+11*i,73,3,white);
  box(43+k*11,61,2,24,cyan);
 }else{
  const char*p=f.draft;while(*p&&tw(6,p)>330)p++;
  if(p!=f.draft)txt(18,73,3,"…",muted,-1);
  if(port&&!*p)txt(47,73,4,"Để trống để chỉ ping",muted,-1,299);
  txt(36,73,6,p,white,-1,333);box(39+tw(6,p),61,2,24,cyan);
 }
 char count[24];snprintf(count,sizeof count,"%d/%d",int(n),port?5:f.limit());
 txt(460,73,3,count,blue,1);
 if(ip){
  for(int i=0;i<12;i++){
   auto r=ipKey(i);const char*labels[]={"1","2","3","4","5","6","7","8","9",".","0","Xóa"};
   if(port&&i==9){pill(r.x,r.y,r.w,r.h,"Bỏ cổng",blue,panel,5);continue;}
   pill(r.x,r.y,r.w,r.h,labels[i],i==11?red:white,i==11?rgb(0x372437):panel,7);
  }
  pill(356,102,118,208,"Xong",bg,cyan,6);
 }else{
  const int old=entry.layout;const bool caps=entry.caps;
  entry.layout=f.layout;entry.caps=f.shift;
  for(int i=0;i<32;i++)keyDraw(i);
  entry.layout=old;entry.caps=caps;
  auto r=keyBox(32);pill(r.x,r.y,r.w,r.h,"Xong",bg,cyan,5);
 }
}
static void cameraHome(){
 auto&f=field.camera;
 if(f.brand<0){
  back("Camera IP",false);
  if(camerabar::badge==camerabar::Identified)camerabar::icon(130,12);
  pill(308,5,161,44,"Tìm IP · LAN",cyan,rgb(0x103746),5);
  const Color hue[]={red,cyan,gold,ice};
  for(int i=0;i<4;i++){
   int x=10+235*(i%2),y=64+127*(i/2),cx=x+112;
   outlineCard(x,y,225,118,15,mix(panel,hue[i],10),mix(panel,hue[i],110));
   if(i==3){
    for(int n=0;n<3;n++){
     disc(cx-15,y+24+n*10,2,hue[i]);card(cx-7,y+22+n*10,24,4,1,hue[i]);
    }
   }else{
    card(cx-25,y+17,50,32,7,hue[i]);card(cx-22,y+20,44,26,5,panel);
    disc(cx,y+33,10,hue[i]);disc(cx,y+33,7,panel);disc(cx+2,y+31,3,hue[i]);
    disc(cx+16,y+26,2,hue[i]);line(cx,y+49,cx,y+54,1,hue[i]);box(cx-12,y+53,25,3,hue[i]);
   }
   txt(cx,y+81,7,CameraForm::title(i),white);
   txt(cx,y+103,1,i==3?"Hồ sơ có sẵn":"Nhập IP và tài khoản",muted);
  }
  return;
 }
 if(f.edit!=CameraForm::None){cameraEditor();return;}
 back(CameraForm::title(f.brand),false);
 txt(462,28,3,"Camera IP",ice,1);
 const char*keys[]={"Địa chỉ IP","Tài khoản","Mật khẩu"};
 const char*vals[]={f.address,*f.user?f.user:"Chạm để nhập",*f.password?"********":"Chạm để nhập"};
 for(int i=0;i<3;i++){
  int y=61+54*i;
  outlineCard(10,y,460,49,12,panel,edge);
  txt(24,y+24,5,keys[i],muted,-1);
  bool on=i==0||(i==1?*f.user:*f.password);
  txt(420,y+24,5,vals[i],on?white:ice,1,251);chevron(446,y+24,blue);
 }
 bool ok=*f.user&&*f.password;
 txt(240,238,3,field.failed?"Dịch vụ chưa sẵn sàng":
     field.current.status==Field::Error?field.current.rows[0]:"Kiểm tra IP và cấp nguồn riêng cho camera.",gold,0,448);
 pill(10,261,225,49,"Xem qua LAN",ok?bg:muted,ok?cyan:edge,5);
 pill(245,261,225,49,"Nối thẳng",ok?bg:muted,ok?gold:edge,5);
}
static void cameraHomeTap(int x,int y){
 auto&f=field.camera;
 if(f.edit==CameraForm::Confirm){
  if(y<54&&x<123)f.begin(CameraForm::None);
  if(y>=249&&y<310){if(x>=240)field.brandView(true);else f.begin(CameraForm::None);}
  return;
 }
 if(f.edit!=CameraForm::None){
  if(y<49){
   if(x<95)f.begin(CameraForm::None);
   else if(x>=362)f.key(33);
   return;
  }
  if(f.edit==CameraForm::Address){
   if(x>=356&&y>=102&&y<310){f.key(32);return;}
   for(int i=0;i<12;i++)if(ipKey(i).contains(x,y)){f.key(i==11?28:i);return;}
  }else f.key(keyAt(x,y));
  return;
 }
 if(y<54&&x<123){
  if(f.brand<0)m.set(MENU);
  else {field.stop();f.clear();}
  return;
 }
 if(f.brand<0){
  if(x>=308&&x<469&&y>=5&&y<49){m.set(CAMIP);return;}
  for(int i=0;i<4;i++)if(KeyRect{10+235*(i%2),64+127*(i/2),225,118}.contains(x,y)){
   f.choose(i);if(i<3&&*device::preset)strcpy(f.address,device::preset);
   if(i==3)field.start(Field::Cam);else field.brandInfo();
   return;
  }
  return;
 }
 if(x<10||x>=470)return;
 if(y>=61&&y<221&&(y-61)%54<49){f.begin(CameraForm::Edit(1+(y-61)/54));return;}
 if(y>=261&&y<310){
  if(!*f.user){f.begin(CameraForm::User);return;}
  if(!*f.password){f.begin(CameraForm::Password);return;}
  if(x<235)field.brandView(false);
  else if(x>=245)f.begin(CameraForm::Confirm);
 }
}
static void cameraLarge(){
 box(0,0,W,H,bg);
 for(int y=0;y<270;y++){
  const Color*p=field.image+(y*2/3)*320;
  Color*q=pixels+y*W;
  for(int x=0;x<480;x++)q[x]=p[x*2/3];
 }
 txt(18,295,5,"Chạm ảnh để thu nhỏ",white,-1);
 pill(322,274,148,42,"Dừng",bg,gold,5);
}
