#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST)
#error "Offline jack test requires simulated hardware and IPC."
#endif
#define main pi_entry
#include "../main.cpp"
#undef main
#include <cassert>
#include <string>
static std::string seen;
static Touch touch;
bool catchField(bool media,const char*msg){
 assert(!media);
 seen=msg;return true;
}
static void tap(int x,int y){
 seen.clear();for(int j=0;j<3;j++)touch.sample(1,x,y);
 for(int j=0;j<4;j++)touch.sample(0);
 render();
}
int main(){
 field.live=true;field.stateFile="state";m.set(UTILITIES);
 for(int j=0;j<4;j++)touch.sample(0);
 tap(228,104);assert(m.page==AUDIO&&seen=="jack");
 tap(190,278);assert(seen=="tone 55");tap(120,193);assert(seen=="tone 0"&&!m.speaker);
 tap(190,278);assert(seen.empty());tap(130,195);assert(m.speaker);
 tap(95,121);assert(!m.volume);tap(198,279);assert(seen.empty());
 tap(422,121);assert(m.volume==5);tap(191,276);assert(seen=="tone 5");
 seen.clear();m.tick(m.now+60000);assert(!m.asleep&&m.page==AUDIO&&field.page==Field::Jack&&seen.empty());
 tap(220,272);assert(seen=="tone 5");tap(27,26);assert(m.page==UTILITIES&&seen=="close");
 tap(400,92);assert(m.page==SETTINGS);tap(414,260);assert(m.page==AUDIO&&seen=="jack");
 tap(33,28);assert(m.page==SETTINGS&&seen=="close");
 entry.diagnostic=true;m.set(AUDIO);tap(220,272);assert(seen.empty());
 puts("PASS offline 3.5 mm jack controls, volume, mute, explicit tones, awake while idle, return and diagnostic mode.");
}
