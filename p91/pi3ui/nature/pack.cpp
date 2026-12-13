// Compile offline PPM sequences to tiled RGB565 palettes, spatially local,
// held constant for 40 frames. A static pixel keeps the same code on every pass.
#include <cstdio>
#include <cstdint>
#include <algorithm>
#include <vector>
#include <cassert>
#include <cstring>
using namespace std;
constexpr int W=480,H=320,S=16,F=40;
static uint16_t raw[F][H][W];
static int counts[65536],indexOf[65536];
void load(const char* folder){
 for(int f=0;f<F;f++){
  char path[500];snprintf(path,sizeof path,"%s/frame-%02d.ppm",folder,f);
  FILE*in=fopen(path,"rb");assert(in);
  int w,h,peak;assert(fscanf(in,"P6 %d %d %d",&w,&h,&peak)==3&&w==W&&h==H&&peak==255);
  int delim=fgetc(in);assert(delim=='\n'||delim==' ');
  for(int y=0;y<H;y++)for(int x=0;x<W;x++){
   int r=fgetc(in),g=fgetc(in),b=fgetc(in);assert(b>=0);
   raw[f][y][x]=((r*31+127)/255<<11)|((g*63+127)/255<<5)|((b*31+127)/255);
  }
  assert(fgetc(in)==EOF);fclose(in);
 }
}
int sq(int x){return x*x;}
int dist(int a,int b){
 return 4*sq((a>>11)-(b>>11))+sq(((a>>5)&63)-((b>>5)&63))+3*sq((a&31)-(b&31));
}
void writeScene(FILE*out){
 for(int y=0;y<H;y+=S)for(int x=0;x<W;x+=S){
  vector<int> unique;
  for(auto& f:raw)for(int r=0;r<S;r++)for(int c=0;c<S;c++){
   int a=f[y+r][x+c];if(!counts[a]++)unique.push_back(a);
  }
  sort(unique.begin(),unique.end(),[](int a,int b){return counts[a]==counts[b]?a<b:counts[a]>counts[b];});
  int size=unique.size(),n=min(256,size);
  // Farthest-first with a capped frequency weight preserves tiny bright features.
  if(size>256){
   vector<int> nearest(size,100000);
   for(int i=0;i<256;i++){
    int best=-1,p=i+1;
    for(int j=i+1;j<size;j++){
     nearest[j]=min(nearest[j],dist(unique[j],unique[i]));
     int score=nearest[j]*(8+min(14,counts[unique[j]]));
     if(score>best){best=score;p=j;}
    }
    swap(unique[i+1],unique[p]);swap(nearest[i+1],nearest[p]);
   }
  }
  for(int i=0;i<256;i++){
   int a=i<n?unique[i]:0;
   fputc(a&255,out);fputc(a>>8,out);
   if(i<n)indexOf[a]=i;
  }
  for(int i=n;i<size;i++){
   int d=100000,p=0;
   for(int j=0;j<n;j++){int t=dist(unique[i],unique[j]);if(t<d){d=t;p=j;}}
   indexOf[unique[i]]=p;
  }
  for(auto& f:raw)for(int r=0;r<S;r++)for(int c=0;c<S;c++)fputc(indexOf[f[y+r][x+c]],out);
  for(int a:unique)counts[a]=0;
 }
}
int main(int argc,char**argv){
 assert(argc==5);
 FILE*out=fopen(argv[1],"wb");assert(out);
 for(int i=2;i<=4;i++){load(argv[i]);writeScene(out);}
 assert(ftell(out)==19353600L&&!ferror(out));return fclose(out);
}
