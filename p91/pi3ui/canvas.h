#pragma once
#include <stdint.h>
#include <math.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include "assets/font.h"
using Color=uint16_t;
constexpr int W=480,H=320;
extern "C" const unsigned short images[];
extern "C" const unsigned char fontdata[];
static Color pixels[W*H], front[W*H], readyHome[W*H];
static int bound(int x,int lo,int hi){return x<lo?lo:x>hi?hi:x;}
constexpr Color rgb(unsigned c){return ((c>>8)&0xf800)|((c>>5)&0x7e0)|((c>>3)&31);}
static Color mix(Color a,Color b,int u){
 u=bound(u,0,256); int v=256-u;
 return ((((a&0xf800)*v+(b&0xf800)*u)>>8)&0xf800) | ((((a&0x07e0)*v+(b&0x07e0)*u)>>8)&0x07e0) | (((a&31)*v+(b&31)*u)>>8);
}
constexpr Color bg=rgb(0x061224), panel=rgb(0x0e223b), edge=rgb(0x223f59), white=rgb(0xeff8ff), muted=rgb(0xaac4dd),
 blue=rgb(0x45ceff), cyan=rgb(0x49efdf), gold=rgb(0xffca63), red=rgb(0xff846d), purple=rgb(0xc197ff);
static void box(int x,int y,int w,int h,Color c){
 int right=bound(x+w,0,W),bot=bound(y+h,0,H);
 x=bound(x,0,W);y=bound(y,0,H);
 for(int j=y;j<bot;++j)for(int i=x;i<right;++i)pixels[j*W+i]=c;
}
static void card(int x,int y,int w,int h,int r,Color c){
 if(w<1||h<1)return;
 r=bound(r,0,(w<h?w:h)/2);
 for(int j=0;j<h;++j){
  const int d=j<r?r-j-1:j>=h-r?j-h+r:0;
  const int pad=d?r-(int)(sqrtf(float(r*r-d*d))+0.5f):0;
  box(x+pad,y+j,w-pad*2,1,c);
 }
}
static void disc(int x,int y,int r,Color c){
 for(int j=-r;j<=r;++j){int k=int(sqrtf(float(r*r-j*j)));box(x-k,y+j,2*k+1,1,c);}
}
static void line(int x,int y,int x1,int y1,int r,Color c){
 int dx=x1-x,dy=y1-y,n=int(fmaxf(fabsf(float(dx)),fabsf(float(dy)))); if(!n)n=1;
 for(int i=0;i<=n;++i)disc(x+dx*i/n,y+dy*i/n,r,c);
}
static void tile(int x,int y,int w,int h,const Color *pic){
 if(x<0||y<0||w<0||h<0||x+w>W||y+h>H)return;
 for(int j=0;j<h;++j)memcpy(pixels+(y+j)*W+x,pic+j*w,w*2);
}
static unsigned rune(const char*& p){
 unsigned a=(uint8_t)*p++; if(a<128)return a;
 int n=a>=240?3:a>=224?2:a>=192?1:0;if(!n)return '?';a&=127u>>(n+1);
 while(n--){if((*p&192)!=128)return '?';a=a*64+((uint8_t)*p++&63);}
 return a;
}
static const Glyph& glyph(int f,unsigned c){
 int a=0,b=sizeof(codes)/sizeof(*codes);
 while(a<b){int m=(a+b)/2;if(codes[m]==c)return glyphs[f][m];if(codes[m]<c)a=m+1;else b=m;}
 return glyphs[f]['?'-32];
}
static int tw(int f,const char* p){
 int w=0;while(*p)w+=glyph(f,rune(p)).adv;
 return w;
}
// x is left/centre/right, y is visual centre. Size indices 0..10 map to 11..42px.
static void txt(int x,int y,int f,const char* s,Color c=white,int align=0,int space=480){
 static const int sizes[]={11,12,13,14,16,16,19,22,27,32,42};
 while(f>0&&tw(f,s)>space)--f;
 int len=tw(f,s);len=len>space?space:len;
 x-=align==0?len/2:align>0?len:0;
 int stop=x+space; y+=(sizes[f]*35+50)/100;
 while(*s){
  const auto& g=glyph(f,rune(s)); if(x+g.adv>stop)break;
  for(int j=0;j<g.h;++j)for(int i=0;i<g.w;++i){
   int px=x+g.left+i,py=y+g.top+j;
   unsigned a=fontdata[g.off+j*g.w+i];
   if(a&&(unsigned)px<W&&(unsigned)py<H){auto &d=pixels[py*W+px];d=mix(d,c,a+1);}
  }
  x+=g.adv;
 }
}
#include "press.h"
static void pill(int x,int y,int w,int h,const char* s,Color fg=white,Color fill=panel,int f=3){
 press::mark(x,y,w,h);card(x,y,w,h,11,fill);txt(x+w/2,y+h/2,f,s,fg,0,w-8);
}
static void chevron(int x,int y,Color c,bool right=true){
 int d=right?1:-1;
 line(x-3*d,y-6,x+3*d,y,1,c);line(x+3*d,y,x-3*d,y+6,1,c);
}
static void back(const char* title,bool homeButton=true){
 box(0,0,W,H,bg);press::mark(10,5,109,44,13);card(10,5,109,44,13,panel);
 chevron(26,27,blue,false);txt(72,27,3,"Quay lại");
 txt(240,27,6,title,white,0,229);
 if(homeButton){
  press::mark(414,5,56,44,13);card(414,5,56,44,13,panel);
  line(431,26,442,16,1,blue);line(442,16,453,26,1,blue);
  line(434,25,434,35,1,blue);line(450,25,450,35,1,blue);
  line(434,35,450,35,1,blue);box(440,29,5,7,blue);
 }
 box(12,54,456,1,edge);
}
