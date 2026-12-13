#pragma once
// These are user-facing SPI ceilings only. Lower speeds are for startup or recovery.
constexpr int rates[]={10,12,14,16,18,20};
constexpr int sleepSeconds[]={30,60,120,300,0};
static const char* const periods[]={"30 giây","1 phút","2 phút","5 phút","Luôn bật"};
static int indexHz(int mhz){
 for(int i=0;i<6;++i)if(mhz==rates[i])return i;
 return -1;
}
struct Mode {
 int current=4,selected=4,saved=4;
 bool available=true,testing=false,apply=false;
 Ms deadline=0,started=0;
 const char *message=nullptr;
 void choose(int rate){
  if(!testing&&(rate==saved||indexHz(rate)>=0)){selected=rate;message=nullptr;}
 }
 // The base button can immediately lower the speed after a successful trial.
 // When recovering below 10 MHz it must also use the confirmation deadline.
 bool toBase(Ms now){
  if(!available||testing)return false;
  choose(rates[0]);
  if(saved<rates[0])return begin(now);
  saved=selected;apply=current!=saved;message="Đã về 10 MHz";return false;
 }
 bool begin(Ms now){
  if(!available||testing||selected==saved||indexHz(selected)<0||indexHz(selected)>indexHz(saved)+1)return false;
  testing=true;apply=true;started=now;deadline=now+15000;message=nullptr;return true;
 }
 bool canKeep(Ms now)const{return testing&&current==selected&&now>=started+2000&&now<deadline;}
 void cancel(const char*why="Đã trở về tốc độ trước"){
  testing=false;apply=true;selected=saved;deadline=0;message=why;
 }
 bool expire(Ms now){
  if(testing&&now>=deadline){cancel("Hết giờ · Đã về tốc độ trước");return true;}
  return false;
 }
 bool keep(Ms now){
  if(!canKeep(now))return false;
  saved=selected;deadline=0;testing=false;message="Đã chọn tốc độ mới";return true;
 }
};
static Mode speed;
static bool saveIssue=false;
