// Aurore boréale. Standalone procedural landscape, no imported imagery.
// c++ -O3 -std=c++17 -fopenmp aurora.cpp -o aurora && ./aurora
#include <cmath>
#include <algorithm>
#include <random>
#include <vector>
#include <cstdio>
#include <cstdlib>
using namespace std;
constexpr float tau=6.28318530718f;
constexpr int S=2,W=480*S,H=320*S,Y=206*S;
struct C{
 float r=0,g=0,b=0;
 C operator+(C v)const{return {r+v.r,g+v.g,b+v.b};}
 C operator-(C v)const{return {r-v.r,g-v.g,b-v.b};}
 C operator*(float a)const{return {r*a,g*a,b*a};}
};
using Image=vector<C>;
float sat(float x){return clamp(x,0.f,1.f);}
float s(float a,float b,float t){t=sat((t-a)/(b-a));return t*t*(3-2*t);}
C mix(C a,C b,float k){return a+(b-a)*sat(k);}
float sq(float x){return x*x;}
float gauss(float x){return expf(-x*x);}
float hash2(int x,int y){
 unsigned h=unsigned(x)*0x83fb4527u+unsigned(y)*0x29db8349u;
 h=(h^(h>>16))*0x7feb352du;h=(h^(h>>15))*0x846ca68bu;
 return float(h^(h>>16))/4294967296.f;
}
float noise(float x,float y){
 int i=floorf(x),j=floorf(y);float a=s(0,1,x-i),b=s(0,1,y-j);
 return ((1-a)*hash2(i,j)+a*hash2(i+1,j))*(1-b)+((1-a)*hash2(i,j+1)+a*hash2(i+1,j+1))*b;
}
float f(float x,float y){
 float a=.56,v=0;
 for(int j=0;j<6;++j){v+=a*(noise(x,y)-.5f);float u=x*1.93f-y*.72f;y=y*1.93f+x*.72f;x=u;a*=.54f;}
 return v;
}
mt19937 gen(482914);
float randf(){return gen()*(1.f/4294967296.f);}
Image land(W*H,{-1,-1,-1}),base(W*Y),fore(W*H,{-1,-1,-1});
void dot(Image&im,int i,int j,C c){if(unsigned(i)<W&&unsigned(j)<H)im[j*W+i]=c;}
void line(Image &im,float x,float y,float u,float v,C c,float r=.27){
 int n=ceilf(hypotf(u-x,v-y)*S)+1;int d=int(r*S);
 for(int i=0;i<=n;++i){
  int a=roundf((x+(u-x)*i/n)*S),b=roundf((y+(v-y)*i/n)*S);
  for(int j=-d;j<=d;++j)for(int k=-d;k<=d;++k)if(j*j+k*k<=d*d)dot(im,a+k,b+j,c);
 }
}
void tree(Image&im,float x,float y,float h,C c,float shade){
 float w=h*(.108f+randf()*.068f),lean=(randf()-.5f)*.05f*h;
 line(im,x,y,x+lean,y-h,c,h*.011f);
 for(int k=0;k<9+h*.62f;++k){
  float t=(k+.35f)/(9+h*.62f),cx=x+lean*(1-t),cy=y-h*(1-t*.94f);
  for(int side:{-1,1}){
   float width=side*w*powf(t,.75f)*(.38f+.63f*randf());
   float end=cy+fabsf(width)*(.17f+.55f*randf());
   C b=c+C{4,8,11}*(shade*randf());
   line(im,cx,cy,cx+width,end,b,h*.004f);
   for(int l=0;l<fabsf(width)*1.8f;l++){
    float u=randf(),xx=cx+width*u,yy=cy+(end-cy)*u;
    float dy=fabsf(width)*(.18f+.3f*randf())*(.35f+1-u);
    line(im,xx,yy-dy*.13f,xx+side*dy*.39f,yy+dy,b);
    if(randf()>.60f)line(im,xx,yy,xx+side*dy*.25f,yy-dy*.52f,b+C{7,14,20}*(shade*randf()));
   }
  }
 }
}
using P=pair<float,float>;
float ridge(vector<P>const&p,float x){
 int i=1;while(i+1<int(p.size())&&p[i].first<x)i++;
 auto [a,b]=p[i-1];auto [c,d]=p[i];return b+(d-b)*sat((x-a)/(c-a));
}
void mountain(vector<P>p,float seed,C c,C hi,C snow){
 for(int j=0;j<Y;++j){
  float y=float(j)/S;
  for(int i=0;i<W;++i){
   float x=float(i)/S;
   float top=ridge(p,x)+f(x*.067f,seed)*13+3.6f*f(x*.27f,seed);
   if(y<top) continue;
   float dy=y-top;
   float nx=x+.35f*dy+8*f(x*.048f,y*.055f)+2*f(x*.13f,y*.17f+seed);
   float u=f(nx*.085f,y*.018f+seed)+.62f*f(nx*.32f,y*.12f+seed);
   float slope=(ridge(p,x+3)-ridge(p,x-3))*.16f;
   float light=s(-.25f,.4f,u*2.45f-slope*.50f+.15f*sin(nx*.25f));
   float cap=s(0.f,.16f,1-(dy+8.f*u)/30.f+2.9f*u+1.35f*f(nx*.43f,y*.30f)+light*.30f-(y-125.f)/39.f);
   C stone=mix(c,hi,light*.84f);
   C white=mix(mix(c,snow,.4f),snow,light);
   C col=mix(stone,white,cap*.90f);
   col=mix(col,{90,130,168},s(152,210,y)*.50f);
   land[j*W+i]=col;
  }
 }
}
void wood(vector<P>p,float seed,float size,C c){
 for(int i=0;i<W;i++){
  float x=float(i)/S,y=ridge(p,x)+f(seed,x*.04f)*7;
  for(int j=y*S;j<Y;j++){
   float t=(float(j)/S-y)/45;
   dot(land,i,j,c+C{9,12,17}*(sat(t)*.7f+f(x*.10f,j*.04f)));
  }
  if(randf()<1.f/(.70f*size))tree(land,x,y+1,size*(.25f+randf()),c,.46f);
 }
}
struct Star{float x,y,a,b,c;};
vector<Star>stars;
void build(){
 for(int j=0;j<Y;++j)for(int i=0;i<W;i++){
  float x=(i+.5f)/S,y=(j+.5f)/S;
  C a=mix({5,12,38},{22,57,101},s(-23,152,y));
  a=mix(a,{121,111,166},s(95,190,y));
  a=mix(a,{240,157,151},s(146,188,y)*gauss((x-232)/139));
  float dx=x-371,dy=y-55,r=hypotf(dx,dy);
  a=a+C{27,57,83}*(expf(-r*.023f)+expf(-r*.068f)*2);
  float u=f(x*.021f,y*.024f)+.6f*f(x*.06f,y*.09f);
  a=a+C{21,21,54}*((.35f+u)*gauss((x+1.8f*y-364.f)/86))+C{6,8,17}*u;
  if(r<12.5f){
   float q=(noise(x*.25f,y*.3f)-.5f)*.42f+f(x*.22f,y*.18f);
   a=mix({166,206,223},{250,255,255},.77f+q);
  }
  base[j*W+i]=a;
 }
 for(int i=0;i<1430;++i){
  float x=randf()*480,y=randf()*173;if(hypotf(x-371,y-55)<14)continue;
  stars.push_back({x,y,randf(),randf()*tau,randf()});
 }
 mountain({{0,137},{62,120},{154,155},{176,145},{203,160},{227,142},{243,151},{267,130},{281,143},{296,126},{306,132},{327,116},{362,146},{480,117}},7,{47,71,120},{76,108,163},{217,212,255});
 mountain({{0,140},{32,111},{51,128},{83,99},{91,108},{104,92},{128,121},{142,111},{163,138},{178,132},{223,173},{251,180},{286,163},{310,145},{335,149},{368,120},{378,129},{402,102},{416,110},{430,98},{477,146},{480,141}},69,{19,36,75},{45,78,121},{172,221,253});
 wood({{0,120},{80,154},{162,177},{215,186},{270,181},{353,170},{411,153},{480,128}},11,4,{22,53,88});
 wood({{0,153},{91,171},{178,196},{260,196},{303,189},{402,175},{480,151}},12,7,{13,39,64});
 wood({{0,164},{61,182},{115,194},{181,209},{253,208},{337,201},{418,185},{480,167}},9,11,{6,25,47});
 for(int i=0;i<W;++i){
  float x=i/float(S);
  for(int j=0;j<Y;++j){
   C&c=land[j*W+i];if(c.r<0)continue;
   float y=j/float(S);
   if(y>195)c=mix(c,{53,94,125},s(195,208,y)*.43f);
   if(y>202.5f+noise(x*.078f,1)*2.3f)c=mix({6,18,34},{72,114,146},noise(x*.063f,j*.8f)*.62f);
  }
 }
 for(int k=0;k<20;k++)tree(land,34+randf()*89,202,8+randf()*19,{4,20,34},.8);
 // Timber cottage, carved roof, amber panes
 for(int i=0;i<W;i++)for(int j=180*S;j<Y;j++){
  float x=i/float(S),y=j/float(S);
  float g=abs(x-105);
  if(x>97&&x<124&&y>192&&y<202)dot(land,i,j,{44,33,44});
  if(g<8&&y>=184+g&&y<202)dot(land,i,j,{63,42,44});
  if(x>105&&x<126&&y>184&&y<193&&x-y<-65&&x-y>-80)dot(land,i,j,{20,36,56});
  if(x>105&&x<126&&y>184&&y<185.5&&x<118)dot(land,i,j,{113,159,179});
  if(y>=195&&y<199.5f&&((g>1&&g<5.3f)||(x>114&&x<117.5)||(x>119&&x<122.5)))dot(land,i,j,{255,167,56});
  if(y>=189&&y<=192&&g<1.6)dot(land,i,j,{255,196,96});
  if(y>185&&y<188.5&&x>114&&x<116)dot(land,i,j,{29,29,38});
 }
 line(land,95,194,105,184,{178,218,231},.75);line(land,105,184,114,194,{110,143,189},.7);
 for(int i=0;i<W;i++)for(int j=180*S;j<Y;j++){
  float dx=i/float(S)-109,dy=j/float(S)-197;
  land[j*W+i]=land[j*W+i]+C{87,43,7}*expf(-.008f*dx*dx-.025f*dy*dy);
 }
 for(int i=0;i<W;i++){
  float x=float(i)/S;
  float a=min(257+.50f*x,239+.49f*(480-x))+8*f(x*.06f,6);
  for(int j=int(a*S);j<H;++j)dot(fore,i,j,{2,10,22});
 }
 for(int n=0;n<90;++n){
  bool right=n%2;float x=randf()*100;
  tree(fore,right?480-x:x,(right?240:257)+.52*x,5+randf()*23,{2,11,23},.25);
 }
 for(auto [x,h]:vector<P>{{1,110},{11,98},{21,126},{39,84},{45,72},{56,69},{70,45},{81,28},{402,44},{416,78},{435,105},{449,91},{459,145},{477,117}})
  tree(fore,x,(x>240?248:267)+.5f*min(x,480-x),h,{2,10,22},.38f);
}
void render(int k){
 float t=tau*k/40.f,st=sinf(t),ct=cosf(t);
 Image a=base;
 for(auto star:stars){
  float amp=powf(star.a,4)*(.73f+.27f*cosf(star.b+t*(star.c>.5?1:2)))+.08f;
  int ix=star.x*S,iy=star.y*S;
  for(int x=ix-4;x<=ix+4;x++)for(int y=iy-4;y<=iy+4;y++){
   if(unsigned(x)>=W||unsigned(y)>=Y)continue;
   float dx=(x+.5f)/S-star.x,dy=(y+.5f)/S-star.y;
   float r=sq(dx)+sq(dy);
   float alpha=expf(-r/(.035f+amp*.134f))*amp;
   if(amp>.68f)alpha+=.38f*amp*(expf(-sq(dx)*18-sq(dy)*1.35f)+expf(-sq(dy)*18-sq(dx)*1.35f));
   a[y*W+x]=a[y*W+x]+C{197,208,238}*alpha;
  }
 }
 for(int l=0;l<3;l++){
  constexpr int off=S*160;
  float ys[W+2*off],br[W+2*off],ht[W+2*off];
  for(int i=-off;i<W+off;i++){
   float x=i/float(S);
   float w=x+13*sinf(.022f*x+t+l)+6*ct;
   float y0=l==0?53+24*sinf(.017f*w+1.4f)+8*sinf(.041f*w+3)+6*ct:
            l==1?97+22*sinf(.018f*w+2.2f)+8*cosf(.055f*w)+8*st:
                 134+17*cosf(.021f*w+.9f)+4*sinf(.069f*w)+6*ct;
   float bright=l==0?.83f*gauss((x-138)/172):l==1?.96f*gauss((x-207)/159):.67f*gauss((x-413)/114);
   float wave=.75f+.24f*cosf(w*.07f+st*2+l)+.53f*f(x*.38f+3*ct,st+9*l);
   ys[i+off]=y0+5*noise(x*.064f+ct,st);br[i+off]=bright*wave;
   ht[i+off]=32+16*noise(x*.036f+ct,st+l)+9*sinf(.067f*w);
  }
  for(int j=0;j<179*S;j++){
    float y=j/float(S);
    float stretch=1+(96-y)*.0018f,lean=1.7f*sinf((96-y)*.048f+t);
    for(int i=0;i<W;i++){
     float z=(i-S*231)*stretch+S*(231+lean)+off;int ii=int(z);
     float u=ys[ii]+(ys[ii+1]-ys[ii])*(z-ii)-y;
     if(u< -25)continue;
     float d=u/(ht[ii]+(ht[ii+1]-ht[ii])*(z-ii));
     float f1=s(-7.f,4.f,u)*expf(-max(0.f,d)*1.93f);
     float f2=gauss((d-.7f)*1.9f);
     float f3=gauss((u-3)/14);
     C hue=l==0?C{57,119,218}:l==1?C{13,234,175}:C{31,188,214};
     C c=hue*(f1+.27f*f3)+C{111,38,150}*(f2*.63f);
     a[j*W+i]=a[j*W+i]+c*(br[ii]+(br[ii+1]-br[ii])*(z-ii));
    }
  }
 }

 for(int j=0;j<Y;++j)for(int i=0;i<W;++i){
  int p=j*W+i;
  if(land[p].r>=0)a[p]=land[p];
 }
 a.resize(W*H);
 for(int j=Y;j<H;j++)for(int i=0;i<W;i++){
  float z=(j-Y)/float(S),x=i/float(S),q=z/114;
  float v=noise(x*.061f+ct*.52f,j*.77f+st*.51f)-.5f;
  float u=noise(x*.017f+st*.92f,j*.39f+ct*.91f)-.5f;
  float dy=(u*.8f+v)*(.9f+q*17)+sinf(j*.77f+2*t+x*.012f)*(.42f+q*1.76f);
  int sy=clamp(int(Y-(z*1.36f+dy)*S)-1,0,Y-1);
  int sx=clamp(i+int(v*(3+q*17)),0,W-1);
  C c=a[sy*W+sx]*(.67f-.21f*q+u*.14f)+C{1,6,13};
  c=c+C{25,48,70}*(max(0.f,u+v)*.58f+.21f*gauss((z-7)/11));
  c=c+C{143,187,247}*(gauss((x-370)/(6+22*q))*sat((u+.68f*v-.19f)*3)*(.20f+.85f*q));
  c=c+C{216,98,14}*(gauss((x-109)/(10+26*q))*sat((u-v+.18f)*1.36f)*expf(-z*.086f));
  a[j*W+i]=c;
 }
 char name[50];sprintf(name,"frame-%02d.ppm",k);
 FILE*out=fopen(name,"wb");fprintf(out,"P6\n480 320\n255\n");
 for(int j=0;j<H;j+=S)for(int i=0;i<W;i+=S){
  C col{};
  for(int u=0;u<S;u++)for(int v=0;v<S;v++){
   int p=(j+u)*W+i+v;col=col+(fore[p].r<0?a[p]:fore[p]);
  }
  col=col*(1.f/(S*S));
  for(float c:{col.r,col.g,col.b})fputc(clamp(int(c+.5f),0,255),out);
 }
 fclose(out);
}
int main(int argc,char**argv){
 build(); int n=argc>1?atoi(argv[1]):40;
 #pragma omp parallel for schedule(dynamic)
 for(int k=0;k<n;k++)render(k);
}
