#pragma once
#include "mouse-evdev.h"
#include "hw.h"

namespace mouse {
// One shared Touch keeps the same hit tests, page guards, slider behavior,
// pressed artwork and AI confirmation logic for both input sources.
template<class Source=Evdev> struct Pointer {
 Readers<Source> readers;
 int x=W/2,y=H/2,owner=-1;
 View page=BOOT;
 Ms entered=0;
 unsigned revision=0;
 bool motionOnly=false;
 Ms movingUntil=0;
 bool moving(Ms now)const{return now<movingUntil;}
 struct Frame {
  Pointer&p;Touch&t;
  bool blocked=false,dirty=false;
  int nextX=p.x,nextY=p.y;
  bool pending=false;
  // Clamp every report so a reversal at the edge is accurate. Commit just
  // once per burst, always before a button edge. Drags still visit every
  // intermediate hit test to preserve cancellation and slider semantics.
  void flush(){
   if(!pending)return;
   activity();p.x=nextX;p.y=nextY;pending=false;
  }
  void lost(int id){
   if(p.owner!=id)return;
   p.owner=-1;blocked=dirty=true;
   assist::hand={};t=Touch{};t.locked=false;t.up=4;
  }
  void activity(){
   m.touched=m.now;
   if(m.asleep){m.asleep=false;blocked=dirty=true;}
  }
  void move(int id,int dx,int dy){
   if(p.owner>=0&&p.owner!=id)return;
   int a=bound(nextX+dx,0,W-1),b=bound(nextY+dy,0,H-1);
   nextX=a;nextY=b;pending=true;
   if(p.owner==id){
    bool changed=p.x!=a||p.y!=b;
    flush();if(!changed)return;
    dirty=true;
    assist::handle(t,1,a,b);
    if(t.locked)lost(id);
   }
  }
  void button(int id,bool down){
   flush();
   if(down){
    activity();
    if(blocked||p.owner>=0||t.locked||t.samples||assist::hand.n)return;
    p.owner=id;
    // A digital edge is already debounced. Feed a complete contact even
    // when press and release arrived in the same read during a slow redraw.
    for(int i=0;i<2;i++)assist::handle(t,1,p.x,p.y);
    dirty=true;
   }else if(p.owner==id){
    for(int i=0;i<4;i++)assist::handle(t,0,p.x,p.y);
    p.owner=-1;dirty=true;
    // Queued clicks must not click through a new page or confirmation.
    blocked=true;
   }
  }
 };
 bool update(Touch&t,int state,int sx,int sy,bool switching=false){
  int wasX=x,wasY=y;
  bool present=readers.present(),drag=t.samples>=2&&t.target==BRIGHTNESS,pushed=t.pressed();
  Frame f{*this,t};
  f.blocked=switching||state>0||m.asleep||m.page==BOOT;
  bool changed=m.page!=page||m.entered!=entered||assist::revision!=revision;
  if(owner>=0&&(f.blocked||t.locked||changed))f.lost(owner);
  if(owner<0){
   // Give a finger priority until its debounced release, including AI taps.
   if(t.samples||assist::hand.n)f.blocked=true;
   if(assist::handle(t,state,sx,sy))f.dirty=true;
  }else m.touched=m.now;
  // A bounded read can end between BTN_LEFT and SYN_REPORT. Never carry
  // such a press into a newly displayed view or out of a finger gesture.
  auto discardPartial=[&](){
   for(auto&d:readers.slots)if(d.edges){
    d.clear();d.dropped=true;d.down=false;f.lost(d.id);
   }
  };
  if(changed||f.blocked)discardPartial();
  readers.poll(m.now,f);
  f.flush();
  if(f.blocked)discardPartial();
  page=m.page;entered=m.entered;revision=assist::revision;
  bool moved=x!=wasX||y!=wasY;
  if(moved)movingUntil=m.now+140;
  bool dirty=f.dirty||present!=readers.present()||pushed!=t.pressed()||
             (drag&&(!t.samples||t.target!=BRIGHTNESS));
  motionOnly=moved&&!dirty&&!changed&&!f.blocked&&!t.samples&&!assist::hand.n&&owner<0;
  return dirty||moved;
 }
 static constexpr int Width=14,Height=22;
 HwRect box{};
 Color under[Width*Height]{};
 View painted=BOOT;
 Ms paintedAt=0;
 unsigned paintedRevision=0;
 int brightness=0;
 static int scale(){return hwLight?100:m.bright;}
 void draw(){
  box={};
  if(!readers.present()||m.asleep||m.page==BOOT)return;
  // Mirror at the last few rows/columns so the tip always identifies the
  // exact logical pixel and the arrow remains visible in all four corners.
  static constexpr char arrow[][17]={
   "#","##","#o#","#oo#","#ooo#","#oooo#","#ooooo#","#oooooo#",
   "#ooooooo#","#oooooooo#","#ooooooooo#","#oooooooooo#",
   "#ooooooooooo#","#oooooooooooo#","#oooooo#######",
   "#ooo#ooo#","#oo##ooo#","#o#  #ooo#","##   #ooo#","#     #ooo#",
   "      #ooo#","       ###"
  };
  static_assert(Height==int(sizeof arrow/sizeof *arrow),"arrow height");
  int dx=x>W-16?-1:1,dy=y>H-Height?-1:1;
  box={dx<0?x-Width+1:x,dy<0?y-Height+1:y,Width,Height};
  for(int j=0;j<Height;j++)
   memcpy(under+j*Width,pixels+(box.y+j)*W+box.x,sizeof(Color)*Width);
  painted=m.page;paintedAt=m.entered;paintedRevision=assist::revision;brightness=scale();
  Color fill=owner<0?rgb(0xffffff):cyan;
  for(int j=0;j<int(sizeof arrow/sizeof *arrow);j++)
   for(int i=0;arrow[j][i];i++)if(arrow[j][i]!=' ')
    pixels[(y+j*dy)*W+x+i*dx]=arrow[j][i]=='#'?0:fill;
 }
 // A full draw has already populated pixels (and front for software dimming).
 // Reject stale backgrounds instead of copying them onto a new surface.
 bool fast(){
  if(!motionOnly||!box.w||owner>=0||m.asleep||!readers.present()||painted!=m.page||
     paintedAt!=m.entered||paintedRevision!=assist::revision||brightness!=scale())return false;
  HwRect old=box;
  for(int j=0;j<Height;j++)
   memcpy(pixels+(old.y+j)*W+old.x,under+j*Width,sizeof(Color)*Width);
  draw();
  if(brightness!=100){
   auto dim=[this](HwRect r){
    for(int j=0;j<Height;j++)for(int i=0;i<Width;i++){
     int k=(r.y+j)*W+r.x+i;front[k]=mix(0,pixels[k],brightness*256/100);
    }
   };
   dim(old);dim(box);
  }
  hw_show_cursor(brightness==100?pixels:front,old,box);
  motionOnly=false;
  return true;
 }
};
}
