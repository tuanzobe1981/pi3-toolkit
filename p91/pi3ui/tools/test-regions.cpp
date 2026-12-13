// Host-only transfer verifier. No device APIs; no real network or precision timing.
#ifndef PI3UI_FAKE_SPI
#error "Compile this test only with -DPI3UI_FAKE_SPI"
#endif
#include "hw.h"
#include "screens.h"
#include <stdlib.h>

#define TEST(expr) do{if(!(expr)){fprintf(stderr,"regions: line %d: %s\n",__LINE__,#expr);exit(1);}}while(0)
static Color old[W*H];
static unsigned baseline(){
    // Bản 01 transfer sizes: one merged window per group of <=32 adjacent dirty rows.
    int x0=W,x1=-1,y0=0;
    unsigned total=0;
    for(int y=0;y<=H;++y){
        const Color* a=pixels+y*W,*b=old+y*W;
        int l=0,r=W-1;
        if(y==H)l=W;
        else{
            while(l<W&&a[l]==b[l])++l;
            while(r>=l&&a[r]==b[r])--r;
        }
        if(x0<=x1&&(l>r||y-y0==32)){
            total+=11+3*(x1-x0+1)*(y-y0);x0=W;x1=-1;
        }
        if(l<=r){
            if(x0>x1)y0=y;
            if(l<x0)x0=l;
            if(r>x1)x1=r;
        }
    }
    return total;
}
static HwStats transmit(){
    hw_show(pixels);
    TEST(!hw_fault()); // The simulator decodes all bytes and compares the whole RAM.
    auto s=hw_last_stats();
    TEST(s.windows<=56 && s.bytes<=460812);
    if(!s.windows)TEST(!s.writes&&!s.bytes);
    else TEST(s.writes>=s.windows*6);
    memcpy(old,pixels,sizeof old);
    return s;
}
static void animate(View page,int step,int count){
    m=Model{};m.set(page);
    if(page==BOOT)startArt();
    if(page==SYSINFO){illustrationOnly=true;sysInfo.update(0,false);}

    updateClock(1797038802);
    render();transmit(); // exclude page change
    unsigned long long nowBytes=0,oldBytes=0,windows=0,writes=0;
    int changes=0;
    for(int i=1;i<=count;i++){
        m.tick(i*step);updateClock(1797038802+i*step/1000);
        if(page==SYSINFO)sysInfo.update(m.now,false);
        render();unsigned base=baseline();
        auto s=transmit();
        TEST((base>0)==(s.windows>0));changes+=s.windows>0;
        oldBytes+=base;nowBytes+=s.bytes;windows+=s.windows;writes+=s.writes;
    }
    TEST(changes>0);
    printf("%s, %d ms x %d, %d changes, old %llu B, new %llu B, %.1f%% less, %.1f windows/change, %.1f writes/change\n",
        ids[page],step,count,changes,oldBytes,nowBytes,100.0*(1.-double(nowBytes)/oldBytes),
        double(windows)/changes,double(writes)/changes);

    if(page==SYSINFO)TEST(changes==count);
}
static void settingsFrames(){
    m=Model{};speed=Mode{};
    const View route[]={HOME,MENU,SETTINGS,DISPLAY,SPEED,TRIAL,SPEED,DISPLAY,SETTINGS,AUDIO,SETTINGS,WIFI,SETTINGS,MENU,HOME,UTILITIES,HOME};
    for(View page:route){
        m.set(page);
        if(page==TRIAL){
            speed.choose(10);TEST(speed.begin(m.now));
            TEST(hw_set_hz(10000000));speed.current=10;
        }
        render();transmit();
        if(page==TRIAL){
            for(int j=1;j<=34;++j){m.tick(m.now+80);render();transmit();}
            speed.cancel();TEST(hw_set_hz(4000000));speed.current=4;
        }
        if(page==DISPLAY||page==AUDIO){
            for(int j=10;j<=100;j+=5){
                if(page==DISPLAY){m.bright=j;m.sleepChoice=(j/5)%5;}
                else {m.volume=j;m.speaker=(j/10)%2;}
                render();transmit();
            }
        }
    }
    puts("PASS all settings pages, recovery -> 10 MHz -> recovery simulated trial, sliders and navigation");
}
static unsigned seed=0x874f1u;
static unsigned random32(){seed=1664525*seed+1013904223;return seed;}
static void exercise(bool turn){
    char name[]="test",spi[]="--spi-ili9488",hz[]="--spi-hz",rate[]="4000000",rot[]="--rotate",deg[]="180";
    char* argv[]={name,spi,hz,rate,rot,deg};
    TEST(!hw_set_hz(4000000));
    TEST(hw_open(turn?6:4,argv)==0);
    int x=0,y=0;TEST(hw_poll(&x,&y)==0);
    memset(pixels,0,sizeof pixels);
    TEST(transmit().bytes==460812); // 11 setup bytes, 460800 payload and DISPON
    TEST(!transmit().bytes);
    pixels[0]=1;TEST(transmit().bytes==14);
    pixels[W*H-1]=0xffff;pixels[0]=0x211f;TEST(transmit().bytes==28);
    const unsigned speeds[]={6000000,8000000,10000000,12000000,14000000,16000000,18000000,20000000,4000000};
    for(unsigned speed : speeds){
        TEST(hw_set_hz(speed));TEST(transmit().bytes==460811);
        TEST(!transmit().bytes);
    }
    constexpr unsigned rejected[]={3000000u,11000000u,19000000u,20000001u,22000000u,28000000u};
    for(unsigned bad : rejected){
        TEST(!hw_set_hz(bad));TEST(!hw_fault());TEST(!transmit().bytes);
    }
    hw_force_full();TEST(transmit().bytes==460811);
    for(int n=0;n<110;n++){
        int k=n%7==0?20000:n%3==0?1+n:n+3;
        for(int j=0;j<k;j++)pixels[random32()%(W*H)]=Color(random32()>>10);
        transmit();
    }
    for(int j=0;j<H;++j)for(int i=0;i<W;++i)
        pixels[j*W+i]=Color((j*W+i)%65536);
    TEST(transmit().windows==1);
    if(!turn){
        animate(BOOT,25,200);
        animate(HOME,1000,45);
        animate(SYSINFO,1000,30);illustrationOnly=false;

        settingsFrames();
    }
    hw_close();
}
int main(){
    exercise(false);exercise(true);
    puts("PASS LCD payload, RGB666 decoding, 180 deg, bounded dirty windows, sparse/dense random frames, clock trials, full repaint");
}
