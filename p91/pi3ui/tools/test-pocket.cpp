#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST) || !defined(PI3_AI_TEST)
#error "Offline test only"
#endif
#ifdef NDEBUG
#undef NDEBUG
#endif
#define main pi_main
#include "../main.cpp"
#undef main
#include "../usb-keys.h"
#include <cassert>
bool catchField(bool,const char*){assert(false);return false;}
namespace {
using namespace pocket;
void expect(Date solar,Date lunar){
 Date d=seasons.convert(solar);
 if(d.day!=lunar.day||d.month!=lunar.month||d.year!=lunar.year||d.leap!=lunar.leap){
  fprintf(stderr,"Unexpected lunar %02d/%02d/%04d leap=%d on %02d/%02d/%04d\n",
    d.day,d.month,d.year,d.leap,solar.day,solar.month,solar.year);
  assert(false);
 }
}
void ruleChecks(){
 assert((Date{2000,1,1}.number()==2451545));
 assert(days(2000,2)==29&&days(2100,2)==28);
 auto early=localDate(16*3600+3599),late=localDate(17*3600);
 assert(early.year==1970&&early.day==1&&late.day==2);
 // Includes a Vietnamese New Year differing from UTC+8 and leap month 11.
 expect({1985,1,21},{1985,1,1});
 expect({2023,3,22},{2023,2,1,true});
 expect({2024,2,10},{2024,1,1});
 expect({2025,7,25},{2025,6,1,true});
 expect({2025,8,23},{2025,7,1});
 expect({2026,2,16},{2025,12,29});
 expect({2026,2,17},{2026,1,1});
 expect({2033,12,22},{2033,11,1,true});
 Date prev{};int samples=0;
 for(int y=First;y<=Last;y++)for(int mm=1;mm<=12;mm++)for(int d=1;d<=days(y,mm);d++){
  Date n=seasons.convert({y,mm,d});++samples;
  assert(n.month>=1&&n.month<=12&&n.day>=1&&n.day<=30);
  assert(n.year==y||n.year==y-1);
  if(prev.year){
   if(n.day==1){
    assert(prev.day==29||prev.day==30);
    assert((n.leap&&!prev.leap&&n.month==prev.month)||(!n.leap&&n.month==prev.month%12+1));
    assert(n.year==prev.year+(n.month==1&&!n.leap));
   }else assert(prev.month==n.month&&n.day==prev.day+1&&prev.year==n.year&&prev.leap==n.leap);
  }
  prev=n;
 }
 printf("PASS UTC+7 midnight, Tet, intercalary 2/6/11 and calendar continuity across %d dates\n",samples);
}
void tapRect(KeyRect r){pocket::tap(r.x+r.w/2,r.y+r.h/2);}
void calendarUI(){
 m.set(CALENDAR);selected={2024,1,31};tapRect(controls[1]);
 assert(selected.month==2&&selected.day==29);
 tapRect(controls[3]);assert(selected.year==2025&&selected.day==28);
 selected={2025,7,1};tapRect(cell(25));assert(selected.day==25);
 render();assist::draw();
 selected={2025,3,1};assert(firstDay()==5);tapRect(cell(31));assert(selected.day==31);
 selected={2025,12,31};assert(key(KEY_RIGHT,0,false));
 assert(selected.year==2026&&selected.month==1&&selected.day==1);
 assert(key(KEY_UP,0,false)&&selected.year==2025&&selected.day==25);
 assert(key(KEY_PAGEDOWN,0,false)&&selected.year==2026&&selected.month==1);
 selected={First,1,1};selected.move(-7);selected.months(-12);
 assert(selected.year==First&&selected.month==1&&selected.day==1);
 selected={Last,12,31};selected.move(1);selected.months(1);
 assert(selected.year==Last&&selected.month==12&&selected.day==31);
 tapRect(controls[4]);assert(selected.number()==localDate(time(nullptr)).number());
 assert(key(KEY_ESC,0,false)&&m.page==EXTRAS);
 puts("PASS six-row grid, month/year clamps, tap selection, Today, navigation and keyboard");
}
void input(const char*s){for(;*s;s++)assert(key(0,*s,false));}
void equation(const char*expr,double expected){
 input("C");input(expr);assert(!calc.error&&fabs(expected-calc.value())<1e-9);
}
void arithmetic(){
 m.set(CALC);render();assist::draw();
 equation("2+3*4=",20);equation("-3.25+-2.5=",-5.75);equation("0,45+0.55=",1);
 equation("7*-2=",-14);equation("8/4=",2);equation("200+10%=",220);equation("200-10%=",180);
 equation("12.5%=",0.125);equation("60x5%=",3);equation("5n+2=",-3);
 equation("2..5+1=",3.5);equation("8+*3=",24);equation("1/3*3=",1);
 input("C12");assert(key(KEY_BACKSPACE,0,false));input("+2");assert(key(KEY_KPENTER,0,false));
 assert(calc.value()==3);assert(key(KEY_DELETE,0,false)&&calc.value()==0);
 input("4/0=");assert(calc.error);render();input("2+3=");assert(!calc.error&&calc.value()==5);
 input("C99999999999999");for(int i=0;i<10&&!calc.error;i++)input("*99999999999999=");
 assert(calc.error);input("C");assert(!calc.error&&!calc.op);
 for(auto*p="7+8=";*p;p++)tapRect(pad(int(strchr(keys,*p)-keys)));
 assert(calc.value()==15);assert(!key(KEY_C,'c',true)&&calc.value()==15);
 pocket::tap(440,27);assert(m.page==HOME);
 puts("PASS numeric pad, decimal, backspace, sign, %, immediate operations, zero division, overflow, recovery");
}
}
int main(){ruleChecks();calendarUI();arithmetic();}
