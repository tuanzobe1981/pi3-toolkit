#ifndef PI3UI_FAKE_SPI
#error "This test must use a simulated panel"
#endif
#define main pi_main
#include "../main.cpp"
#undef main
#include <cassert>
static Touch input;
static void releasePanel(){for(int i=0;i<4;i++)input.sample(0);}
static void poke(int x,int y){for(int i=0;i<3;i++)input.sample(1,x,y);releasePanel();render();}
static void emptyAlbum(const char*dir){
 m.set(PHOTO);render();
 assert(!field.live&&galleryCards()&&field.current.status==Field::Busy);
 // No media service, no USB, then an empty but valid photo reply.
 poke(80,156);assert(nature::view==0&&nature::fromCard);
 poke(44,24);assert(galleryCards()&&field.page==Field::Photo);
 field.failed=true;render();assert(galleryCards());
 poke(394,202);assert(nature::view==2);
 poke(44,24);assert(galleryCards());
 field.current.status=Field::Warn;field.received=true;
 strcpy(field.current.rows[4],"Chưa có ảnh");strcpy(field.current.rows[5],"0");
 render();assert(galleryCards());
 if(dir)assert(ppm(dir,"gallery-offline"));
 // Compare every rendered thumbnail pixel to the full animation decoder.
 for(int k=0;k<nature::num;k++){
  const auto* frame=nature::decode(k,0);
  for(int y=0;y<92;y++)for(int x=0;x<138;x++)
   assert(pixels[(93+y)*W+14+157*k+x]==frame[((2*y+1)*H/184)*W+(2*x+1)*W/276]);
 }
 poke(161,140);assert(galleryCards()); // gap
 for(int k=0;k<3;k++){
  poke(83+k*157,155);assert(nature::view==k&&field.page==Field::Off);
  poke(410,284);assert(nature::view==(k+1)%3);
  poke(58,284);assert(nature::view==k);
  poke(137,144);assert(nature::full);
  poke(30,18);assert(!nature::full&&nature::view==k);
  poke(30,18);assert(galleryCards()&&!nature::fromCard&&m.page==PHOTO);
 }
 poke(35,29);assert(m.page==MENU);
 m.set(HOME);
}
static void cycle(int k,const char* kind,const char*dir){
 const char* names[]={"sea","stream","aurora"};
 auto start=m.now;uint64_t seen[40]{};
 for(int f=0;f<=nature::frames;f++){
  m.tick(start+Ms(f)*nature::stepMs);render();
  assert(nature::frame()==f%nature::frames);
  uint64_t hash=1469598103934665603ULL;
  for(auto c:pixels)hash=(hash^c)*1099511628211ULL;
  if(f==nature::frames){assert(hash==seen[0]);break;}
  for(int j=0;j<f;j++)assert(seen[j]!=hash);
  seen[f]=hash;
  if(dir){char file[72];snprintf(file,sizeof file,"%s-%s-%02d",names[k],kind,f);assert(ppm(dir,file));}
 }
}
int main(int argc,char**argv){
 assert(argc==2||argc==3);const char*dir=argc==3?argv[2]:nullptr;
 illustrationOnly=true;m=Model{};m.sleepChoice=4;speed.current=20;
 top.bars=3;top.lan=true;strcpy(top.ssid,"Mạng minh họa");updateClock(1797038802);
 nature::restore(argv[1]);assert(nature::chosen==-1);m.set(HOME);releasePanel();
 emptyAlbum(dir);
 assert(!nature::select(-2)&&!nature::select(3));
 for(int k=0;k<3;k++){
  assert(nature::select(-1));m.set(HOME);poke(235,286);assert(m.page==MENU);
  poke(412,206);assert(m.page==PHOTO);field.example(PHOTO);
  poke(220,24);assert(nature::view==0&&field.page==Field::Off);
  poke(63,287);assert(nature::view==2);poke(399,287);assert(nature::view==0);
  for(int i=0;i<k;i++)poke(410,287);
  assert(nature::view==k&&!nature::full);
  cycle(k,"card",dir);poke(130,140);assert(nature::full);cycle(k,"full",dir);
  poke(30,19);assert(!nature::full&&m.page==PHOTO);poke(220,290);
  assert(m.page==HOME&&nature::chosen==k&&nature::view<0&&qt_glow::step()==-1);
  cycle(k,"home",dir);
  nature::restore(argv[1]);assert(nature::chosen==k);
  m.sleepChoice=0;m.tick(m.now+30000);assert(m.asleep&&!nature::due(m.now,0,-1));
  poke(240,284);assert(!m.asleep&&m.page==HOME);m.sleepChoice=4;
  poke(240,284);poke(410,210);poke(216,25);assert(nature::view==k);
  poke(226,21);assert(nature::view<0&&field.page==Field::Photo);
  poke(225,22);assert(nature::view==k);poke(28,23);assert(m.page==MENU&&nature::view<0);
 }
 assert(nature::select(-1));nature::restore(argv[1]);assert(nature::chosen==-1);
 FILE*f=fopen(nature::option,"wb");assert(f);fputs("N1 9\n",f);assert(!fclose(f));
 nature::restore(argv[1]);assert(nature::chosen==-1);assert(!unlink(nature::option));
 nature::restore("/dev/null/no-write");assert(!nature::select(0)&&nature::chosen==-1);
 puts("PASS offline gallery with 3 pixel-verified cards, empty/busy/failed media, 360 distinct frames in 9 cycles, fullscreen / home / persistence / sleep / invalid setting / write failure");
}
