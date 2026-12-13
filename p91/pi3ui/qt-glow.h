#pragma once
#include "qt-layout.h"
extern "C" const unsigned char qtMask[];
extern "C" const unsigned short lakeExample[];
namespace qt_glow {
using namespace qt_layout;
// Monotonic, absolute positions. Even when SPI falls behind, there is no queue
// of pending frames. Keep a small still interval where neither band is active.
inline int step(){
 if(m.page!=HOME||m.asleep||nature::chosen>=0||wallpaper.present)return -1;
 int n=int(((m.now-m.entered)/frameMs)%cycleFrames);
 int stride=(!speed.available||speed.current>=16)?1:speed.current>=10?2:4;
 n-=n%stride;
 return n>=symbol.frames+name.frames?-1:n;
}
inline void draw(int frame){
 if(frame<0)return;
 bool text=frame>=symbol.frames;
 const auto& b=text?name:symbol;
 const auto* texture=qtMask+(text?size(symbol):0);
 int t=frame-(text?symbol.frames:0);
 // A slanted highlight with a short white core and longer cyan trail.
 int shift=b.h/4;
 int centre=(b.w+88+shift)*t/(b.frames-1)-32;
 int energy[88];
 for(int i=-56;i<32;i++){
  int v=i<0?i*4:i*7;
  int soft=224-abs(v),hard=bound(11-abs(i),0,11);
  energy[i+56]=(soft*soft*3)/800+hard*hard*2;
 }
 for(int y=0;y<b.h;y++){
  int x0=centre-y/4;
  int l=bound(x0-56,0,b.w),r=bound(x0+32,0,b.w);
  auto* row=pixels+(b.y+y)*W+b.x;
  const auto* mask=texture+y*b.w;
  for(int x=l;x<r;x++){
   int k=(energy[x-x0+56]*mask[x])>>8;
   if(k<4)continue;
   int c=row[x];
   int red=bound((c>>11)+(k*(60+mask[x])>>11),0,31);
   int green=bound(((c>>5)&63)+(k>>2),0,63);
   int blue=bound((c&31)+(k>>2),0,31);
   row[x]=Color((red<<11)|(green<<5)|blue);
  }
 }
}
}
