// Emerald Ravine, a looping miniature landscape.
// Build with g++ -std=c++17 -O3 stream.cpp -o stream && ./stream
#include <cstdio>
#include <cstdlib>
#include <cmath>
#include <algorithm>
#include <cstdint>
#include <vector>
using namespace std;
using F=float;
constexpr F tau=6.28318530718f;
constexpr int SS=3,W=480*SS,H=320*SS;
struct C {
 F r,g,b;
 C():r(0),g(0),b(0){}
 C(int n):r(n>>16),g((n>>8)&255),b(n&255){}
 C(F R,F G,F B):r(R),g(G),b(B){}
 C operator*(F k)const{return {r*k,g*k,b*k};}
 C operator+(C c)const{return {r+c.r,g+c.g,b+c.b};}
};
C pixels[H][W],background[H][W],front[H][W];
F cover[H][W];
bool fg=false;
F timep=0;
uint32_t seed=1897;
F u(){seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;return (seed>>8)*(1/16777216.f);}
F randf(F a,F b){return a+(b-a)*u();}
F unit(F x){return clamp(x,0.f,1.f);}
F fract(F x){return x-floorf(x);}
C mix(C a,C b,F f){f=unit(f);return a*(1-f)+b*f;}
void ink(int i,int j,C c,F a){
 if(fg){front[j][i]=front[j][i]*(1-a)+c*a;cover[j][i]+=a*(1-cover[j][i]);}
 else pixels[j][i]=pixels[j][i]*(1-a)+c*a;
}
void oval(F x,F y,F w,F h,C c,F a=1,F tilt=0){
 w*=SS;h*=SS;x=x*SS-.5;y=y*SS-.5;
 if(w<.01||h<.01)return;
 for(int j=max(0,int(y-h+1));j<=min(H-1,int(y+h));j++){
  F f=(j-y)/h,k=w*sqrtf(max(0.f,1-f*f)),m=x+tilt*w*f;
  int l=max(0,int(ceilf(m-k))),r=min(W-1,int(m+k));
  for(int i=l;i<=r;i++)ink(i,j,c,a);
 }
}
void rod(F x,F y,F X,F Y,F r,F R,C c,F a=1){
 F l=hypotf(X-x,Y-y);
 int n=1+int(l*1.9f/(.3f+min(r,R)));
 for(int k=0;k<=n;k++){F t=F(k)/n,rad=r+(R-r)*t;oval(x+(X-x)*t,y+(Y-y)*t,rad,rad,c,a);}
}
void poly(vector<pair<F,F>> p,C c,F a=1){
 F y0=1e4,y1=-1;
 for(auto&t:p){t.first*=SS;t.second*=SS;y0=min(y0,t.second);y1=max(y1,t.second);}
 for(int j=max(0,(int)y0);j<=min(H-1,(int)y1);j++){
  F y=j+.5f;F xx[96];int n=0;
  auto prev=p.back();
  for(auto t:p){
   if((t.second>y)!=(prev.second>y))xx[n++]=prev.first+(t.first-prev.first)*(y-prev.second)/(t.second-prev.second);
   prev=t;
  }
  sort(xx,xx+n);for(int k=0;k+1<n;k+=2)
  for(int i=max(0,int(xx[k]+.5f));i<min(W,int(xx[k+1]+.5f));i++)ink(i,j,c,a);
 }
}
void bush(F x,F y,F w,F h,C dark,C mid,C light,F weight=1){
 for(int i=0;i<12;i++){
  F q=randf(-.93,.93),X=x+w*q,Y=y+h*(randf(-1,.6)*sqrtf(1-q*q));
  F r=randf(.21,.55)*w,s=randf(.26,.69)*h;
  C col=mix(dark,mid,u()*.77f);
  oval(X,Y,r,s,col,weight);
  for(int j=0;j<44;j++){
   F p=randf(-1,1),t=randf(-1.16,.97)*sqrtf(1-p*p);
   F b=unit(.45-t*.72+randf(-.38,.3));
   C tint=b<.6?mix(dark,mid,b*1.6):mix(mid,light,(b-.6f)*2.49f);
   F a=randf(.025,.21)*r+.24;
   oval(X+p*r,Y+t*s,a,a*randf(.36,.88),tint*randf(.87,1.10),weight,randf(-.95,.95));
  }
 }
}
void tree(F x,F y,F w,F lean,C bark,C side,C canopy,C mid,C high){
 F h=y+40;
 auto X=[&](F t){return x+t*lean+sin(t*8)*w*.32;};
 for(int i=0;i<14;i++){
  F t=i/14.f,q=t+1.f/14,r=w*(1-.60*t),a=X(t),b=X(q),Y=y-t*h,Z=y-q*h;
  rod(a,Y,b,Z,r,r*.96,bark);
  F l=x<290?1:-1;
  rod(a+r*.72*l,Y,b+r*.7*l,Z,r*.25,r*.19,side,.75);
  for(int j=0;j<7;j++){
   F m=randf(-.85,.85);
   rod(a+r*m,Y,b+r*m*.98,Z,randf(.2,.1*r+.35),.15,mix(side,bark,u()),.43);
  }
  if(t>.23&&u()>.28){
   F sign=(i%2?1:-1),dx=randf(11,36)*sign*(1+w*.05),dy=randf(4,29);
   rod(a,Y,a+dx*.7,Y-dy*.42,r*.49,r*.24,bark);
   rod(a+dx*.7,Y-dy*.42,a+dx,Y-dy,r*.3,.4,bark);
   bush(a+dx,Y-dy,randf(10,20)+w*1.35,randf(4,10)+w*.5,canopy,mid,high);
  }
 }
}
void rock(F x,F y,F w,F h,F light=0,F moss=1){
 // Angular wet faces topped by irregular, softly lit moss cushions.
 bool left=x<245;F d=left?1:-1;
 F a=randf(-.55,-.25), b=randf(.08,.49),j=randf(.83,1.16);
 C shadow=mix(0x102a34,0x42605b,light), side=mix(0x294342,0x758977,light);
 C deep=mix(0x0c352b,0x416536,light), leaf=mix(0x32602e,0x90b736,light);
 C lime=mix(0x659136,0xe3ed6b,light);
 oval(x,y+1,w*1.04,h*.18,0x07242c,.59);
 poly({{x-w,y-h*.12f},{x-w*.86f,y-h*.66f},{x+a*w,y-h*j},{x+b*w,y-h*.93f},{x+w*.78f,y-h*.69f},{x+w,y-h*.26f},{x+w*.73f,y+h*.048f},{x+w*.13f,y+.09f*h},{x-w*.7f,y}},shadow);
 poly({{x+d*w*.94f,y-h*.24f},{x+d*w*.65f,y-h*.76f},{x+d*w*.24f,y-h*.69f},{x+d*w*.04f,y-h*.12f},{x+d*w*.42f,y-h*.03f}},side,.69);
 for(int i=0;i<int(w*2);i++){
  F q=randf(-.87,.87),Y=y-h*randf(.05,.72)*(1-q*q*.55),X=x+q*w;
  oval(X,Y,randf(.2,.09*w+.3),randf(.15,.049*h+.3),u()<.48?side:shadow*0.7f,.42,randf(-.9,.5));
 }
 if(moss>.05){
  for(int i=0;i<16;i++){
   F t=randf(-.82,.82),X=x+t*w,Y=y-h*(.94-.55*t*t+randf(-.09,.05));
   F a=randf(.11,.25)*w*moss,b=randf(.08,.21)*h*moss;
   C m=mix(deep,leaf,randf(.13,.9));oval(X,Y,a,b,m,1);
   for(int k=0;k<29;k++){
    F q=randf(-1,1),s=randf(-1.15,.7)*sqrtf(1-q*q);
    oval(X+q*a,Y+s*b,randf(.27,.86+a*.12),randf(.19,.45+b*.09),s<-.64?mix(leaf,lime,u()):mix(deep,leaf,u()),.91,randf(-1,1));
   }
  }
 }
 for(int k=0;k<4;k++)
  oval(x+randf(-w*.61,w*.61),y+randf(.5,h*.147),randf(.8,w*.29+.9),.35,mix(0x257a77,0xa0ceaa,light),.45);
}
void fern(F x,F y,F size,F glow){
 C base=mix(0x0d4431,0x699632,glow),tip=mix(0x608e32,0xe7ed6b,glow);
 for(int j=-5;j<=5;j++){
  F dx=size*(j*.21+randf(-.09,.09)),dy=size*randf(.64,1.08)*(1-.14f*abs(j));
  for(int i=1;i<=16;i++){
   F t=i/16.f,X=x+dx*t,Y=y-dy*(1.75*t-.75*t*t)+abs(dx)*t*t*.22;
   F p=t-.0625;C col=mix(base,tip,t*randf(.4,1));
   rod(x+dx*p,y-dy*(1.75*p-.75*p*p)+abs(dx)*p*p*.22,X,Y,.41,.29,col);
   if(i>3)for(int s:{-1,1}){
    F v=size*.128*sin(t*3.13);
    rod(X,Y,X+v*(s+.6*dx/size),Y-v*(.64-s*dx/size),.049*size*(1-.6*t),.1,col);
   }
  }
 }
}
void sky(){
 seed=193043;
 for(int j=0;j<H;j++)for(int i=0;i<W;i++){
  F x=i/F(SS),y=j/F(SS),distance=hypotf(x-302,y-35);
  pixels[j][i]=mix(0xfff4b9,0x6fb6a4,distance/195);
 }
 for(int n=0;n<3;n++){
  for(int i=0;i<39;i++){
   F x=randf(-10,490),y=110+n*8+randf(-9,9);
   C tint=mix(0xafce88,0xfff7ce,unit(1-hypotf(x-303,y-47)/120));
   C col=mix(0x215952,tint,.78-n*.17);
   tree(x,y,randf(.65,1.9)+n*.72,randf(-17,17),col,col*1.2,col,col*1.17,col*1.34);
  }
  for(int j=0;j<20;j++)oval(230,120,340,27+j*3,0xd9ecd2,.018);
 }
 for(int i=0;i<70;i++){
  F x=randf(-15,500),y=randf(103,133);
  bush(x,y,randf(5,23),randf(3,9),0x356c5e,0x6f9e5a,0xd0df68);
 }
 for(int i=0;i<27;i++){
  F x=i%2?randf(345,498):randf(-15,204);
  tree(x,randf(132,155),randf(2,6),randf(-32,18),0x224943,0x577658,0x1e5950,0x447e45,0x96bd3c);
 }
 for(int i=0;i<28;i++){
  F x=i%2?randf(332,480):randf(-8,206);
  bush(x,randf(115,155),randf(13,43),randf(5,14),0x10382f,0x447738,0xb2da49);
 }
 tree(103,170,15,-17,0x132d32,0x4f5840,0x0c3c32,0x2b6a39,0x9fbf39);
 tree(390,159,11,25,0x183531,0x617441,0x0c3c32,0x2f6332,0xb2c937);
 for(int i=0;i<8;i++)bush(randf(96,215),randf(-3,51),randf(22,51),randf(9,20),0x164c3d,0x5f8c31,0xc2dd48);
 // A shaft of light behind the nearer trees.
 for(int j=0;j<H*.6;j++)for(int i=0;i<W;i++){
  F x=i/F(SS),y=j/F(SS),q=x+y*.68;
  F a=expf(-((q-316)*(q-316)/5500));
  pixels[j][i]=mix(pixels[j][i],0xffefae,a*(.25+.16*sinf(q*.41)+.05*sinf(q*1.44))*unit(1-y/210));
 }
}
void pool(F x,F y,F rx,F h){
 for(int j=max(0,int(y*SS));j<min(H,int((y+h)*SS));j++){
  F t=(j/float(SS)-y)/h;
  for(int i=max(0,int((x-rx)*SS));i<min(W,int((x+rx)*SS));i++){
   F p=(i/float(SS)-x)/rx;
   F v=unit(1-p*p*1.7f);
   C c=mix(0x07313b,0x148d86,v);
   c=mix(c,0x5de8ca,v*(.13+.67*expf(-t*t*16)));
   c=mix(c,0x164e59,t*.41);
   pixels[j][i]=c;
  }
 }
 for(int i=0;i<2350;i++){
  F p=randf(-.97,.97),t=fract(u()+timep*(1+i%2));
  F q=x+(p+.055*sin(t*11+p*8))*rx;
  F Y=y+h*t;
  F l=sin(t*16+9*p)*.38+.55;
  C tint=u()<.55?C(0x022939):mix(0x3dbaaf,0xa5fcc7,l);
  oval(q,Y,randf(.33,rx*.115),randf(.21,.89),tint,randf(.09,.52)*unit(sin(t*3.14)*6)*unit(1.5-p*p),.025*sin(t*12));
 }
 for(int k=0;k<310;k++){
  F p=randf(-.75,.75),t=fract(u()+timep);
  F Y=y+h*t,q=x+(p+.08f*sin(t*5))*rx;
  oval(q,Y,randf(.45,5),randf(.18,.46),0xd5ffee,.72*unit(1-p*p)*unit(sin(t*11+p*7))*unit(sin(t*3.14)*7));
 }
}
void fall(F x,F y,F w,F h,F drift){
 for(int i=0;i<300;i++){
  F p=randf(-1,1);
  F X=x+p*w,dy=y+cos(p*6)*1.2f;
  F amt=.5+.25*sin(p*14)+.21*sin(36*p)+randf(-.11,.15);
  C blue=mix(0x108d8c,0xccfff4,amt);
  F offset=drift+randf(-1.1,1.3)+p*1.8;
  F v=randf(.35,1.66);
  F b=fract(u()+timep*(2+i%4));
  for(int a=0;a<16;a++){
   F t=a/16.f,T=t+.0625;
   auto xx=[&](F t){return X+offset*t+.52*sin(6*t+timep*tau*2+p*6);};
   auto yy=[&](F t){return dy+h*(.29*t+.71*t*t);};
   C color=mix(blue,0xf4ffff,unit((.14-abs(t-b))*7)*.83f);
   rod(xx(t),yy(t),xx(T),yy(T),v,v,color,.67);
  }
  oval(X,dy,randf(1,3.3),randf(.32,1.25),0xd6fff2,.43);
 }
 for(int j=0;j<14;j++)oval(x+drift,y+h,w*randf(1,1.57),h*randf(.2,.55),0xaaffee,.037);
 for(int j=0;j<350;j++){
  F p=randf(-1.2,1.2),t=fract(u()+timep*(2+j%3)),r=randf(.4,2.9);
  F X=x+drift+p*(w+6*t),Y=y+h+randf(-1.9,2)+t*randf(1,6);
  C c=mix(0x6fdcc7,0xffffff,u());
  oval(X,Y,r*(1+2*t),r*.89,c,.86*(1-t));
  F z=fract(t+.2);
  oval(X+z*randf(-4,4),Y-h*randf(.05,.33)*sin(z*3.14),r*.24,r*.26,0xf8fffb,.89*sin(z*3.14));
 }
}
void render(){
 seed=1691;
 pool(259,112,100,35);
 pool(245,136,176,51);
 pool(231,192,239,141);
 for(int i=0;i<22;i++){
  F x=randf(20,454);
  if(x<230||x>299)rock(x,randf(129,143),randf(10,33),randf(11,25),randf(.22,.73));
 }
 for(int i=0;i<11;i++)rock(165+17*i,138+randf(-2,2),randf(10,20),randf(10,16),randf(.24,.5),.61);
 fall(253,123,19,20,-4);
 fall(286,125,7,13,1);
 rock(274,146,11,10,.69);
 rock(219,146,18,13,.42);
 for(int k=0;k<15;k++)rock(81+21*k,randf(193,205),randf(15,36),randf(17,34),randf(.15,.72));
 rock(258,202,40,25,.37);
 rock(310,201,38,41,.81);
 rock(136,200,42,39,.63);
 fall(189,171,22,43,-8);
 fall(222,175,10,34,-3);
 fall(277,178,8,23,2);
 rock(245,210,19,16,.4);
 rock(305,218,22,13,.74);
 rock(148,218,17,19,.5);
 for(int i=0;i<8;i++){
  F p=fract(u()+timep);
  F x=randf(172,306),y=randf(224,291);
  for(int j=0;j<23;j++){
   F q=j*tau/23;
   oval(x+15*p*cos(q),y+p*4*sin(q),1.65,.33,0xb9ffda,.64*(1-p));
  }
 }
}
void foreground(){
 seed=4511; fg=true;
 for(int j=0;j<2;j++){
  for(int i=0;i<34;i++){
   F Y=randf(137,198);
   F X=j?randf(349-(Y-130)*.14,485):randf(-5,146+(192-Y)*.43);
   rock(X,Y,randf(19,43),randf(8,33),randf(.23,.76));
  }
  for(int i=0;i<24;i++){
   F Y=randf(199,272);
   F X=j?randf(367+(Y-220)*.48,495):randf(-5,87+(254-Y)*.57);
   rock(X,Y,randf(17,53),randf(10,34),randf(.05,.65));
  }
 }
 for(int j=0;j<2;j++){
  F x=j?436:51;
  tree(x,210,22,j?41:-32,0x0b2226,0x304b31,0x133e31,0x326a37,0x86b733);
  for(int i=0;i<13;i++){
   F Y=randf(208,240),X=x+randf(-73,73);
   rod(x,170,X,Y,randf(4,9),.7,0x132e26);
  }
  for(int i=0;i<15;i++)bush(x+randf(-60,60),randf(162,219),randf(16,34),randf(9,18),0x083434,0x246444,0x83b83b);
 }
 rock(348,233,48,32,.51);
 rock(412,241,32,42,.34);
 rock(119,232,31,20,.57);
 rock(95,256,27,13,.23);
 rock(274,258,18,8,.31,.27);
 rock(247,262,7,4,.27,.06);
 rock(161,277,27,13,.42);
 rock(200,280,11,5,.32,.12);
 rock(94,310,48,29,.37);
 rock(29,302,55,46,.56);
 rock(382,290,26,19,.41);
 rock(430,303,54,43,.25);
 rock(480,288,44,51,.43);
 for(int j=0;j<2;j++){
  for(int i=0;i<14;i++){
   F x=j?randf(372,482):randf(-6,128);
   rock(x,322+randf(-4,17),randf(14,46),randf(11,36),randf(.04,.49));
  }
  for(int k=0;k<25;k++){
   F x=j?randf(352,486):randf(-9,112);
   fern(x,randf(300,350),randf(12,53),randf(0,.72));
  }
  for(int k=0;k<16;k++){
   F x=j?randf(326,450):randf(46,141);
   fern(x,randf(177,214),randf(7,25),randf(.18,.76));
  }
 }
 for(int i=0;i<8;i++)bush(randf(4,135),randf(-12,26),randf(26,49),randf(12,25),0x072a28,0x1e5840,0x799c34);
 // Sunlit orange maple over the water.
 rod(487,75,382,54,10,5,0x382b23);
 rod(382,54,302,48,5,1.21,0x433926);
 for(int j=0;j<17;j++){
  F x=randf(323,468),y=randf(-15,73);
  rod(x,57,x-43,y,2,.43,0x2e3423);
  bush(x-37,y,randf(17,33),randf(5,15),0x8a351b,0xe56518,0xffc83c);
 }
 for(int j=0;j<37;j++){
  F x=randf(300,490),y=randf(-20,62);
  bush(x,y,randf(12,29),randf(5,11),0x7c391c,0xf07b1c,0xffdb52);
 }
 fg=false;
}
void drift(){
 seed=1357367;
 for(int i=0;i<19;i++){
  F b=u(),t=fract(timep+b);
  F ox=randf(317,430),x=ox-175*t+21*sinf(t*14+tau*b);
  F y=randf(44,80)+t*225+4*cos(t*12);
  F r=randf(.44,1.6)*(.6f+.7f*t);
  C tint=mix(0xff781d,0xffea68,u());
  F alpha=unit(sin(t*3.141593)*3)*unit((y-55)*.067);
  oval(x,y,r*(.8+.37*cos(t*33)),r*.48,tint,alpha,sin(t*25));
 }
 for(int k=0;k<12;k++){
  F t=fract(timep+u());
  F x=randf(127,334)+8*sin(t*8),y=225+t*100;
  F r=randf(.65,2.4);
  C tint=mix(0xf68114,0xffdb43,u());
  oval(x,y+1,r*1.4,.53,0x024440,.9*unit(sin(t*3.141593)*4));
  oval(x,y,r,.81,tint,unit(sin(t*3.141593)*4),.44*sin(t*6));
 }
 for(int i=0;i<65;i++){
  F p=u(),x=randf(193,234)+25*cos(p*tau),y=randf(219,322);
  F a=powf(unit(.5+.5*sin(tau*(p+timep*2))),4);
  oval(x,y,randf(1.3,4.7),.52,0xffeda6,a*.78);
  if(i%8==0){oval(x,y,.41,2.78,0xfff8bf,a*.83);oval(x,y,1.1,.89,0xfffee6,a);}
 }
}
void save(int frame){
 char name[64];snprintf(name,sizeof name,"frame-%02d.ppm",frame);
 FILE*fp=fopen(name,"wb");fprintf(fp,"P6\n480 320\n255\n");
 for(int y=0;y<320;y++)for(int x=0;x<480;x++){
  C col;
  for(int j=y*SS;j<(y+1)*SS;j++)for(int i=x*SS;i<(x+1)*SS;i++)col=col+pixels[j][i]*(1-cover[j][i])+front[j][i];
  col=col*(1.f/(SS*SS));
  F d=hypotf(x-281,y-40);
  F ray=x+y*.7f;
  F flare=.52*expf(-d*d/3523)+.9*expf(-d*d/221);
  flare+=.189f*expf(-(ray-306)*(ray-306)/3700)*unit(1-y/283.f)*(.67+.35*sin(ray*.27+.1*sin(tau*timep)));
  col=mix(col,0xffefae,flare);
  F edge=hypotf((x-245)/252.f,(y-149)/190.f);
  col=col*((1-.29f*unit((edge-.67f)*1.7f)))+C(0x050505)*randf(-.22,.33);
  for(F v:{col.r,col.g,col.b})fputc(int(clamp(v,0.f,255.f)),fp);
 }
 fclose(fp);
}
int main(int argc,char**argv){
 sky();copy(&pixels[0][0],&pixels[0][0]+W*H,&background[0][0]);
 foreground();
 for(int i=0;i<(argc>1?atoi(argv[1]):40);i++){
  copy(&background[0][0],&background[0][0]+W*H,&pixels[0][0]);
  timep=i/40.f;render();drift();save(i);
 }
}
