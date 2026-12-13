#ifndef PI3UI_FAKE_SPI
#error "Only use the mock LCD"
#endif
#define main ui_main
#include "../main.cpp"
#undef main
#include <assert.h>
#include <initializer_list>
int sampleRaw(int,int,int,int*,int*);
static void check(int rx,int ry,int x,int y){
 int px=-1,py=-1;
 int s=sampleRaw(rx,ry,1,&px,&py);
 if(s!=1||px!=x||py!=y){
  fprintf(stderr,"Simulated landscape sample expected (%d,%d), got (%d,%d), state %d\n",x,y,px,py,s);
  exit(1);
 }
}
// Independent inverse of the calibrated landscape mapping, sensor order.
// Screen left/right = Y 3955/156. Top/bottom = X 3770/13.
static int sx(int y){return 3770-(3757*y+318)/319;}
static int sy(int x){return 3955-(3799*x+478)/479;}
static void tap(Touch&t,int x,int y){
 int px=0,py=0;
 for(int k=0;k<3;k++){
  int s=sampleRaw(sx(y),sy(x),1,&px,&py);
  assert(s==1&&px==x&&py==y);t.sample(s,px,py);
 }
 for(int k=0;k<4;k++)t.sample(sampleRaw(0,0,0,&px,&py));
}
int main(){
 static_assert(W==480&&H==320,"landscape only");
 char app[]="sim",dev[]="--spi-ili9488",hz[]="--spi-hz",base[]="4000000";
 char swap[]="--swap",calibration[]="--cal",limits[]="3955,156,3770,13";
 char *args[]={app,dev,hz,base,swap,calibration,limits};
 assert(hw_open(7,args)==0);
 check(3770,3955,0,0);check(3770,156,479,0);
 check(13,3955,0,319);check(13,156,479,319);
 int px,py;
 assert(sampleRaw(0,1200,1,&px,&py)<0&&sampleRaw(9,1200,1,&px,&py)<0);
 assert(sampleRaw(2048,4095,1,&px,&py)<0&&sampleRaw(2048,1,1,&px,&py)<0);
 assert(sampleRaw(2000,2000,2,&px,&py)<0&&sampleRaw(2000,2000,0,&px,&py)==0);
 for(int y=0;y<320;y++)for(int x=0;x<480;x++)check(sx(y),sy(x),x,y);
 m.set(KEYPAD);entry.choose("Demo");
 for(int rate:rates){
  assert(hw_set_hz(rate*1000000u));
  for(int i=0;i<33;i++){
   auto k=keyBox(i);
   for(int x:{k.x+2,k.x+k.w/2,k.x+k.w-3})for(int y:{k.y+2,k.y+k.h/2,k.y+k.h-3}){
    assert(sampleRaw(sx(y),sy(x),1,&px,&py)==1);
    assert(hit(px,py)==Hit(KEY_FIRST+i));
   }
  }
 }
 Touch t;for(int j=0;j<4;j++)t.sample(0);
 tap(t,28,123);tap(t,451,123);tap(t,43,229);tap(t,94,230);tap(t,449,230);
 assert(!strcmp(entry.field,"qp"));
 tap(t,437,26);assert(entry.revealUntil==4000);
 tap(t,40,26);assert(m.page==NETLIST&&!entry.length);
 m.set(HOME);tap(t,238,285);assert(m.page==MENU);
 tap(t,65,110);assert(m.page==LAN);tap(t,36,26);assert(m.page==MENU);
 tap(t,417,292);assert(m.page==UTILITIES);tap(t,398,96);assert(m.page==SETTINGS);
 tap(t,155,89);assert(m.page==WIFI);
 strcpy(wifiState.state,"online");tap(t,115,270);assert(m.page==NETLIST);
 tap(t,65,280);assert(m.page==KEYPAD&&entry.naming);
 hw_close();
 puts("PASS simulated 480x320 landscape, 153600 pixel targets, 4 corners, noise rejection, 33 key zones x 9 positions x 6 LCD rates, 1 MHz XPT2046 and navigation");
}
