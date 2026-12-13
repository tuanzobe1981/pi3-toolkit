#if !defined(PI3UI_FAKE_SPI) || !defined(PI3_FIELD_TEST) || !defined(PI3_AI_TEST)
#error Simulated hardware required
#endif
#ifdef NDEBUG
#undef NDEBUG
#endif
#define main pi_main
#include "../main.cpp"
#undef main
#include <cassert>
#include <string>
#include <vector>
bool catchField(bool,const char*){assert(false);return false;}
namespace {
using namespace assist;
using std::string;
std::vector<string> sent;
Touch finger;
bool available=true;
bool transmit(const char*msg){
 assert(!strstr(msg,"PRIVATE")&&!strstr(msg,"192.0.2.")&&!strstr(msg,"11223344"));
 sent.emplace_back(msg);return available;
}
void move(int s,int x=0,int y=0){
 m.now+=11;assist::handle(finger,s,x,y);
}
void release(){for(int i=0;i<4;i++)move(0);}
void tap(int x,int y){for(int i=0;i<3;i++)move(1,x,y);release();}
void finishPage(){tap(55,117);}
void button(){tap(446,25);}
void yes(){tap(335,283);}
void no(){tap(56,283);}
void paint(const char*name){
 finger.preparePress();render();press::paint();assist::draw();
 if(const char*dir=getenv("PI3_SIM_VIEWS"))assert(ppm(dir,name));
}
void tick(int dt){m.now+=dt;assist::poll(m.now);}
void put(string token,string result,int mode=0600){
 FILE*f=fopen(assist::path,"wb");assert(f);
 auto b=token+"\n"+result+"\n";
 assert(fwrite(b.data(),1,b.size(),f)==b.size());fclose(f);
 assert(!chmod(assist::path,mode));tick(166);
}
void selectChoice(Option o){
 assert(ui.phase==Choices);
 for(int j=0;j<ui.options;j++)if(ui.items[j]==o){
  tap(100+(j%2)*230,140+j/2*46);assert(ui.focus==j);yes();return;
 }
 assert(false);
}
void run(){
 path="inbox";aiui::sendHook=transmit;release();
 FILE*f=fopen("requests","w");assert(f);
 int count=0;
 for(int i=0;i<=int(AIMENU);++i){
  m.page=View(i);
  if(i==BOOT||i==HOME||i==MENU||i==UTILITIES){assert(!eligible());continue;}
  assert(eligible());release();button();
  assert(ui.phase==Choices&&ui.view==m.page&&ui.options==6&&ui.busy);
  assert(sent.back().find("assist\t")==0&&sent.back().find("screen="+std::to_string(i))!=string::npos);
  fprintf(f,"%s\n",sent.back().c_str());++count;
  string token=ui.id;button();assert(ui.phase==Off&&m.page==View(i)&&sent.back()=="cancel\t"+token);
 }
 fclose(f);assert(count==23);
 m.page=DISPLAY;m.bright=85;paint("01-display");
 move(1,446,25);move(1,446,25);move(1,310,25);release();assert(ui.phase==Off);
 button();assert(ui.phase==Choices);tick(600);paint("02-choices");
 selectChoice(Edit);assert(ui.phase==Preview&&m.bright==85);yes();assert(m.bright==85);
 finishPage();paint("03-edit");no();assert(ui.phase==Off&&m.bright==85);
 button();selectChoice(Edit);finishPage();yes();assert(ui.phase==Changed&&m.bright==70);
 finishPage();paint("04-undo");no();assert(m.bright==85&&ui.phase==Answer);
 button();button();selectChoice(Edit);finishPage();m.bright=90;yes();
 assert(m.bright==90&&ui.phase==Answer);button();
 button();selectChoice(Edit);finishPage();yes();finishPage();yes();assert(ui.phase==Choices);
 selectChoice(Undo);assert(m.bright==90);button();
 button();string oldID=ui.id;selectChoice(Check);string id=ui.id;
 assert(id!=oldID&&sent.back().find("\tcheck")!=string::npos&&ui.phase==Waiting);
 put(oldID,"READ\nTin cũ");assert(ui.phase==Waiting);
 put(id,"READ\nSai quyền",0644);assert(ui.phase==Waiting);
 put(id,"DONE\nSai lúc");assert(ui.phase==Waiting);
 put(id,"READ\nThử\nnext\tfix\tretry");
 assert(ui.phase==Answer&&!ui.rule&&!ui.shown&&ui.suggestions==2);
 tick(38);assert(ui.shown>0&&ui.shown<=3);finishPage();yes();
 assert(ui.phase==Choices&&ui.items[0]==Fix&&ui.items[1]==Retry);tick(680);paint("05-next");
 selectChoice(Retry);id=ui.id;assert(ui.phase==Waiting);
 put(id,"RULE\nQuy tắc · Màn hình\n'Giữ nguyên' if brightness >= 70 else 'Đổi độ sáng'\nDòng ba\nDòng bốn\nDòng năm\nDòng sáu");
 assert(ui.phase==Answer&&ui.rule&&pages()>=2);size_t before=sent.size();finishPage();yes();assert(sent.size()==before);
 paint("06-rule");
 while(ui.at+1<pages()){tap(411,227);finishPage();}
 yes();assert(ui.phase==Running&&sent.back()=="accept\t"+id);yes();assert(sent.size()==before+1);
 put(id,"RULE\nHết hạn");assert(ui.phase==Running);
 put(id,"DONE\nChỉ thử quy tắc mẫu.");assert(ui.phase==Answer&&!ui.rule);button();
 button();selectChoice(Fix);id=ui.id;put(id,"RULE\nKế hoạch");button();assert(sent.back()=="cancel\t"+id);
 button();selectChoice(Explain);tick(120005);assert(ui.phase==Answer&&!ui.rule);button();
 available=false;button();yes();assert(ui.phase==Answer);button();available=true;
 button();m.page=CAMERA;tick(1);assert(ui.phase==Off&&sent.back().find("cancel\t")==0);
 field.camera.choose(0);field.camera.begin(CameraForm::Password);strcpy(field.camera.draft,"PRIVATE");button();
 selectChoice(Read);assert(ui.phase==Answer&&!strstr(lines[0],"PRIVATE"));button();
 field.camera.begin(CameraForm::Address);field.camera.key(33);button();selectChoice(Edit);finishPage();paint("07-camera");
 yes();assert(!strcmp(field.camera.draft,"192.168.1.64"));no();assert(!*field.camera.draft);button();field.camera.clear();
 m.page=DISPLAY;tap(380,26);assert(m.page==HOME);
 puts("PASS AI overlay 23 application views, isolated touches, typewriter, suggestions, read, edit, approval, undo, cancellation, paging, rule gate, redaction, stale response and offline");
}
}
int main(){run();return 0;}
