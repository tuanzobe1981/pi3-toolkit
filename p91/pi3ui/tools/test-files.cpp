#if !defined(PI3UI_FAKE_SPI)||!defined(PI3_FILES_TEST)
#error "Simulation only"
#endif
#define main isolated
#include "../main.cpp"
#undef main
#include <cassert>
#include <initializer_list>
static char message[410]{};
static int sent=0;
bool catchMedia(const char*s){assert(strlen(s)<sizeof message);strcpy(message,s);++sent;return true;}
int main(int argc,char**argv){
 assert(argc==2);
 auto publish=[&](const char* data,int mode=0600){
  char path[512];assert(snprintf(path,sizeof path,"%s.new",argv[1])<(int)sizeof path);
  FILE *f=fopen(path,"w");assert(f&&fputs(data,f)>=0);assert(!fclose(f));
  assert(!chmod(path,mode));assert(!rename(path,argv[1]));
 };
 auto response=[&](const char*data){publish(data);assert(fm.poll(m.now));render();};
 Touch tft;
 auto tap=[&](int x,int y){
  for(int k=0;k<4;k++)tft.sample(0);
  for(int k=0;k<3;k++)tft.sample(1,x,y);
  for(int k=0;k<4;k++)tft.sample(0);
  render();
 };
 auto button=[&](KeyRect r){tap(r.x+r.w/2,r.y+r.h/2);};
 auto key=[&](int i){button(keyBox(i));};
 auto command=[&](const char*expected){assert(fm.view==fm.WAIT&&!strcmp(message,expected));};
 transfer.live=true;transfer.ok=true;
 m.set(FILES);
 FilePage::Page previews[]={fm.ROOT,fm.LIST,fm.ACTIONS,fm.RENAME};
 for(int i=0;i<4;i++){fm.demo(i);render();assert(fm.view==previews[i]);}
 fm.begin();button(fm.slot(5));assert(m.page==IMPORT&&m.importFrom==FILES);
 tap(27,21);assert(m.page==FILES&&fm.view==fm.ROOT);
 fm.path=argv[1];
 const char page[]="FM1 4 0 4 0 0\n\n0123456789abcdef 8891251645 Tệp mở.pdf\n123456789abcdef0 4096 Hẹn gặp lại.txt\n23456789abcdef01 0 Mẫu\n";
 publish(page);button(fm.slot(4));command("fs list 4 0");assert(!fm.poll(m.now));
 publish(page,0644);assert(!fm.poll(m.now));
 for(const char *bad:{"FM1 1 0 0 0 0\n\n","FM1 4 0 0 0 101\n\n","FM1 4 0 1 0 0\n\n0123456789abcdef 12 ../a\n",
   "FM1 4 0 1 0 0\n\n0123456789abcdeg 12 a\n","FM1 4 0 1 0 0\n\n0123456789abcdef 1 a\xff\n",
   "FM1 4 0 2 0 0\n\n0123456789abcdef 1 a\n0123456789abcdef 1 b\n"}){
  publish(bad);assert(!fm.poll(m.now));
 }
 assert(!unlink(argv[1])&&!symlink("/dev/null",argv[1]));assert(!fm.poll(m.now));
 response(page);assert(fm.view==fm.LIST&&fm.current.count==3&&fm.current.rows[0].bytes==8891251645ULL);
 tap(260,281);command("fs list 4 1");
 response("FM1 4 1 4 0 0\n\n8888888888888888 123 CUỐI.txt\n");
 assert(fm.current.count==1);tap(41,281);command("fs list 4 0");response(page);
 tap(100,107);button(fm.action(0));assert(fm.view==fm.COPY);
 button(fm.slot(4));assert(fm.view==fm.COPY);
 button(fm.slot(1));command("fs copy 0123456789abcdef 1");
 int start=sent;
 response("FM1 4 0 4 1 54\nĐang sao chép…\n");assert(fm.current.busy&&fm.current.percent==54);
 tap(88,108);tap(399,284);assert(sent==start);
 response(page);tap(101,160);button(fm.action(1));button(fm.slot(3));
 command("fs move 123456789abcdef0 3");response(page);
 strcpy(entry.field,"dummy");entry.caps=true;entry.layout=2;
 tap(80,107);button(fm.action(2));assert(fm.view==fm.RENAME&&!strcmp(fm.ending,".pdf"));
 key(28);assert(!strcmp(fm.stem,"Tệp m"));key(31);key(20);key(0);key(29);key(0);
 key(32);command("fs rename 0123456789abcdef Tệp m Q1");
 assert(!strcmp(entry.field,"dummy")&&entry.caps&&entry.layout==2);entry.clean();
 response(page);tap(92,107);button(fm.action(2));tap(405,25);key(32);
 assert(fm.warn&&fm.view==fm.RENAME);key(30);key(6);assert(fm.warn&&!*fm.stem);tap(25,24);
 start=sent;button(fm.action(3));tap(79,273);assert(sent==start&&fm.view==fm.REMOVE);
 tap(355,281);assert(fm.view==fm.ACTIONS);button(fm.action(3));m.now+=700;
 assert(fm.poll(m.now));render();tap(88,272);tap(88,272);
 assert(sent==start+1);command("fs delete 0123456789abcdef");
 m.now=fm.deadline+1;assert(fm.poll(m.now)&&fm.view==fm.FAIL);render();
 tap(193,280);command("fs list 4 0");response("FM1 4 0 0 0 0\nĐã xóa\n");
 assert(!fm.current.count);tap(388,278);command("fs list 4 0");tap(28,23);
 transfer.live=false;button(fm.slot(0));assert(fm.view==fm.FAIL);tap(28,23);tap(28,23);assert(m.page==MENU);
 m.set(FILES);tap(438,28);assert(m.page==HOME&&fm.view==fm.ROOT&&!*fm.stem&&!*fm.chosen.id);
 puts("PASS file UI: upload + return, snapshots, stale/malformed/unsafe data, pages, busy, copy, move, UTF-8 rename, Wi-Fi isolation, delete guard, timeout, no replay, navigation.");
}
