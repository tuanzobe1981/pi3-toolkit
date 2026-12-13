#pragma once
namespace phone {
struct State {
 char tag[17]{},ip[49]{};
 int linked=0,usb=0,printers=0,ap=0,seconds=0,tasks=0;
};
struct Invitation {
 char id[65]{},name[257]{},ip[49]{},method[97]{},code[9]{};
 bool active()const{return id[0]!=0;}
};
static State state;
static Invitation request;
[[maybe_unused]] static bool headless=false;
enum Icon {None,Phone,Disk,Paper};
inline bool show(Icon k){
 return !illustrationOnly&&(k==Phone?(state.linked>0||request.active()):k==Disk?state.usb>0:state.printers>0);
}
inline int rightEdge(){return camerabar::badge!=camerabar::Hidden?204:264;}
inline Icon at(int x,int y){
 if(y<0||y>=42||m.asleep||m.page!=HOME)return None;
 int end=rightEdge();
 for(Icon k:{Phone,Disk,Paper})if(show(k)){
  if(x>=end-40&&x<end)return k;
  end-=40;
 }
 return None;
}
inline void symbol(Icon k,int x,int y){
 Color c=k==Phone?(request.active()?gold:cyan):k==Disk?blue:purple;
 press::mark(x-18,y-14,36,28,8);
 card(x-18,y-14,36,28,8,mix(bg,c,34));
 if(k==Phone){
  card(x-7,y-11,15,22,4,c);card(x-5,y-9,11,16,2,panel);
  box(x-2,y+8,5,2,panel);disc(x+9,y-8,4,c);
 }else if(k==Disk){
  line(x,y-8,x,y+8,1,c);disc(x,y+8,2,c);
  line(x-3,y-5,x,y-9,1,c);line(x,y-9,x+3,y-5,1,c);
  line(x-7,y-1,x,y+5,1,c);disc(x-7,y-2,2,c);
  line(x,y+1,x+7,y-4,1,c);box(x+5,y-6,5,5,c);
 }else{
  card(x-7,y-9,15,9,2,c);card(x-11,y-4,23,10,2,c);
  card(x-8,y+1,17,9,2,panel);box(x-6,y+3,13,7,c);
  box(x-4,y+5,9,1,panel);box(x-4,y+7,9,1,panel);
 }
}
inline int strip(int room){
 int end=rightEdge();
 for(Icon k:{Phone,Disk,Paper})if(show(k)){
  symbol(k,end-20,15);end-=40;
 }
 if(end==rightEdge())return room;
 return bound(end-(top.lan?90:55),0,room);
}
}
