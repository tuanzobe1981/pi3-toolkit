#pragma once
#include "nature-gallery.h"
static bool galleryReady(){
 return field.photoReady&&field.received&&!field.failed&&field.current.status==Field::Ok;
}
static bool galleryNavigation(){
 return field.received&&!field.failed&&field.current.status!=Field::Busy;
}
static bool galleryNext(){
 if(!galleryNavigation())return false;
 const char*s=field.current.rows[5];
 if(!*s||strlen(s)>3||strspn(s,"0123456789")!=strlen(s))return false;
 int n=atoi(s);
 return n<=100&&field.current.index+1<n;
}
static bool galleryCards(){
 // Keep navigation available if just one of several personal files is bad.
 return nature::view<0&&!galleryReady()&&!galleryNext()&&
        !(galleryNavigation()&&field.current.index);
}
static void gallery(){
 if(nature::view>=0){nature::gallery();return;}
 auto& t=field.current;
 bool ready=galleryReady();
 if(field.largePhoto&&ready){tile(0,0,W,H,field.album);return;}
 bool busy=t.status==Field::Busy&&!field.failed;
 if(galleryCards()){
  nature::cards();
  const bool problem=field.failed||t.status==Field::Error;
  const char* status=field.failed?"Không đọc được ảnh cá nhân":
                     busy?"Đang mở ảnh cá nhân...":
                     *t.rows[4]&&strcmp(t.rows[4],"Chưa có ảnh")?t.rows[4]:
                     "Dùng Tải tệp lên để thêm ảnh cá nhân.";
  txt(240,239,3,status,problem?gold:muted,0,456);
  pill(10,255,225,56,"Làm mới",busy?muted:bg,busy?edge:cyan,5);
  pill(245,255,225,56,"Nền mặc định",busy?muted:ice,panel,5);
  return;
 }
 nature::header(false);
 if(ready){
  outlineCard(9,65,272,182,9,panel,edge);
  for(int j=0;j<176;j++)for(int i=0;i<264;i++)
   pixels[(j+68)*W+i+13]=field.album[(j*H/176)*W+i*W/264];
  txt(378,81,6,t.rows[0],cyan,0,179);
  brief(292,109,3,t.rows[1],white,174);
  txt(292,133,3,t.rows[2],muted,-1,174);
  txt(292,155,3,t.rows[3],muted,-1,174);
  txt(378,181,3,!strcmp(t.rows[4],"Xem ảnh")?"Chạm ảnh để phóng to":t.rows[4],gold,0,177);
  pill(289,201,181,46,"Nền mặc định",ice,panel,3);
 }else{
  txt(240,103,6,field.failed?"Không đọc được thư viện":busy?"Đang mở ảnh...":*t.rows[4]?t.rows[4]:"Chưa có ảnh",field.failed||t.status==Field::Error?gold:ice,0,442);
  txt(240,150,4,busy?"Vui lòng chờ":!field.failed&&*t.rows[1]?t.rows[1]:"Dùng Tải tệp lên để thêm ảnh.",muted,0,440);
  pill(146,199,188,48,"Nền mặc định",busy?muted:ice,panel,3);
 }
 pill(10,255,121,56,"Trước",galleryNavigation()&&t.index?white:muted,panel,5);
 pill(139,255,202,56,ready?"Đặt làm hình nền":"Làm mới",busy?muted:bg,busy?edge:cyan,5);
 pill(349,255,121,56,"Sau",galleryNext()?white:muted,panel,5);
}
static void galleryTap(int x,int y){
 if(nature::view>=0){nature::tap(x,y);return;}
 if(!field.largePhoto&&nature::tab(x,y)){nature::openView(nature::chosen<0?0:nature::chosen);return;}
 if(field.largePhoto){field.largePhoto=false;return;}
 if(y<54){
  if(x<123)m.set(MENU);
  else if(x>=350)m.set(IMPORT);
  return;
 }
 if(galleryCards()){
  int k=nature::cardAt(x,y);
  if(k>=0){nature::openView(k);nature::fromCard=true;return;}
  if(field.current.status==Field::Busy&&!field.failed)return;
  if(y>=255&&y<311){
   if(x>=10&&x<235)field.start(Field::Photo);
   else if(x>=245&&x<470)field.start(Field::Photo,0,false,-1,false,"wall-reset");
  }
  return;
 }
 if(field.current.status==Field::Busy&&!field.failed)return;
 bool ready=galleryReady();int ix=field.current.index;
 if(ready&&x>=9&&x<281&&y>=65&&y<247){field.largePhoto=true;return;}
 if(y>=199&&y<247&&(ready?(x>=289&&x<470):(x>=146&&x<334))){
  field.start(Field::Photo,ix,false,-1,false,"wall-reset");return;
 }
 if(y<255||y>=311)return;
 if(x>=10&&x<131&&galleryNavigation()&&ix>0)field.start(Field::Photo,ix-1);
 if(x>=349&&x<470&&galleryNext())field.start(Field::Photo,ix+1);
 if(x>=139&&x<341){
  if(!ready){field.start(Field::Photo);return;}
  char cmd[20]{};snprintf(cmd,sizeof cmd,"wall %d",ix);
  field.start(Field::Photo,ix,false,-1,false,cmd);
 }
}
