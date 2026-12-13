#pragma once
// Only one button is tracked. Pixel coordinates always match the original hit
// areas and do not move during a press. Rendering uses no heap or busy wait.
namespace press {
struct Button{
 int x,y,w,h,r;
 bool contains(int px,int py)const{return px>=x&&px<x+w&&py>=y&&py<y+h;}
};
static Button selected{};
static int px=-1,py=-1;
inline void start(int x=-1,int y=-1){selected=Button{};px=x;py=y;}
inline void mark(int x,int y,int w,int h,int radius=11){
 if(px<0||x<0||y<0||w<16||h<18||x+w>W||y+h>H)return;
 Button b{x,y,w,h,bound(radius,0,(w<h?w:h)/2)};
 if(b.contains(px,py))selected=b;
}
inline int inset(int j,int h,int r){
 int d=j<r?r-1-j:j>=h-r?j-h+r:0;
 return d?r-int(sqrtf(float(r*r-d*d))+.5f):0;
}
inline void paint(){
 auto b=selected;
 start();
 if(!b.w)return;
 const int depth=b.h>=48?4:3;
 for(int j=b.h-1;j>=0;--j){
  int cut=inset(j,b.h,b.r);
  int gap=j<depth?b.w:inset(j-depth,b.h-depth,b.r-1)+1;
  auto*row=pixels+(b.y+j)*W+b.x;
  for(int i=cut;i<b.w-cut;++i){
   int side=i<b.w-1-i?i:b.w-1-i;
   Color c=rgb(0x020812);
   if(j>=depth&&side>=gap){
    if(side==gap||j==depth||j==b.h-1)c=cyan;
    else {
     Color source=row[i-depth*W];
     c=mix(source,rgb(0x007a87),49);
     if(j<depth+6)c=mix(c,rgb(0x010e1e),110-16*(j-depth));
    }
   }
   row[i]=c;
  }
 }
}
}
