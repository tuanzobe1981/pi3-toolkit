// Offline texture compiler for the QT home shader. Source UVs refer to the
// unmodified 1536-square logo, including the original Vietnamese lettering.
// Input on stdin is packed RGB24. Nothing here runs on the LCD thread.
#include "../qt-layout.h"
#include <cstdio>
#include <cmath>
#include <algorithm>
#include <vector>
#include <cstdlib>
#include <cstdint>
using namespace qt_layout;
using namespace std;
namespace {
constexpr int W=480,H=320,N=W*H,Side=1536;
struct RGB{
 double r=0,g=0,b=0;
 RGB operator+(RGB o)const{return {r+o.r,g+o.g,b+o.b};}
 RGB operator*(double a)const{return {r*a,g*a,b*a};}
};
struct Layer {RGB col; double mask;};
unsigned char src[Side*Side][3];
RGB base[N];
double alpha[N],edge[N],halo[N];
inline double sq(double a){return a*a;}
inline double sat(double a){return clamp(a,0.,1.);}
inline double g(double d,double radius){return exp(-.5*sq(d/radius));}
inline RGB blend(RGB a,RGB b,double t){return a*(1-t)+b*t;}
double rand01(int i){
 uint32_t a=uint32_t(i)+1u;
 a=(a^(a>>16))*0x45d9f3bu;a=(a^(a>>16))*0x45d9f3bu;
 return double(a^(a>>16))/4294967296.;
}
void trace(int x0,int y0,int x1,int y1,double power,bool via=false){
 for(int y=max(31,min(y0,y1)-12);y<=min(H-1,max(y0,y1)+12);y++)
 for(int x=max(0,min(x0,x1)-12);x<=min(W-1,max(x0,x1)+12);x++){
  double l=sq(x0-x1)+sq(y0-y1);
  double t=l==0?0:sat(((x-x0)*(x1-x0)+(y-y0)*(y1-y0))/l);
  double d=hypot(x-x0-(x1-x0)*t,y-y0-(y1-y0)*t);
  double f=sat((122.-x)/65.)*.60+.40;
  double a=(g(d,.52)*.63+g(d,1.8)*.09)*power*f;
  if(via){double u=hypot(x-x1,y-y1);
   a=(u<2.3?0:a)+power*(g(u-2.5,.58)*.95+g(u,1)*.53+g(u,4.0)*.15);
  }
  for(int k:{y*W+x,y*W+W-1-x})base[k]=base[k]+RGB{15,183,240}*a;
 }
}
void background(){
 for(int i=0;i<N;i++){
  int x=i%W,y=i/W;
  double d=hypot((x-239.5)/170.,(y-122)/130.);
  double side=g(min(x,W-1-x),65)*g(y-117,67);
  base[i]=RGB{2,8,20}+RGB{2,21,43}*g(d,.90)+RGB{0,8,18}*side;
  if(y>30 && (x%16==7||x%16==8) && y%16==7)
   base[i]=base[i]+RGB{7,49,64}*(.15+.41*side);
  if(y==30)base[i]=RGB{10,35,56}+RGB{4,32,42}*g(x-239.5,86);
 }
 // Traces and plated contacts echo the board detail on the monogram.
 auto route=[](int y,int elbow,int endY,int terminal,double p){
  trace(-2,y,elbow,y,p);int joint=elbow+abs(y-endY);
  if(y!=endY)trace(elbow,y,joint,endY,p);
  trace(joint,endY,terminal,endY,p,true);
 };
 route(45,24,76,82,.30);
 route(62,24,93,111,.48);
 route(81,28,104,124,.79);
 route(115,16,115,92,.31);
 route(156,31,126,117,.62);
 route(172,30,137,91,.39);
 route(202,12,160,70,.27);
 route(245,31,216,74,.24);
}
void logo(int sx,int sy,int sw,int sh,int tx,int ty,int w,int h,int part){
 const int AA=12;
 for(int y=0;y<h;y++)for(int x=0;x<w;x++){
  int i=(y+ty)*W+x+tx;
  RGB acc{};double a=0;
  for(int m=0;m<AA;m++)for(int n=0;n<AA;n++){
   int u=sx+int((x+(n+.5)/AA)*sw/w),v=sy+int((y+(m+.5)/AA)*sh/h);
   const auto&s=src[v*Side+u];
   double cov=sat((246.-s[0])/165.);
   if(!cov)continue;
   double shade=sat((s[1]-32.)/204.);
   double gradient=double(y)/h;
   RGB c{};
   if(part==0){
    c=RGB{double(s[0]),double(s[1]),double(s[2])}+RGB{0,31,48};
    c=c+RGB{15,28,22}*g(gradient-.30,.15);
    if(s[0]>78)c=RGB{176,241,255};
   }else if(part==1){
    double surface=.28+.5*(1-gradient)+.18*shade+.12*g(gradient-.33,.18);
    c=blend({17,116,234},{230,255,255},sat(surface));
    c=blend(c,{56,233,255},shade*.5);
   }else c=(u<290||u>1250)?RGB{5,211,242}:RGB{175,224,248};
   acc=acc+c*cov;a+=cov;
  }
  if(a>0){
   alpha[i]=a/(AA*AA);
   base[i]=blend(base[i],acc*(1/a),alpha[i]);
  }
 }
}
void glow(const double* src,double* dest,double r){
 int radius=int(ceil(r*3));
 vector<double> work(N),kernel(2*radius+1);
 double sum=0;for(int k=-radius;k<=radius;k++)sum+=(kernel[k+radius]=g(k,r));
 for(auto&v:kernel)v/=sum;
 for(int y=0;y<H;y++)for(int x=radius;x<W-radius;x++){
  double t=0;
  for(int j=-radius;j<=radius;j++)t+=kernel[j+radius]*src[y*W+x+j];
  work[y*W+x]=t;
 }
 for(int y=0;y<H;y++)for(int x=0;x<W;x++){
  double t=0;for(int j=-radius;j<=radius;j++)if(y+j>=0&&y+j<H)t+=kernel[j+radius]*work[(y+j)*W+x];
  dest[y*W+x]=t;
 }
}
double mid[N],farther[N],nearby[N];
void material(){
 for(int y=1;y<H-1;y++)for(int x=1;x<W-1;x++){
  int i=y*W+x;
  if(y>=228)continue;
  double lo=1,hi=0;
  for(int k:{i-W,i+W,i-1,i+1}){lo=min(lo,alpha[k]);hi=max(hi,alpha[k]);}
  double a=alpha[i];
  edge[i]=sat((hi-lo)*(.34+.65*a)+1.35*a*(1-a));
 }
 glow(edge,nearby,1.15);glow(edge,mid,3.0);glow(edge,farther,8);
 for(int i=0;i<N;i++){
  int y=i/W;
  double inner=alpha[i],a=1-inner;
  auto tint=y<172?RGB{9,158,255}:RGB{0,147,255};
  double glow=(nearby[i]*.56+mid[i]*.70+farther[i]*.56)*(.10+.9*a);
  base[i]=base[i]+tint*glow;
  double rim=(y<172?.48:.25)*edge[i];
  base[i]=blend(base[i],{126,249,255},rim);
  halo[i]=sat(edge[i]*.83+nearby[i]*.43+mid[i]*.45+farther[i]*.35+alpha[i]*.05);
 }
}
int quant(double c,int q,double noise){
 return clamp((int)floor(c*q/255+.5+noise),0,q);
}
void encode(){
 FILE *wall=fopen("assets/default-wall.raw","wb"),*mask=fopen("assets/qt-glow.raw","wb");
 if(!wall||!mask)exit(2);
 for(int i=0;i<N;i++){
  RGB c=base[i];double noise=.51*(rand01(i)-.5);
  int value=(quant(c.r,31,noise)<<11)|(quant(c.g,63,noise)<<5)|quant(c.b,31,noise);
  fputc(value&255,wall);fputc(value>>8,wall);
 }
 for(auto z:{symbol,name})for(int y=0;y<z.h;y++)for(int x=0;x<z.w;x++){
  int i=(y+z.y)*W+z.x+x;
  double fade=min({1.,x/5.,(z.w-1-x)/5.,y/4.,(z.h-1-y)/4.});
  fputc(int(round(halo[i]*fade*255)),mask);
 }
 if(ferror(wall)||ferror(mask)||fclose(wall)||fclose(mask))exit(3);
}
}
int main(){
 if(fread(src,1,sizeof src,stdin)!=sizeof src||getchar()!=EOF)return 1;
 background();
 logo(226,224,1084,736,145,37,190,129,0);
 logo(122,988,1292,218,98,173,284,48,1);
 logo(128,1213,1280,79,107,226,266,16,2);
 material();encode();
}
