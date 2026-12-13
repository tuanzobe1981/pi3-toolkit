#pragma once
#include <stdint.h>
#include <stddef.h>
#include "BootXpArt.h"

namespace xp_boot {
using Painter=void (*)(int,int,int,int,const uint16_t*);
static constexpr uint32_t kPassMs=1250, kFrameMs=25;
static constexpr int kX=168, kY=228, kWidthPx=144, kHeightPx=10;
static constexpr int kBlock=9, kStep=11, kSpan=2*kStep+kBlock;
static constexpr int kWork=480;
static_assert(kPassMs%kFrameMs==0,"timing");
static_assert(kSpan*kHeightPx<=kWork,"sprite bounds");

// All sends are synchronous. The small work area is reused for the artwork
// and the moving strip. There is no full-screen buffer or allocation.
class Screen {
  Painter put_;
  uint16_t work_[kWork];
  int prevX_=0,prevW_=0;

  template<int W,int H,size_t N>
  bool draw(int x,int y,const uint16_t (&src)[N]) {
    static_assert(W>0 && H>0 && W<=kWork,"invalid image");
    const int group=kWork/W;
    int filled=0;
    size_t idx=0, remaining=0;
    bool run=false;
    uint16_t value=0;
    while(filled<H) {
      const int n=(H-filled<group)?H-filled:group;
      for(int j=0;j<W*n;j++){
        if(!remaining) {
          if(idx>=N) return false;
          const uint16_t code=src[idx++];
          run=(code&0x8000u)!=0;
          remaining=code&0x7fffu;
          if(!remaining || (run?1u:remaining) > N-idx) return false;
          if(run) value=src[idx++];
        }
        work_[j]=run?value:src[idx++];
        --remaining;
      }
      put_(x,y+filled,W,n,work_);
      filled+=n;
    }
    return idx==N && remaining==0;
  }
  static uint16_t tile(int x,int y){
    if(x<0 || x>=kSpan || x%kStep>=kBlock) return 0;
    const int local=x%kStep;
    // Saturated blue glass, with a pale horizontal highlight.
    static constexpr uint16_t mid[]={0x10b3,0x227e,0x557f,0x9eff,0x7e5f,0x3c9f,0x1b3f,0x123d,0x095a,0x0871};
    static constexpr uint16_t side[]={0x084a,0x08f4,0x11bc,0x333d,0x229d,0x197b,0x0918,0x08f5,0x0872,0x0029};
    return (local==0 || local==kBlock-1)?side[y]:mid[y];
  }
  void region(int left,int width,int start){
    if(width<=0) return;
    for(int y=0;y<kHeightPx;y++)
      for(int x=0;x<width;x++)
        work_[y*width+x]=tile(left+x-start,y);
    put_(kX+left,kY,width,kHeightPx,work_);
  }
public:
  explicit Screen(Painter out):put_(out) {}
  bool begin(){
    prevW_=prevX_=0;
    return draw<240,168>(120,28,kMark) && draw<160,22>(160,222,kRail)
        && draw<120,22>(16,284,kStatus) && draw<88,22>(376,284,kBoard);
  }
  void frame(uint32_t elapsed){
    const int start=int(((elapsed%kPassMs)*(kWidthPx+kSpan))/kPassMs)-kSpan;
    const int left=start<0?0:start;
    const int right=start+kSpan>kWidthPx?kWidthPx:start+kSpan;
    const int width=right-left;
    // Normal frames merge the dirty rectangles into one SPI window. If the
    // ticker wraps or stalls, clear just the old strip and paint the new one.
    const int a=(prevW_ && prevX_<left)?prevX_:left;
    const int b=(prevW_ && prevX_+prevW_>right)?prevX_+prevW_:right;
    if((b-a)*kHeightPx<=kWork){
      region(a,b-a,start);
    }else{
      region(prevX_,prevW_,kWidthPx);
      region(left,width,start);
    }
    prevX_=left;prevW_=width;
  }
};

// main.cpp owns the loop. No fixed-duration cutoff in production.
} // namespace xp_boot
