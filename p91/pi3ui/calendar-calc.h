#pragma once
#include <linux/input.h>
#undef KEY_FIRST
#undef KEY_LAST

// Entirely offline. Integer civil days, with Vietnam's fixed UTC+7 convention.
// The supported interval is 1970–2099. No dependence on TZ, mktime or DST.
namespace pocket {
constexpr int First=1970,Last=2099;
inline int days(int y,int mth){
 constexpr int length[]={31,28,31,30,31,30,31,31,30,31,30,31};
 return length[mth-1]+(mth==2&&y%4==0&&(y%100||y%400==0));
}
inline int dayNumber(int y,int mth,int day){
 int a=y-1,n=1721425+day+365*a+a/4-a/100+a/400;
 for(int i=1;i<mth;i++)n+=days(y,i);
 return n;
}
struct Date{
 int year=0,month=0,day=0;
 bool leap=false;
 int number()const{return dayNumber(year,month,day);}
 void months(int delta){
  int n=bound(year*12+month-1+delta,First*12,Last*12+11);
  year=n/12;month=n%12+1;day=bound(day,1,days(year,month));
 }
 void move(int delta){
  while(delta>0){
   if(day<days(year,month))++day;
   else if(year==Last&&month==12)break;
   else {months(1);day=1;}
   --delta;
  }
  while(delta<0){
   if(day>1)--day;
   else if(year==First&&month==1)break;
   else {months(-1);day=days(year,month);}
   ++delta;
  }
 }
};
inline Date localDate(time_t utc){
 struct tm t{};
 if(!gmtime_r(&utc,&t)||t.tm_year+1900<First||t.tm_year+1900>Last)return {};
 Date d{t.tm_year+1900,t.tm_mon+1,t.tm_mday};
 if(t.tm_hour>=17){
  if(d.year==Last&&d.month==12&&d.day==31)return {};
  d.move(1);
 }
 return d;
}

// Approximate astronomical events, not a perpetual almanac. Equations from
// Meeus, Astronomical Algorithms (2nd ed., ch. 25 and 49). Delta T uses the
// NASA polynomial estimates. Near midnight, a prediction can differ by a day.
constexpr double epoch=2451550.09765,cycle=29.530588853,localMidnight=.5+7./24.;
inline double sine(double deg){return sin(deg*0.017453292519943295);}
inline double deltaDays(double year){
 double t=year-2000,sec;
 if(year<1986){
  double a=year-1975;
  sec=45.45+a*(1.067+a*(-1./260-a/718));
 }else if(year<2005){
  sec=63.86+t*(.3345+t*(-.060374+t*(.0017275+t*(.000651814+t*.00002373599))));
 }else if(year<2050)sec=62.92+.32217*t+.005589*t*t;
 else {
  double u=(year-1820)/100;
  sec=-20+32*u*u-.5628*(2150-year);
 }
 return sec/86400.;
}
inline int moon(int k){
 double t=k/1236.85,t2=t*t,t3=t*t2,t4=t*t3;
 double e=1-.002516*t-.0000074*t2;
 double sun=2.5534+29.10535670*k-.0000014*t2-.00000011*t3;
 double a=201.5643+385.81693528*k+.0107582*t2+.00001238*t3-.000000058*t4;
 double f=160.7108+390.67050284*k-.0016118*t2-.00000227*t3+.000000011*t4;
 double node=124.7746-1.56375580*k+.0020672*t2+.00000215*t3;
 double jde=epoch+cycle*k+.0001337*t2-.000000150*t3+.00000000073*t4;
 double correction=-.40720*sine(a)+.17241*e*sine(sun)+.01608*sine(2*a)+.01039*sine(2*f)
  +.00739*e*sine(a-sun)-.00514*e*sine(a+sun)+.00208*e*e*sine(2*sun)
  -.00111*sine(a-2*f)-.00057*sine(a+2*f)+.00056*e*sine(2*a+sun)
  -.00042*sine(3*a)+.00042*e*sine(sun+2*f)+.00038*e*sine(sun-2*f)
  -.00024*e*sine(2*a-sun)-.00017*sine(node)-.00007*sine(a+2*sun)
  +.00004*(sine(2*a-2*f)+sine(3*sun))+.00003*sine(a+sun-2*f)
  +.00003*sine(2*a+2*f)-.00003*sine(a+sun+2*f)+.00003*sine(a-sun+2*f)
  -.00002*(sine(a-sun-2*f)+sine(3*a+sun))+.00002*sine(4*a);
 constexpr double planet[][3]={
  {325,299.77,.107408},{165,251.88,.016321},{164,251.83,26.651886},
  {126,349.42,36.412478},{110,84.66,18.206239},{62,141.74,53.303771},
  {60,207.14,2.453732},{56,154.84,7.306860},{47,34.52,27.261239},
  {42,207.19,.121824},{40,291.34,1.844379},{37,161.72,24.198154},
  {35,239.56,25.513099},{23,331.55,3.592518}
 };
 for(auto&p:planet)correction+=p[0]*.000001*sine(p[1]+p[2]*k-(p[0]==325?.009173*t2:0));
 return int(floor(jde+correction-deltaDays(2000+t*100)+localMidnight));
}
inline int sector(int day){
 // Solar longitude at local midnight. A change of sector means that
 // the intervening lunar month contains a major solar term (trung khí).
 double d=day-localMidnight-2451545.;
 double t=(d+deltaDays(2000+d/365.2425))/36525.;
 double mean=280.46646+t*(36000.76983+.0003032*t);
 double a=357.52911+t*(35999.05029-.0001537*t);
 double center=(1.914602-t*(.004817+.000014*t))*sine(a)
              +(.019993-.000101*t)*sine(2*a)+.000289*sine(3*a);
 double lng=mean+center-.00569-.00478*sine(125.04-1934.136*t);
 return int(floor(lng/30)+12000)%12;
}
inline int winter(int year){
 // Find the lunation containing the December solstice (longitude 270°).
 int k=int(floor((dayNumber(year,12,21)-epoch)/cycle));
 for(int i=k-1;i<=k+1;i++)if(sector(moon(i))<9&&sector(moon(i+1))>=9)return i;
 return k;
}
struct Seasons {
 int year=0,count=0,start[14]{},extra=-1;
 void build(int y){
  year=y;int k=winter(y);count=winter(y+1)-k;extra=-1;
  if(count<12||count>13){count=0;return;}
  for(int i=0;i<=count;i++)start[i]=moon(k+i);
  if(count==13)for(int i=1;i<count;i++)if(sector(start[i])==sector(start[i+1])){extra=i;break;}
 }
 Date convert(Date date){
  int n=date.number();
  if(!count||n<start[0]||n>=start[count])build(date.year-1);
  if(count&&n>=start[count])build(date.year);
  if(!count||n<start[0]||n>=start[count])return {};
  int i=0;while(i+1<count&&n>=start[i+1])++i;
  int serial=10+i-(extra>=0&&i>=extra);
  return {year+serial/12,serial%12+1,n-start[i]+1,i==extra};
 }
};
static Seasons seasons;
static Date selected{First,1,1};
inline bool today(){
 Date now=localDate(time(nullptr));
 if(!now.year)return false;
 selected=now;return true;
}
inline int firstDay(){return dayNumber(selected.year,selected.month,1)%7;}
inline KeyRect cell(int day){
 int i=firstDay()+day-1;
 return {9+i%7*66,122+i/7*26,64,24};
}
constexpr KeyRect controls[]={{9,60,46,39},{124,60,46,39},{182,60,46,39},{310,60,46,39},{368,60,103,39}};
constexpr int shifts[]={-1,1,-12,12};
inline void calendar(){
 back("Lịch Việt · UTC+7");
 char text[96];
 for(int i=0;i<5;i++){
  auto r=controls[i];bool ok=i==4||!((selected.year==First&&(i==2||(i==0&&selected.month==1)))||
                                   (selected.year==Last&&(i==3||(i==1&&selected.month==12))));
  pill(r.x,r.y,r.w,r.h,i==4?"Hôm nay":"",cyan,i==4?rgb(0x103746):panel,5);
  if(i<4)chevron(r.x+r.w/2,79,ok?blue:edge,i%2);
 }
 snprintf(text,sizeof text,"T%02d",selected.month);txt(89,79,6,text,white);
 snprintf(text,sizeof text,"%d",selected.year);txt(269,79,6,text,white);
 const char*weekday[]={"T2","T3","T4","T5","T6","T7","CN"};
 for(int j=0;j<7;j++)txt(41+66*j,111,2,weekday[j],j==6?gold:muted);
 Date now=localDate(time(nullptr)),lunar{};
 for(int d=1;d<=days(selected.year,selected.month);d++){
  auto r=cell(d);Date solar{selected.year,selected.month,d},am=seasons.convert(solar);
  bool active=d==selected.day,isToday=now.year&&now.number()==solar.number();
  if(active)lunar=am;
  press::mark(r.x,r.y,r.w,r.h,6);
  card(r.x,r.y,r.w,r.h,6,active?cyan:isToday?rgb(0x165165):panel);
  snprintf(text,sizeof text,"%d",d);
  txt(r.x+17,r.y+12,5,text,active?bg:r.x>400?gold:white);
  if(am.year){
   if(am.day==1)snprintf(text,sizeof text,"1/%d",am.month);
   else snprintf(text,sizeof text,"%d",am.day);
   txt(r.x+59,r.y+14,1,text,active?bg:am.day==1||am.day==15?cyan:muted,1,28);
  }
  if(isToday)disc(r.x+5,r.y+5,2,active?bg:cyan);
 }
 box(10,281,460,1,edge);
 snprintf(text,sizeof text,"%02d/%02d/%d",selected.day,selected.month,selected.year);
 txt(13,300,5,text,white,-1,150);
 if(lunar.year){
  const char*stem[]={"Giáp","Ất","Bính","Đinh","Mậu","Kỷ","Canh","Tân","Nhâm","Quý"};
  const char*branch[]={"Tý","Sửu","Dần","Mão","Thìn","Tỵ","Ngọ","Mùi","Thân","Dậu","Tuất","Hợi"};
  snprintf(text,sizeof text,"Âm %02d/%02d%s · %s %s %d",lunar.day,lunar.month,lunar.leap?" nhuận":"",
           stem[(lunar.year+6)%10],branch[(lunar.year+8)%12],lunar.year);
  txt(467,300,5,text,cyan,1,311);
 }
}

// Pocket calculator with immediate execution. Keep the full double between
// operations and round only for the LCD. No expression parser or shell.
struct Calculator{
 char input[18]="0",op=0;
 double left=0,result=0;
 bool typing=true,waiting=false;
 const char*error=nullptr;
 double value()const{return typing?strtod(input,nullptr):result;}
 void store(double n){
  if(!isfinite(n)||fabs(n)>=1e100){error="Kết quả quá lớn";return;}
  if(n!=0&&fabs(n)<1e-99){error="Kết quả quá nhỏ";return;}
  result=n==0?0:n;typing=waiting=false;
 }
 void digit(char c){
  if(!typing){strcpy(input,"0");typing=true;waiting=false;}
  char*p=input+(input[0]=='-');
  if(c=='.'&&strchr(p,'.'))return;
  if(c!='.'&&!strcmp(p,"0")){p[0]=c;return;}
  size_t n=strlen(input);
  if(n<sizeof input-1&&strlen(p)<15){input[n]=c;input[n+1]=0;}
 }
 void sign(){
  if(waiting){strcpy(input,"-0");typing=true;waiting=false;return;}
  if(!typing){store(-result);return;}
  size_t n=strlen(input);
  if(input[0]=='-')memmove(input,input+1,n);
  else if(n+1<sizeof input){memmove(input+1,input,n+1);input[0]='-';}
 }
 void erase(){
  if(!typing)return;
  size_t n=strlen(input);
  if(n>1)input[n-1]=0;
  else strcpy(input,"0");
  if(!strcmp(input,"-"))strcpy(input,"0");
 }
 void apply(char next){
  if(waiting){
   if(next=='-'){sign();return;}
   if(next!='=')op=next;
   return;
  }
  double b=value();
  switch(op){
   case '+':store(left+b);break;
   case '-':store(left-b);break;
   case '*':store(left*b);break;
   case '/':if(b==0)error="Không thể chia cho 0";else store(left/b);break;
   default:store(b);break;
  }
  if(error)return;
  left=result;op=next=='='?0:next;waiting=op!=0;
 }
 void press(char c){
  if(c=='C'||(error&&c=='b')){*this=Calculator{};return;}
  bool number=(c>='0'&&c<='9')||c=='.';
  if(error){if(!number)return;*this=Calculator{};}
  if(number)digit(c);
  else if(c=='n')sign();
  else if(c=='b')erase();
  else if(c=='%'){
   if(!waiting)store((op=='+'||op=='-'?left:1.)*(value()/100.));
  }else if(c=='-'&&!op&&typing&&!strcmp(input,"0"))sign();
  else if(c&&strchr("+-*/=",c))apply(c);
 }
};
static Calculator calc;
constexpr char keys[]="789/b456*C123-%0.n+=";
inline KeyRect pad(int i){return {9+93*(i%5),119+50*(i/5),90,46};}
inline void calculator(){
 back("Máy tính");
 card(9,60,462,54,10,rgb(0x0b2035));
 char line[56];
 if(calc.op&&!calc.error){
  snprintf(line,sizeof line,"%.12g %c",calc.left,calc.op=='*'?'x':calc.op);
  txt(19,86,3,line,muted,-1,155);
 }
 if(calc.error)txt(456,86,7,calc.error,red,1,424);
 else {
  if(!calc.typing)snprintf(line,sizeof line,"%.12g",calc.result);
  txt(458,86,9,calc.typing?calc.input:line,white,1,calc.op?268:430);
 }
 for(int i=0;i<20;i++){
  auto r=pad(i);char k=keys[i],str[2]={k,0};
  auto title=k=='b'?"Xóa":k=='n'?"+/-":k=='*'?"x":str;
  bool num=(k>='0'&&k<='9')||k=='.';
  Color ink=k=='='?bg:k=='C'?red:k=='b'?gold:num?white:cyan;
  Color fill=k=='='?cyan:num?panel:k=='C'?rgb(0x422738):rgb(0x103746);
  pill(r.x,r.y,r.w,r.h,title,ink,fill,k=='b'?5:7);
 }
}
inline void open(View page){
 if(page==CALENDAR){if(!today())selected={First,1,1};}
 if(page==CALC)calc=Calculator{};
}
inline void tap(int x,int y){
 if(x<0||y<0||x>=W||y>=H||(m.page!=CALENDAR&&m.page!=CALC))return;
 if(y<54){
  if(x<123)m.set(EXTRAS);else if(x>=405)m.set(HOME);
  return;
 }
 if(m.page==CALENDAR){
  for(int i=0;i<5;i++)if(controls[i].contains(x,y)){
   if(i==4)today();else selected.months(shifts[i]);
   return;
  }
  for(int d=1;d<=days(selected.year,selected.month);d++)if(cell(d).contains(x,y)){
   selected.day=d;return;
  }
 }else for(int i=0;i<20;i++)if(pad(i).contains(x,y)){calc.press(keys[i]);return;}
}
inline void draw(){
 if(m.page==CALENDAR)calendar();
 if(m.page==CALC)calculator();
}
inline bool key(unsigned code,char c,bool ctrl){
 if(ctrl||(m.page!=CALENDAR&&m.page!=CALC))return false;
 if(code==KEY_ESC){m.set(EXTRAS);return true;}
 if(m.page==CALENDAR){
  switch(code){
   case KEY_HOME:return today();
   case KEY_LEFT:selected.move(-1);break;
   case KEY_RIGHT:selected.move(1);break;
   case KEY_UP:selected.move(-7);break;
   case KEY_DOWN:selected.move(7);break;
   case KEY_PAGEUP:selected.months(-1);break;
   case KEY_PAGEDOWN:selected.months(1);break;
   default:return false;
  }
 }else{
  if(code==KEY_ENTER||code==KEY_KPENTER)c='=';
  else if(code==KEY_BACKSPACE)c='b';
  else if(code==KEY_DELETE||c=='c'||c=='C')c='C';
  else if(c==',')c='.';
  else if(c=='x'||c=='X')c='*';
  else if(c=='n'||c=='N')c='n';
  else if(!c||!strchr("0123456789.+-*/=%",c))return false;
  calc.press(c);
 }
 return true;
}
}
