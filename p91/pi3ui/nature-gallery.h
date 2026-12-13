#pragma once
namespace nature {
static void header(bool moving,bool cards=false){
 back("",false);
 pill(130,5,213,44,moving?"Ảnh của tôi":cards?"Phát ảnh động":"Ảnh động",cyan,rgb(0x123451),5);
 chevron(316,27,cyan,!moving);
 pill(354,5,116,44,"Tải tệp lên",cyan,panel,3);
}
// Read only the thumbnail pixels from frame zero of each embedded clip.
// This avoids three full decodes per touch redraw and needs no image files.
constexpr int cardTop=88,cardWidth=148,cardHeight=136,thumbW=138,thumbH=92;
static int cardLeft(int k){return 9+157*k;}
static_assert(num==3&&thumbW*H==thumbH*W,"Check gallery layout");
static int cardAt(int x,int y){
 if(y>=cardTop&&y<cardTop+cardHeight)
  for(int k=0;k<num;k++)if(x>=cardLeft(k)&&x<cardLeft(k)+cardWidth)return k;
 return -1;
}
static void cards(){
 header(false,true);
 txt(10,71,6,"Thiên nhiên",white,-1,190);
 txt(469,71,3,"Chạm vào ảnh để xem",muted,1,255);
 for(int k=0;k<num;k++){
  int left=cardLeft(k);
  press::mark(left,cardTop,cardWidth,cardHeight,10);
  outlineCard(left,cardTop,cardWidth,cardHeight,10,panel,chosen==k?cyan:edge);
  const auto* clip=natureAtlas+size_t(k)*atlasBytes/num;
  for(int y=0;y<thumbH;y++)for(int x=0;x<thumbW;x++){
   int sx=(2*x+1)*W/(2*thumbW),sy=(2*y+1)*H/(2*thumbH);
   const auto* p=clip+((sy/side)*(W/side)+sx/side)*block;
   int code=p[512+(sy%side)*side+sx%side];
   pixels[(cardTop+5+y)*W+left+5+x]=reinterpret_cast<const Color*>(p)[code];
  }
  int cy=cardTop+116;
  disc(left+20,cy,11,cyan);
  for(int j=-5;j<=5;j++)box(left+17,cy+j,9-abs(j)*3/2,1,bg);
  txt(left+88,cy,5,labels[k],white,0,110);
 }
}
static void gallery(){
 const auto* image=decode(view,frame());
 if(full){tile(0,0,W,H,image);return;}
 header(true);
 outlineCard(9,65,272,182,9,panel,edge);
 for(int y=0;y<176;y++)for(int x=0;x<264;x++)
  pixels[(y+68)*W+x+13]=image[((2*y+1)*H/352)*W+(2*x+1)*W/528];
 txt(378,83,6,labels[view],cyan,0,179);
 char pos[32];snprintf(pos,sizeof pos,"Thiên nhiên · %d / %d",view+1,num);
 txt(378,111,3,pos,white,0,178);
 txt(378,137,3,"480 × 320  ·  8 giây",muted);
 txt(378,174,3,note?note:chosen==view?"Đang làm hình nền":"Chạm ảnh để phóng to",gold,0,178);
 pill(289,201,181,46,"Nền mặc định",ice,panel,3);
 pill(10,255,121,56,"Trước",white,panel,5);
 pill(139,255,202,56,"Đặt làm hình nền",bg,cyan,5);
 pill(349,255,121,56,"Sau",white,panel,5);
}
static void openView(int n){
 if(field.page!=Field::Off)field.stop();
 view=(n+num)%num;full=false;since=m.now;note=nullptr;noteTill=0;
}
static bool tab(int x,int y){return x>=130&&x<343&&y>=5&&y<49;}
static void tap(int x,int y){
 if(full){full=false;return;}
 if(y<54){
  if(x<123&&fromCard){closeView();field.start(Field::Photo);}
  else if(x<123)m.set(MENU);
  else if(tab(x,y)){closeView();field.start(Field::Photo);}
  else if(x>=350)m.set(IMPORT);
  return;
 }
 if(x>=9&&x<281&&y>=65&&y<247){full=true;return;}
 if(x>=289&&x<470&&y>=201&&y<247){
  // The existing media service owns the custom still. Its success reply
  // clears the scene preference exactly as on the personal photo tab.
  closeView();field.start(Field::Photo,0,false,-1,false,"wall-reset");return;
 }
 if(y<255||y>=311)return;
 if(x>=10&&x<131)openView(view-1);
 else if(x>=349&&x<470)openView(view+1);
 else if(x>=139&&x<341){
  if(select(view)){m.set(HOME);return;}
  note="Không lưu được nền";noteTill=m.now+2500;
 }
}
}
