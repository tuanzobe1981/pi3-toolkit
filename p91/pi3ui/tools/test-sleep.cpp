// Run the actual event loop with mocked light, LCD, touch, clock and delays.
#if !defined(PI3UI_FAKE_SPI)
#error "For isolation, use the test-sleep wrapper."
#endif
#define main startUi
#include "../main.cpp"
#undef main
#include <cassert>
static unsigned long long tickUs=0;
static int dark=0,homeFrames=0,asleepPolls=0;
static bool force=false;
extern "C" int __wrap_clock_gettime(clockid_t,struct timespec*ts){
 ts->tv_sec=tickUs/1000000;ts->tv_nsec=tickUs%1000000*1000;return 0;
}
extern "C" int __wrap___clock_gettime64(clockid_t id,struct timespec*ts){
 return __wrap_clock_gettime(id,ts);
}
extern "C" int __wrap_usleep(useconds_t delay){
 assert(tickUs<70000000);tickUs+=delay;return 0;
}
int hw_open(int,char**){return 0;}
bool hw_fault(){return false;}
void hw_force_full(){assert(dark==2);force=true;}
void hw_close(){}
HwStats hw_last_stats(){return {};}
bool hw_set_hz(unsigned){return true;}
int light_open(int,char**){return 0;}
int light_set(int){assert(false);return -1;}
void light_close(){}
void light_power(bool on){
 if(!on){assert(!dark&&m.asleep);dark=1;}
 else {assert(dark==3&&!m.asleep&&force);dark=4;}
}
void hw_show(const unsigned short*frame){
 if(m.page==BOOT){assert(!dark);return;}
 assert(m.page==HOME||m.page==MENU);
 if(dark==1){
  for(int i=0;i<W*H;i++)assert(!frame[i]);
  dark=2;
 }else if(dark==2){
  assert(force&&frame[116*W+260]&&m.page==HOME);dark=3;
 }else if(!dark)homeFrames++;
 else if(m.page==MENU){assert(dark==4);raise(SIGTERM);}
}
int hw_poll(int*x,int*y){
 if(!dark)return 0;
 *x=222;*y=290;asleepPolls++;
 if(asleepPolls<100)return 0;
 if(asleepPolls<135)return 1;
 if(asleepPolls<170)return 0;
 if(asleepPolls>=170&&m.page!=MENU)assert(m.page==HOME);
 return asleepPolls<180;
}
int main(){
 char app[]="test",lcd[]="--spi-ili9488",legacy[]="--weather",unused[]="unused",raw[]="--raw";
 char*args[]={app,lcd,legacy,unused,raw};
 assert(!startUi(5,args));assert(homeFrames&&force&&dark==4&&m.page==MENU&&asleepPolls>=180);
 puts("PASS full event loop, 60 s virtual timeout, one blackout, no dark LCD updates, wake redraw before backlight, consumed first press, second press opens launcher.");
}
