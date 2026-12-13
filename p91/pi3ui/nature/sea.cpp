/*
 * Chieu tren bien / Twilight on the sea
 * Original offline procedural scene for 480 x 320 TFT. No input artwork.
 * g++ -std=c++17 -O3 -ffast-math -fopenmp sea.cpp -o sea
 * OMP_NUM_THREADS=4 ./sea           # frame-00.ppm to frame-39.ppm, 8 s
 * ./sea 12 13                      # single sample, frame 12
 */
#include <cmath>
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
using namespace std;
using F=float;
constexpr F pi=3.14159265f, tau=2*pi, W=480,H=320, horizon=139.0f, sx=285, sy=106, lens=378;
constexpr int AA=2;
struct V{
 F x,y,z;
 V operator+(V o)const{return {x+o.x,y+o.y,z+o.z};}
 V operator-(V o)const{return {x-o.x,y-o.y,z-o.z};}
 V operator*(F s)const{return {x*s,y*s,z*s};}
 V operator*(V o)const{return {x*o.x,y*o.y,z*o.z};}
};
inline F sq(F x){return x*x;}
inline F sat(F x){return min(1.f,max(0.f,x));}
inline F sm(F x){x=sat(x);return x*x*(3-2*x);}
inline F ss(F a,F b,F x){return sm((x-a)/(b-a));}
inline F bell(F x){return expf(-x*x);}
inline F mix(F a,F b,F x){return a+(b-a)*x;}
inline V mix(V a,V b,F x){return a+(b-a)*x;}
inline V unit(V p){return p*(1/sqrtf(p.x*p.x+p.y*p.y+p.z*p.z));}
inline F dot(V a,V b){return a.x*b.x+a.y*b.y+a.z*b.z;}
inline F inv(F v){v*=.00392156863f;return v<.04045f?v/12.92f:powf((v+.055f)/1.055f,2.4f);}
inline F enc(F v){return v<.0031308f?12.92f*v:1.055f*powf(v,1/2.4f)-.055f;}
inline V col(int c){return {inv(c>>16),inv((c>>8)&255),inv(c&255)};}
inline F hash(int x,int y){
 uint32_t r=uint32_t(x)*0x369dea0fU+uint32_t(y)*0xd1b54a35U;
 r^=r>>16;r*=0x7feb352dU;r^=r>>15;r*=0x846ca68bU;r^=r>>16;
 return (r>>8)*(1.f/16777216);
}
inline F noise(F x,F y){
 int i=floorf(x),j=floorf(y); F a=sm(x-i),b=sm(y-j);
 return mix(mix(hash(i,j),hash(i+1,j),a),mix(hash(i,j+1),hash(i+1,j+1),a),b);
}
inline F fb(F x,F y){
 F a=0,amp=.51f;
 for(int i=0;i<6;i++){
  a+=amp*noise(x,y);
  F nx=1.8f*x-.96f*y+29.f; y=.96f*x+1.8f*y+17.f;x=nx;
  amp*=.5f;
 }
 return a;
}
F cloud(F x,F y,F t){
 F u=(x-240)*.011f, v=(y-68)*.047f;
 u+=.056f*cosf(t)+.04f*sinf(t)*cosf(v);
 v+=.037f*sinf(t);
 v+=.6f*fb(u*.71f,v*.4f)+.10f*u-.10f*u*u;
 F c=fb(u,v);
 F field=.27f*fb(.45f*u+3,.48f*v+3)+.73f*c;
 return ss(.485f,.675f,field)*ss(140,109,y);
}
V sky(F x,F y,F t){
 F dx=x-sx,dy=y-sy;
 F d=sqrtf(dx*dx+dy*dy);
 V v=mix(col(0x253c7b),col(0x8e7eb4),ss(-20,80,y));
 v=mix(v,col(0xf6979b),ss(49,112,y));
 v=mix(v,col(0xffb572),ss(106,142,y));
 v=mix(v,col(0xffbc78),.65f*bell(dx/153)*bell(dy/60));
 v=mix(v,col(0xffdc93),.77f*bell(dx/73)*bell(dy/43));
 F cl=cloud(x,y,t);
 if(cl>.001f){
   F lit=cl-cloud(x+(sx-x)*.012f,y+3.f,t);
   V edge=mix(col(0xff9b92),col(0xffd189),ss(104,45,d));
   V top=mix(col(0x575692),col(0xe67b84),ss(12,104,y));
   V cv=mix(top,edge,ss(-.08f,.55f,lit)+.17f*(1-cl));
   v=mix(v,cv,cl*.72f);
 }
 v=v+col(0xffab55)*(.46f*bell(d/51)+.90f*bell(d/24));
 v=mix(v,mix(col(0xffedac),col(0xffffec),ss(129,103,y)),ss(22.4f,21.6f,d));
 F haze=ss(.42f,.73f,fb(.012f*x+.1f*cosf(t),y*.34f+.01f*sinf(t)))*ss(105,138,y);
 v=mix(v,mix(col(0xff8461),col(0xffc463),bell(dx/98)),haze*.62f);
 return v;
}
// Layered receding volcanic headlands with irregular ridgelines and shorelines.
F coast(F x,F t,V &v,F y){
 F coastEdge=horizon;
 for(int layer=0;layer<5;layer++){
   F p=x/480.f, h,base;
   if(layer==0){h=6+18*bell((p-.26f)/.16f)+12*bell((p-.94f)/.18f)-13*bell((p-.605f)/.09f);base=139;}
   if(layer==1){h=48*bell((p-.106f)/.157f)+16*bell((p-.34f)/.104f)+21*bell((p-.94f)/.094f)-1.7f;base=141;}
   if(layer==2){h=41*bell((p+.03f)/.19f)+12*bell((p-.231f)/.09f)-4+39*bell((p-1.01f)/.173f);base=144;}
   if(layer==3){h=41*bell((p+.07f)/.21f)+20*bell((p-1.02f)/.126f)-4;base=149;}
   if(layer==4){h=26*bell((p+.06f)/.132f)+15*bell((p-1.03f)/.081f)-3;base=156;}
   if(h<=0)continue;
   F seed=31.8f+layer*29.2f;
   F f=fb(x*.042f,seed)-.45f;
   F height=h+f*min(40.f,6.f+h*.95f);
   height+=.8f*(noise(x*1.85f,seed*3)-.5f);
   if(height<=0)continue;
   F bottom=base+(noise(x*.06f+21.f,seed)-.51f)*layer*.6f;
   if(y>=bottom) continue;
   if(y<bottom-height)continue;
   F fade=ss(0,47,bottom-y);
   V colors[]={col(0xac7595),col(0x765984),col(0x4e4773),col(0x232f56),col(0x101d38)};
   V ridge=colors[layer];
   F glow=bell((x-sx)/137)*(.8f-.15f*layer);
   ridge=mix(ridge,col(0xff916f),glow);
   ridge=mix(ridge,col(0xf6b39e),(.18f-.044f*layer)*(1-fade));
   if(layer>=3) ridge=ridge*(.70f+.42f*fb(.12f*x,.075f*y));
   v=ridge;
   coastEdge=bottom;
 }
 return coastEdge;
}
constexpr int N=19;
struct Wave{F x,z,amp,offset,w;};
Wave waves[N];
void init(){
 // Deep-water wavelengths. Fine slope motion is retimed below Nyquist.
 for(int i=0;i<N;i++){
   F wave[]={1,2,2,3,3,4,5,6,6,7,8,9,11,12,14,16,18,22,26};
   F freq=wave[i], k=sq(freq*tau/8)/9.81f;
   F ang=(hash(i+13,31)-.5f)*1.75f;
   F slope[]={.014,.057,.035,.054,.046,.041,.041,.035,.028,.029,.026,.026,.023,.020,.019,.018,.017,.012,.012};
   waves[i]={k*sinf(ang),k*cosf(ang),slope[i]/k,tau*hash(i,411),freq>12.f?floorf(freq*.42f):freq};
 }
}
inline V wavefield(F x,F z,F t,int n,bool normal=false){
 F h=0,u=0,v=0;
 for(int i=0;i<n;i++){
   auto a=waves[i];F phase=a.x*x+a.z*z+a.offset+a.w*t;
   F s=sinf(phase);h+=a.amp*(s+.16f*s*s);
   if(normal){
     F q=a.amp*cosf(phase)*(1+.32f*s);
     u+=q*a.x;v+=q*a.z;
   }
 }
 return {u,h,v};
}
V water(F x,F y,F t){
 const F height=1.84f;
 F rx=(x-240)/lens, ry=(y-horizon)/lens;
 F z=height/ry;
 // Ray intersection with the heaving ocean. Fine ripples affect normals.
 if(ry>.042f){
    F near=(height-.69f)/ry,far=(height+.69f)/ry;
    for(int i=0;i<9;i++){
      F a=(near+far)*.5f;
      F surface=wavefield(rx*a,a,t,10).y;
      if(height-a*ry>surface) near=a; else far=a;
    }
    z=.5f*(near+far);
 }
 V w=wavefield(rx*z,z,t,N,true);
 // Capillary ripples on moving facets. The optical slope is filtered
 // at a distance to avoid aliasing on the far side of the bay.
 F k=ss(.053f,.26f,ry), px=rx*z;
 F a=fb(px*4.f+1.3f*sinf(t),z*13.f+.40f*cosf(2*t)+w.y*9.f);
 F b=noise(px*3.f-.2f*cosf(t),z*8.f+.91f*sinf(t)+w.y*2.f);
 w.z+=k*(a-.50f)*.19f;
 w.x+=k*(b-.50f)*.045f;
 V n=unit({-w.x,1.f,-w.z});
 V view=unit({-rx,ry,-1});
 V reflected=n*(2*dot(n,view))-view;
 F tilt=reflected.y;
 F d=y-horizon;
 F near=ss(4,180,d);
 F glow=bell((x-sx)/120);
 F shallow=ss(-.24f,.29f,w.y)*.4f+.6f*ss(-.13f,.19f,w.z);
 V deep=mix(col(0x192952),col(0x003765),near);
 V liquid=mix(deep,col(0x0cb4ba),shallow*near*.95f);
 V hazy=mix(col(0xc983a3),col(0xffae79),glow);
 V skyRef=mix(hazy,col(0x7869a1),ss(.015f,.18f,tilt));
 skyRef=mix(skyRef,col(0x31487f),ss(.17f,.40f,tilt));
 skyRef=mix(skyRef,col(0x3b8fb9),ss(.39f,.72f,tilt));
 V v=mix(liquid,skyRef, .33f+.43f*ss(.53f,.025f,tilt));
 v=mix(v,deep,ss(.018f,-.09f,tilt)*.87f);
 V sun=unit({(sx-240)/lens,(horizon-sy)/lens,1.f});
 F su=(reflected.x-sun.x),sv=(reflected.y-sun.y);
 F spec=sq(su/.076f)+sq(sv/.069f);
 F strength=expf(-spec*.15f);
 v=mix(v,col(0xff7639),strength*.74f);
 v=mix(v,col(0xffc357),expf(-spec*.64f));
 v=mix(v,col(0xfff4bf),ss(1.3f,.16f,spec));
 // Distant haze and a broken solar path.
 F shimmer=ss(.24f,.76f,noise(x*.29f+3*sinf(t),y*1.49f+.57f*cosf(t)));
 v=mix(v,mix(col(0x574477),col(0xf69784),glow),.74f*expf(-d*.064f));
 v=mix(v,col(0xffdf85),bell((x-sx)/30)*expf(-d*.018f)*(.55f+.45f*shimmer));
 F foil=ss(.52f,.86f,a)*ss(.48f,.88f,b)*ss(.10f,.41f,w.y)*k;
 v=mix(v,col(0x9ee9ec),.51f*foil);
 v=v*(1.f+(a-.50f)*.42f*k);
 return v;
}
V bird(F x,F y,F t,V bg){
 const float flock[][4]={{147,66,8,.1},{162,54,6,3.7},{125,55,5,1.8},{178,70,4,2.4},{137,78,3.9,3.1}};
 for(auto &b:flock){
  F cx=b[0]+8*cosf(t+.1f*b[3]),cy=b[1]+3*sinf(t+.15f*b[3]);
  F u=(x-cx)/b[2];
  if(fabsf(u)>1)continue;
  F k=fabsf(u);
  F wing=-.28f*b[2]*sinf(k*2.17f)+.19f*b[2]*k*k*sinf(t*3+b[3]);
  F line=y-cy-wing-u*b[3]*.18f;
  F thick=(.30f+b[2]*.072f)*(1-k*k);
  bg=mix(bg,col(0x261d43),ss(thick+.35f,thick-.3f,fabsf(line)));
 }
 return bg;
}
V render(F x,F y,F t){
 V v;
 if(y<=horizon)v=sky(x,y,t);
 else {
   F shift=tau*.23f/40.f;
   v=water(x,y,t)*.5f+(water(x,y,t+shift)+water(x,y,t-shift))*.25f;
 }
 if(y<160)coast(x,t,v,y);
 if(y<94)v=bird(x,y,t,v);
 F edge=sq((x-sx)/320)+sq((y-sy)/245);
 return v*(1-.16f*edge);
}
void frame(int num){
 unsigned char pix[320][480][3];
 F t=tau*((num+15)%40)/40.f;
 #pragma omp parallel for schedule(dynamic,4)
 for(int y=0;y<320;y++)for(int x=0;x<480;x++){
   V rgb={0,0,0};
   for(int a=0;a<AA;a++)for(int b=0;b<AA;b++)
     rgb=rgb+render(x+(a+.5f)/AA,y+(b+.5f)/AA,t);
   int k=0;
   for(auto ch:{rgb.x,rgb.y,rgb.z})
      pix[y][x][k++]=int(255*enc(sat(ch/(AA*AA)))+.5f);
 }
 char name[40];snprintf(name,sizeof(name),"frame-%02d.ppm",num);
 FILE *f=fopen(name,"wb");if(!f)exit(1);
 fprintf(f,"P6\n480 320\n255\n");
 if(fwrite(pix,sizeof pix,1,f)!=1)exit(2);
 if(fclose(f))exit(3);
}
int main(int argc,char**argv){
 init();
 int start=argc>1?atoi(argv[1]):0;
 int end=argc>2?atoi(argv[2]):40;
 for(int i=start;i<end;i++)frame(i);
}
