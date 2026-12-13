#ifndef PI3UI_FAKE_SPI
#error "Host test requires fake SPI"
#endif
#define main pi_entry
#include "../main.cpp"
#undef main
#include <assert.h>
int main(int argc,char**argv){
 assert(argc==2);
 char name[]="ui",spi[]="--spi-ili9488",arg[]="--spi-hz",hz[]="4000000";
 char *args[]={name,spi,arg,hz};
 assert(hw_open(4,args)==0);
 auto path=argv[1];FILE*f=fopen(path,"w");assert(f);
 fprintf(f,"PI31 72 43 0 1\n");fclose(f);
 restore(path);assert(m.bright==72&&m.volume==43&&m.compat==0&&m.speaker&&m.sleepChoice==1&&speed.saved==4);
 m.sleepChoice=2;m.set(SPEED);
 constexpr int trialRates[]={10,12,14,16,18,20};
 static_assert(sizeof trialRates==sizeof rates,"visible speed count");
 for(int i=0;i<6;++i)assert(rates[i]==trialRates[i]);
 for(int low=4;low<=8;low+=2){
   assert(indexHz(low)==-1);
   f=fopen(path,"w");assert(f);fprintf(f,"PI31 72 43 0 1 2 %d\n",low);fclose(f);
   speed=Mode{};restore(path);assert(speed.saved==4);
 }
 speed.choose(12);assert(!speed.begin(m.now));
 act(RATE_BASE,0);assert(m.page==TRIAL&&speed.saved==4&&changeSpeed()&&speed.current==10);
 m.tick(m.now+15000);assert(m.page==SPEED&&speed.apply&&changeSpeed()&&speed.current==4);
 for(int trialRate:trialRates){
   const int old=speed.saved;
   speed.choose(trialRate);act(START_TRIAL,0);assert(speed.apply&&changeSpeed());
   assert(m.page==TRIAL&&speed.testing&&speed.current==trialRate);
   render();show();assert(!hw_fault()&&hw_last_stats().bytes>=460811);
   save(path);assert(!saveIssue);
   f=fopen(path,"r");assert(f);int rate=0;
   assert(fscanf(f,"PI31 %*d %*d %*d %*d %*d %d",&rate)==1&&rate==old);fclose(f);
   m.tick(m.now+15001);assert(speed.apply&&changeSpeed()&&speed.current==old);
   render();show();assert(!hw_fault()&&hw_last_stats().bytes==460811);
   speed.choose(trialRate);act(START_TRIAL,0);assert(changeSpeed());
   act(CANCEL_TRIAL,0);assert(changeSpeed()&&speed.current==old&&speed.saved==old);
   speed.choose(trialRate);act(START_TRIAL,0);assert(changeSpeed());m.tick(m.now+2200);act(KEEP_TRIAL,0);
   assert(speed.saved==trialRate&&!speed.testing&&m.page==SPEED);
   save(path);speed=Mode{};m.sleepChoice=0;restore(path);
   assert(speed.saved==trialRate&&m.sleepChoice==2);
   speed.apply=true;assert(changeSpeed());
 }
 act(RATE_BASE,0);assert(changeSpeed()&&speed.current==10&&speed.saved==10);
 assert(m.page==SPEED&&!speed.testing);
 speed.choose(14);assert(!speed.begin(m.now));
 speed.choose(12);assert(speed.begin(m.now));speed.cancel();assert(changeSpeed());
 m.set(DISPLAY);render();show();m.bright=55;render();show(true);assert(hw_last_stats().bytes<40000);
 show();assert(hw_last_stats().bytes>40000);show();assert(hw_last_stats().bytes==0);
 m.set(WIFI);strcpy(wifiState.state,"ap");m.tick(m.now+400000);assert(m.page==WIFI&&!m.asleep);
 strcpy(wifiState.state,"online");m.tick(m.now+400000);assert(m.page==WIFI&&!m.asleep);
 m.set(HOME);m.tick(m.now+119999);assert(!m.asleep);m.tick(m.now+1);assert(m.asleep);
 f=fopen(path,"w");assert(f);fprintf(f,"PI31 0 999 0 1 12 88\n");fclose(f);speed=Mode{};m=Model{};restore(path);
 assert(m.bright==10&&m.volume==100&&speed.saved==4&&m.sleepChoice==1);
 hw_close();puts("PASS Pi31 compatibility, unchanged preferences during trial, all clocks, rollback/cancel/save/restart, sliders, idle and AP.");
}
