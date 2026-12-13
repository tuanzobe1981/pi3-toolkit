#pragma once
// An overlay is bound to one view. Only explicit touch events can approve a
// local field change or ask the unprivileged service to try a validated rule.
namespace assist {
using aiui::eq;
using aiui::copy;
constexpr int Header=414,Rows=5,Limit=512;
enum Phase { Off,Choices,Waiting,Answer,Preview,Changed,Running,CommandPreview };
enum Option { Diagnosis,Check,Read,Explain,Fix,Retry,Edit,Undo,Suggest };
static const char*const verbs[]={"diagnose","check","","explain","fix","retry","",""};
struct Window {
 Phase phase=Off;View view=BOOT;
 bool busy=false,rule=false,hasResult=false,canUndo=false;
 int at=0,lines=0,options=0,focus=0,shown=0,chars=0;
 Option items[6]{},next[2]{};
 int suggestions=0;unsigned appVersion=0;
 Ms checkAt=0,until=0,since=0;
 char id[17]{},title[100]{},intro[160]{},issue[100]{},wire[8193]{};
 aids::Edit pending{},previous{};
};
static Window ui;
static unsigned revision;
static char lines[Limit][160]{};
#ifdef PI3_AI_TEST
static const char*path="/run/pi3ai/overlay";
#else
static constexpr const char*path="/run/pi3ai/overlay";
#endif
inline bool eligible(){
 return !m.asleep&&m.page!=CONNECT&&m.page!=BOOT&&m.page!=HOME&&m.page!=MENU&&m.page!=EXTRAS&&m.page!=UTILITIES;
}
inline bool full(){
 return (m.page==PHOTO&&(nature::full||(field.largePhoto&&galleryReady())))||
        (m.page==CAMERA&&field.watch&&field.camera.enlarged&&field.frameReady);
}
inline bool send(const char*s){
#ifdef PI3_AI_TEST
 return aiui::sendHook&&aiui::sendHook(s);
#else
 return field.live&&packetTo("/run/pi3ai/control.sock",s);
#endif
}
inline bool command(const char*s){
 if(!*ui.id)return false;
 char msg[48];snprintf(msg,sizeof msg,"%s\t%s",s,ui.id);return send(msg);
}
inline void cancel(){
 if(*ui.id)command("cancel");
 ui.id[0]=0;ui.busy=ui.rule=ui.hasResult=false;ui.suggestions=0;ui.wire[0]=0;
}
inline void stop(){
 cancel();ui=Window{};memset(lines,0,sizeof lines);++revision;
}
inline int length(const char*s){int n=0;while(*s){rune(s);++n;}return n;}
inline int pages(){return (ui.lines+Rows-1)/Rows;}
inline void animate(){
 ui.shown=0;ui.since=m.now;ui.chars=0;
 if(ui.phase==Choices)ui.chars=length(ui.intro);
 else for(int j=0;j<Rows&&ui.at*Rows+j<ui.lines;j++)ui.chars+=length(lines[ui.at*Rows+j]);
 ++revision;
}
inline bool wrap(const char*s){
 ui.lines=0;
 while(*s){
  if(*s==' '||*s=='\n'){++s;continue;}
  if(ui.lines>=Limit)return false;
  const char*p=s,*cut=nullptr;int w=0;
  while(*p&&*p!='\n'){
   auto old=p;int a=glyph(4,rune(p)).adv;
   if(w+a>428||p-s>158){p=old;break;}
   w+=a;if(*old==' ')cut=old;
  }
  if(*p&&*p!='\n'&&cut&&cut>s)p=cut;
  if(p==s)return false;
  memcpy(lines[ui.lines],s,p-s);lines[ui.lines++][p-s]=0;s=p;
 }
 return ui.lines>0;
}
inline void showText(Phase ph,const char*s){
 ui.phase=ph;ui.at=0;
 if(!wrap(s)){ui.phase=Answer;ui.rule=false;wrap("Nội dung không hợp lệ. Hãy chọn hướng khác.");}
 animate();
}
inline const char*label(Option o){
 switch(o){
  case Suggest:return "Đề xuất lệnh";
  case Check:return ui.issue;
  case Read:return "Đọc màn hình";
  case Edit:return ui.pending.name;
  case Undo:return "Hoàn tác";
  case Explain:return "Giải thích chỉ số";
  case Fix:return "Lập kế hoạch sửa";
  case Retry:return "Kiểm tra thêm";
  default:return ui.hasResult?"Xem chẩn đoán":"Chẩn đoán chung";
 }
}
inline void choices(bool more=false){
 ui.phase=Choices;ui.focus=0;ui.options=0;
 copy(ui.issue,aids::suggestion());
 ui.pending=aids::Edit{};bool editable=ui.pending.offer();
 auto add=[](Option o){
  if(ui.options>=6)return;
  for(int i=0;i<ui.options;i++)if(ui.items[i]==o)return;
  ui.items[ui.options++]=o;
 };
 if(m.page==TERMINAL&&!apps::busy&&apps::ui.input>=0)add(Suggest);
 if(more&&ui.canUndo)add(Undo);
 if(more)for(int j=0;j<ui.suggestions;j++)add(ui.next[j]);
 if(!more)add(Diagnosis);
 add(Check);add(Read);if(editable)add(Edit);add(Fix);
 if(more)add(Retry);
 add(Explain);add(Retry);add(Diagnosis);
 copy(ui.intro,more?"Bạn muốn Pi làm gì tiếp theo?":"Chọn tình huống rồi chạm Đồng ý.");
 animate();
}
inline void showResult(){
 ui.busy=false;
 if(ui.phase==Waiting||ui.phase==Running)showText(Answer,ui.wire);
 else if(ui.phase==Choices)ui.checkAt=0;
}
inline void fallback(const char*reason){
 char info[512];aids::read(info);
 ui.busy=ui.rule=false;ui.hasResult=true;ui.id[0]=0;
 snprintf(ui.wire,sizeof ui.wire,"%s\n%s\nGợi ý tiếp theo · %s",reason,info,ui.issue);
 showResult();
}
inline void request(Option opt){
 cancel();
 static uint32_t seq=0;
 unsigned long long key=(static_cast<unsigned long long>(fieldTime())<<20)|((++seq)&0xfffff);
 snprintf(ui.id,sizeof ui.id,"%016llx",key);
 // Keep the last real instrument for the independent AI model menu.
 char app[24],level[9],facts[161];
 copy(app,aiui::app);copy(level,aiui::level);copy(facts,aiui::facts);
 captureAI(m.page,true);copy(ui.title,m.page==AIMENU?"Cài đặt GPT":aiui::appName());
 char msg[400];int n=snprintf(msg,sizeof msg,"assist\t%s\t%s\t%s\t%s\t%s",ui.id,aiui::app,aiui::level,aiui::facts,verbs[opt]);
 aiui::context(app,level,facts);
 ui.checkAt=m.now;ui.until=m.now+120000;ui.busy=true;
 if(n<=0||size_t(n)>=sizeof msg||!send(msg))fallback("Chưa kết nối AI Core. Pi đọc trực tiếp trên máy.");
}
inline void start(){
 if(!eligible())return;
 stop();ui.view=m.page;choices();request(Diagnosis);
}
inline bool valid(const char*s){
 while(*s){
  const char*q=s;unsigned u=rune(s);
  if((u<32&&u!=9&&u!=10)||(u>=127&&u<160)||u>0x10ffff||(u>=0xd800&&u<=0xdfff)||
     (u=='?'&&*q!='?')||(s-q>=2&&u<128)||(s-q>=3&&u<2048)||(s-q==4&&u<65536))return false;
 }
 return true;
}
inline bool receive(){
 struct stat st{};int fd=Field::openFile(path,st);if(fd<0)return false;
 char data[8193]{};
 bool ok=st.st_size>=22&&st.st_size<=8192&&::read(fd,data,size_t(st.st_size))==st.st_size;
 close(fd);
 if(!ok||memchr(data,0,size_t(st.st_size))||!valid(data))return false;
 char*p=data,*id=strsep(&p,"\n"),*kind=strsep(&p,"\n");
 if(!p||!*p||!eq(ui.id,id)||(!eq(kind,"ERROR")&&
    (ui.phase==Running?!eq(kind,"DONE"):(!eq(kind,"RULE")&&!eq(kind,"READ")))))return false;
 ui.suggestions=0;
 char*tail=strstr(p,"\nnext\t");
 if(tail){
  *tail=0;tail+=6;tail[strcspn(tail,"\n")]=0;
  const Option allowed[]={Check,Fix,Explain,Retry};
  for(char*t=strsep(&tail,"\t");t&&ui.suggestions<2;t=strsep(&tail,"\t"))
    for(auto o:allowed)if(eq(t,verbs[o]))ui.next[ui.suggestions++]=o;
 }
 if(!*p||strchr(p,'\t'))return false;
 ui.rule=eq(kind,"RULE");ui.hasResult=true;
 if(!ui.rule){command("cancel");ui.id[0]=0;}
 copy(ui.wire,p);showResult();return true;
}
inline bool poll(Ms now){
 if(ui.phase==Off)return false;
 if(ui.view!=m.page||!eligible()){stop();return true;}
 if(ui.busy&&now>=ui.checkAt){
  ui.checkAt=now+130;
  if(receive())return true;
  if(now>=ui.until){
   bool accepted=ui.phase==Running;cancel();
   fallback(accepted?"Chưa xác nhận được kết quả. Kiểm tra lịch sử trước khi thử lại.":"Quá thời gian chờ. Đang dùng thông tin trên Pi.");
   return true;
  }
 }
 if(ui.shown<ui.chars&&now>=ui.since){
  int n=bound(int((now-ui.since)/36)*3,0,ui.chars);
  if(n!=ui.shown){ui.shown=n;return true;}
 }
 return false;
}
inline void choose(){
 Option o=ui.items[ui.focus];
 if(o==Diagnosis&&ui.hasResult){showText(Answer,ui.wire);return;}
 if(o==Read){
  cancel();char text[512]{};aids::read(text);showText(Answer,text);return;
 }
 if(o==Suggest){
  if(m.page!=TERMINAL||apps::busy||apps::ui.input<0){showText(Answer,"Chưa sẵn sàng. Hãy kiểm tra lại.");return;}
  cancel();ui.appVersion=apps::version;
  char text[410];snprintf(text,sizeof text,"Đề xuất lệnh kiểm tra trên Pi\n%s\nĐồng ý sẽ thay dòng nhập hiện tại. Bạn cần nhấn Chạy để thực thi.",terminal::suggestion());
  showText(CommandPreview,text);return;
 }
 if(o==Edit){cancel();showText(Preview,ui.pending.preview);return;}
 if(o==Undo){
  cancel();bool restored=ui.previous.undo();ui.canUndo=false;
  showText(Answer,restored?"Đã khôi phục giá trị trước khi sửa.":"Giá trị đã thay đổi. Pi giữ nguyên nội dung hiện tại.");return;
 }
 bool haveJob=o==Diagnosis&&ui.busy;
 showText(Waiting,"Pi đang đối chiếu dữ liệu trên màn hình.\nBạn có thể chạm AI để dừng.");
 if(!haveJob)request(o);
}
inline bool enabled(){
 return ui.phase==Choices||(ui.phase!=Waiting&&ui.phase!=Running&&ui.shown==ui.chars&&ui.at+1==pages());
}
inline void agree(){
 if(!enabled())return;
 if(ui.phase==Choices){choose();return;}
 if(ui.phase==CommandPreview){
  if(m.page!=TERMINAL||apps::busy||ui.appVersion!=apps::version||apps::ui.input<0){stop();return;}
  strcpy(apps::ui.edit,terminal::suggestion());stop();return;
 }
 if(ui.phase==Preview){
  if(!ui.pending.apply()){showText(Answer,"Màn hình đã thay đổi. Hãy xem lại giá trị hiện tại.");return;}
  ui.previous=ui.pending;ui.canUndo=true;
  showText(Changed,"Đã cập nhật trên Pi. Chọn Hoàn tác để trở lại giá trị cũ. Chọn Đồng ý để xem gợi ý tiếp.");return;
 }
 if(ui.phase==Answer&&ui.rule){
  if(!command("accept")){cancel();showText(Answer,"Chưa gửi được xác nhận. Hãy chẩn đoán lại.");return;}
  ui.rule=ui.hasResult=false;ui.busy=true;ui.checkAt=m.now;ui.until=m.now+12000;
  showText(Running,"Đang thử quy tắc trên các chỉ số đã đọc…");return;
 }
 choices(true);
}
enum Area { Nothing,Toggle,Exit,Accept,Prior,More,After,Body,Item0 };
inline int area(int x,int y){
 if(x<0||x>=W||y<0||y>=H)return Nothing;
 if(y<54&&x>=Header)return Toggle;
 if(ui.phase==Off||x<13||x>466)return Nothing;
 if(y>=261&&y<309)return x<201?Exit:x>=210&&enabled()?Accept:Nothing;
 if(ui.phase==Choices){
  if(y>=120&&y<256&&(y-120)%46<41&&(x<236||x>=244)){
   int i=(y-120)/46*2+(x>=244);
   if(i<ui.options)return Item0+i;
  }
 }else if(y>=211&&y<255){
  if(x<126&&ui.at)return Prior;
  if(x>=135&&x<345&&ui.phase!=Running)return More;
  if(x>=354&&ui.at+1<pages())return After;
 }else if(y>=60&&y<210)return Body;
 return Nothing;
}
inline void act(int a){
 if(a==Toggle){if(ui.phase==Off)start();else stop();return;}
 if(ui.phase==Off)return;
 if(a==Exit){
  if(ui.phase==Changed&&ui.canUndo){ui.items[0]=Undo;ui.focus=0;choose();}
  else stop();
 }else if(a==Accept)agree();
 else if(a==Body)ui.shown=ui.chars;
 else if(a==Prior&&ui.at){--ui.at;animate();}
 else if(a==After&&ui.at+1<pages()){if(ui.shown<ui.chars)ui.shown=ui.chars;else{++ui.at;animate();}}
 else if(a==More){if(ui.busy)cancel();choices(true);}
 else if(a>=Item0&&a<Item0+ui.options)ui.focus=a-Item0;
}
struct Contact {int a=Nothing,x=0,y=0,n=0,up=0;unsigned rev=0;};
static Contact hand;
inline bool handle(Touch&t,int state,int x,int y){
 if(!hand.n){
  if(t.samples&&state>0&&x>=Header&&y<54&&eligible()&&t.target!=VOLUME&&t.target!=BRIGHTNESS){
   t=Touch{};return true;
  }
  if(!eligible()||t.locked||t.samples|| (ui.phase==Off&&!(state>0&&x>=Header&&y<54))){
   if(eligible()&&!full()&&y<54&&x>=0&&x<Header)x=x*W/Header;
   return t.sample(state,x,y);
  }
  if(state<=0)return false;
  hand={area(x,y),x,y,1,0,revision};m.touched=m.now;return false;
 }
 if(state<0||hand.rev!=revision||!eligible()|| (ui.phase!=Off&&m.page!=ui.view)){
  t=Touch{};hand=Contact{};return true;
 }
 if(state==0){
  if(++hand.up<4)return false;
  int a=hand.n>=2?hand.a:Nothing;
  hand=Contact{};t=Touch{};t.locked=false;t.up=4;
  m.touched=m.now;act(a);return true;
 }
 if(hand.up>=2||area(x,y)!=hand.a||abs(hand.x-x)>24||abs(hand.y-y)>24)hand.a=Nothing;
 hand.up=0;m.touched=m.now;
 if(hand.n<3)++hand.n;
 return hand.n==2||hand.a==Nothing;
}
inline void typed(int x,int y,const char*lineText,int&remaining){
 if(remaining<=0)return;
 const char*p=lineText;
 while(*p&&remaining>0){rune(p);--remaining;}
 char part[160]{};memcpy(part,lineText,size_t(p-lineText));
 txt(x,y,4,part,white,-1,430);
 if(!remaining&&ui.shown<ui.chars&&tw(4,part)<423)box(x+tw(4,part)+2,y-8,2,17,cyan);
}
inline void draw(){
 if(!eligible())return;
 if(!full()){
  for(int y=0;y<54;y++){
   Color*r=pixels+y*W;
   for(int x=0;x<Header;x++){
    int a=x*W,ix=a/Header;r[x]=mix(r[ix],r[ix+1],(a%Header)*256/Header);
   }
  }
  box(Header,0,W-Header,54,bg);
 }
 if(hand.n>=2&&hand.a)press::start(hand.x,hand.y);else press::start();
 bool on=ui.phase!=Off;
 pill(419,5,54,44,"AI",on?white:bg,on?rgb(0x782d44):purple,6);
 if(on)card(460,11,8,8,2,red);
 if(!on){press::paint();return;}
 for(int k=54*W;k<W*H;k++)pixels[k]=mix(pixels[k],bg,170);
 card(6,55,468,262,17,rgb(0x29667a));card(7,56,466,260,16,bg);
 txt(23,75,5,ui.title,cyan,-1,213);
 const char*status=ui.phase==CommandPreview?"Xem trước lệnh":ui.phase==Running?"Đang thử quy tắc":ui.phase==Preview?"Xem trước khi sửa":
  ui.phase==Changed?"Đã cập nhật":ui.busy?"Đang phân tích…":ui.phase==Choices?
  (ui.hasResult?"Đã có kết quả":"Gợi ý tiếp theo"):ui.rule?"Quy tắc chờ duyệt":"Chỉ đọc";
 txt(457,75,4,status,ui.rule||ui.phase==Preview?gold:muted,1,218);
 int n=ui.shown;
 if(ui.phase==Choices){
  typed(24,101,ui.intro,n);
  for(int j=0;j<ui.options;++j){
   int x=14+(j%2)*230,y=120+j/2*46;bool sel=j==ui.focus;
   press::mark(x,y,222,41,10);
   outlineCard(x,y,222,41,10,sel?rgb(0x0c3947):panel,sel?cyan:edge);
   disc(x+16,y+20,6,sel?cyan:muted);disc(x+16,y+20,4,panel);if(sel)disc(x+16,y+20,2,cyan);
   txt(x+29,y+20,5,label(ui.items[j]),sel?cyan:white,-1,186);
  }
 }else{
  box(20,90,440,1,edge);
  for(int j=0;j<Rows&&ui.at*Rows+j<ui.lines;++j)typed(24,105+22*j,lines[ui.at*Rows+j],n);
  char counter[40];snprintf(counter,sizeof counter,"%d / %d",ui.at+1,pages());
  pill(14,211,112,43,"Trước",ui.at?white:muted,panel,4);
  pill(135,211,210,43,ui.phase==Running?"Đang xử lý…":"Gợi ý khác",blue,panel,5);
  char next[64];snprintf(next,sizeof next,"%s%s",ui.at+1<pages()?"Sau  ":"",counter);
  pill(354,211,112,43,next,ui.at+1<pages()?white:muted,panel,4);
 }
 pill(14,261,187,48,ui.phase==Changed?"Hoàn tác":"Hủy",white,rgb(0x263b53),6);
 const char*labelText=ui.phase==CommandPreview?"Đồng ý điền":ui.phase==Preview?"Đồng ý sửa":ui.phase==Answer&&ui.rule?"Đồng ý thử quy tắc":
      ui.phase==Answer||ui.phase==Changed?"Đồng ý · Gợi ý tiếp":"Đồng ý";
 pill(210,261,256,48,labelText,enabled()?bg:muted,enabled()?cyan:edge,6);
 press::paint();
}
}
