#pragma once
// UI only. Credentials and provider traffic belong to the separate AI service.
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
namespace aiui {
constexpr int MaxModels=256,MaxId=160,MaxLines=512,Rows=6;
enum Screen { Models,Confirm,Waiting,Result };
struct Catalog {
 char selected[MaxId+1]{};
 char ids[MaxModels][MaxId+1]{};
 int count=0;
 bool ready=false;
};
struct Snapshot {
 Catalog sets[1]{};
 int provider=0,nlines=0;
 char status[16]{},message[260]{},lines[MaxLines][160]{};
};
static Snapshot st;
static char buffer[131073];
static Screen screen=Models;
static View origin=MENU;
static int tab=0,page=0,offset=0;
static bool example=false,available=false;
static bool agreedReady=false;
static char agreedModel[MaxId+1]{};
static Ms nextCheck=0,deadline=0;
static char app[24]="system",level[9]="unknown",facts[161]="-",notice[180]{};
static const char* providers[]={"openai"};
static const char* providerNames[]={"GPT · OpenAI"};
static Field::Version version;
#ifdef PI3_AI_TEST
static const char*stateFile="/run/pi3ai/state";
static bool (*sendHook)(const char*)=nullptr;
#else
static constexpr const char*stateFile="/run/pi3ai/state";
#endif
static inline bool eq(const char*a,const char*b){return a&&b&&!strcmp(a,b);}
// Keep the same general text-model grammar as provider.allowed_model().
static inline bool allowedModel(const char*id){
 if(!id||strncmp(id,"gpt-",4))return false;
 const char*p=id+4;
 if(!strncmp(p,"4o",2))p+=2;
 else{
  if(*p<'1'||*p>'9')return false;
  if(p[1]>='0'&&p[1]<='9')p+=2;
  else if(*p>='4')++p;
  else return false;
  if(*p=='.'){
   size_t length=strspn(++p,"0123456789");
   if(length<1||length>2)return false;
   p+=length;
  }
 }
 const char*tags[]={"-mini","-nano","-pro","-astra","-sol","-luna"};
 for(auto tag:tags)if(!strncmp(p,tag,strlen(tag))){p+=strlen(tag);break;}
 return !*p||(strlen(p)==11&&!strncmp(p,"-20",3)&&p[5]=='-'&&p[8]=='-'&&
     strspn(p+3,"0123456789")==2&&strspn(p+6,"0123456789")==2&&strspn(p+9,"0123456789")==2);
}
static inline bool numericFacts(const char*p){
 if(!p||!*p||strlen(p)>=sizeof facts)return false;
 if(eq(p,"-"))return true;
 while(*p){
  size_t key=strspn(p,"abcdefghijklmnopqrstuvwxyz0123456789_");
  if(!key||p[key]!='=')return false;
  p+=key+1;if(*p=='-')++p;
  size_t digits=strspn(p,"0123456789");
  if(!digits||digits>9)return false;
  p+=digits;
  if(!*p)return true;
  if(*p++!=','||!*p)return false;
 }
 return false;
}
template<size_t N>static inline void copy(char(&dst)[N],const char*s){
 if(!s)s="";
 const char*t=s;
 while(*t){
  const char*prev=t;rune(t);
  if(size_t(t-s)>=N){t=prev;break;}
 }
 memcpy(dst,s,t-s);dst[t-s]=0;
}
static inline void context(const char*id,const char*status,const char*summary){
 if(!id||!*id||strlen(id)>=sizeof app||strspn(id,"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")!=strlen(id))return;
 copy(app,id);copy(level,eq(status,"ok")||eq(status,"warn")||eq(status,"error")?status:"unknown");
 copy(facts,numericFacts(summary)?summary:"-");
}
static inline const char* appName(){
 const char*labels[][2]={{"terminal","Terminal"},{"share","Thư mục mạng"},{"calendar","Lịch âm dương"},{"calc","Máy tính cầm tay"},{"home","Kết nối thiết bị"},{"system","Hệ thống"},{"network","Cáp LAN"},{"wifi","Wi-Fi"},{"wifi-test","Kiểm tra Wi-Fi"},{"ipscan","IP Scanner"},{"usbinfo","Thiết bị USB"},{"USBINFO","Thiết bị USB"},{"camera","Camera IP"},{"printer","Máy in"},{"attendance","Máy chấm công"},{"files","Quản lý tệp"},{"photo","Thư viện ảnh"},{"import","Tải tệp lên"},{"pc","Máy tính"},{"display","Màn hình"},{"audio","Âm thanh"},{"settings","Cài đặt"},{"speed","Tốc độ màn hình"},{"networks","Mạng Wi-Fi"},{"saved","Wi-Fi đã lưu"}};
 for(auto&v:labels)if(eq(app,v[0]))return v[1];
 return "Raspberry Pi";
}
static inline const char* statusName(){
 return eq(level,"ok")?"Bình thường":eq(level,"error")?"Có lỗi":eq(level,"warn")?"Cần kiểm tra":"Chưa rõ";
}
static inline void wrap(const char*s){
 while(*s&&st.nlines<MaxLines){
  while(*s==' ')++s;
  if(!*s)break;
  int w=0;const char*p=s,*cut=nullptr;
  while(*p){
   const char*old=p;int adv=glyph(4,rune(p)).adv;
   if(w+adv>434||p-s>=159){p=old;break;}
   w+=adv;if(*old==' ')cut=old;
  }
  if(*p&&cut&&cut!=s)p=cut;
  if(p==s)break;
  char*out=st.lines[st.nlines++];memcpy(out,s,p-s);out[p-s]=0;s=p;
 }
}
static inline int modelIndex(const Catalog&c){
 for(int i=0;i<c.count;i++)if(eq(c.ids[i],c.selected))return i;
 return -1;
}
static inline bool parse(char*data){
 st=Snapshot{};
 bool seen=false;
 char*line=nullptr;
 while((line=strsep(&data,"\n"))!=nullptr){
  if(!*line)continue;
  char*k=strsep(&line,"\t");if(!line)continue;
  line[strcspn(line,"\r")]=0;
  if(eq(k,"status")){copy(st.status,line);seen=true;continue;}
  if(eq(k,"message")){copy(st.message,line);continue;}
  if(eq(k,"answer")){wrap(line);continue;}
  char*provider=strsep(&line,"\t");
  int n=eq(provider,"openai")?0:-1;
  if(n<0)continue;
  if(eq(k,"provider")){st.provider=n;continue;}
  if(!line)continue;
  Catalog&c=st.sets[n];
  if(eq(k,"ready"))c.ready=eq(line,"1");
  else if(allowedModel(line)){
   if(eq(k,"selected"))copy(c.selected,line);
   else if(eq(k,"model")&&c.count<MaxModels)copy(c.ids[c.count++],line);
  }
 }
 return seen;
}
static inline bool confirmationValid(){
 if(screen!=Confirm)return false;
 if(available&&st.sets[0].ready==agreedReady&&eq(st.sets[0].selected,agreedModel)&&
    !eq(st.status,"busy")&&!eq(st.status,"loading"))return true;
 screen=Models;copy(notice,"Cấu hình đã đổi. Hãy xác nhận lại.");return false;
}
static inline bool load(){
 if(illustrationOnly||entry.diagnostic||example)return false;
 struct stat s{};int fd=Field::openFile(stateFile,s);
 bool valid=fd>=0&&s.st_size>0&&s.st_size<off_t(sizeof buffer);
#ifndef PI3_AI_TEST
 struct stat dir{};
 valid=valid&&!lstat("/run/pi3ai",&dir)&&S_ISDIR(dir.st_mode)&&dir.st_uid==s.st_uid&&!(dir.st_mode&0022);
#endif
 if(valid&&available&&version.same(s)){::close(fd);return false;}
 size_t used=0;
 if(valid)while(used<size_t(s.st_size)){
  ssize_t n=read(fd,buffer+used,size_t(s.st_size)-used);
  if(n<=0){valid=false;break;}
  used+=size_t(n);
 }
 if(fd>=0)::close(fd);
 buffer[used]=0;
 const bool old=available;
 available=valid&&!memchr(buffer,0,used)&&parse(buffer);
 if(!available){
  if(!old)return false;
  st=Snapshot{};screen=Models;copy(notice,"Dịch vụ AI chưa sẵn sàng");return true;
 }
 version.set(s);notice[0]=0;
 if(screen==Confirm)confirmationValid();
 if(!old||tab!=st.provider){tab=st.provider;page=0;}
 page=bound(page,0,(st.sets[tab].count?st.sets[tab].count-1:0)/3);
 if(screen==Waiting&&(eq(st.status,"done")||eq(st.status,"error"))){
  screen=Result;offset=0;deadline=0;
 }
 return true;
}
static inline void close(){
 example=available=false;screen=Models;tab=page=offset=0;
 nextCheck=deadline=0;notice[0]=0;agreedModel[0]=0;agreedReady=false;st=Snapshot{};
}
static inline void open(View from){
 close();origin=from==EXTRAS?EXTRAS:from==UTILITIES?UTILITIES:MENU;
 load();page=bound(modelIndex(st.sets[tab]),0,MaxModels-1)/3;
 if(eq(st.status,"busy")){screen=Waiting;deadline=m.now+125000;}
}
static inline bool poll(Ms now){
 if(example||illustrationOnly||entry.diagnostic||now<nextCheck)return false;
 nextCheck=now+350;
 bool changed=load();
 if(screen==Waiting&&deadline&&now>=deadline){
  screen=Models;copy(notice,"Đã hết thời gian chờ phản hồi");changed=true;deadline=0;
 }
 return changed;
}
static inline bool send(const char*verb,const char*model=nullptr){
 if(example||illustrationOnly||entry.diagnostic)return false;
 char msg[400];
 int n=snprintf(msg,sizeof msg,"%s\t%s",verb,providers[tab]);
 if(model)n+=snprintf(msg+n,sizeof msg-n,"\t%s",*model?model:"-");
 if(eq(verb,"diagnose"))n+=snprintf(msg+n,sizeof msg-n,"\t%s\t%s\t%s",app,level,facts);
 bool ok=n>0&&size_t(n)<sizeof msg;
#ifdef PI3_AI_TEST
 ok=ok&&sendHook&&sendHook(msg);
#else
 ok=ok&&field.live&&packetTo("/run/pi3ai/control.sock",msg);
#endif
 copy(notice,ok?"Đang cập nhật…":"Chưa kết nối dịch vụ AI");nextCheck=0;
 return ok;
}
static inline bool online(){return st.sets[tab].ready&&*st.sets[tab].selected;}
static inline int pages(){return (st.sets[tab].count+2)/3;}
static inline int resultPages(){return st.nlines?(st.nlines+Rows-1)/Rows:1;}
static inline void tap(int x,int y){
 if(y<54&&x>=405){m.set(HOME);return;}
 if(y<54&&x<123){
  if(screen!=Models)screen=Models;else m.set(origin);
  return;
 }
 if(screen==Waiting)return;
 if(screen==Result){
  if(y>=264&&y<313){
   if(x>=10&&x<130&&offset>0)--offset;
   if(x>=350&&x<470&&offset+1<resultPages())++offset;
   if(x>=140&&x<340)screen=Models;
  }
  return;
 }
 if(screen==Confirm){
  if(y>=264&&y<313){
   if(x>=10&&x<190)screen=Models;
   if(x>=200&&x<470){
    load();
    if(!confirmationValid())return;
    if(send("diagnose",online()?st.sets[tab].selected:"-")){screen=Waiting;deadline=m.now+125000;offset=0;}
    else screen=Models;
   }
  }
  return;
 }
 if(y>=60&&y<102){
  if(x>=168&&x<328){
   if(send("select","-")){st.sets[0].selected[0]=0;page=0;}
  }else if(x>=336&&x<470)send("refresh");
  return;
 }
 if(y>=109&&y<232&&x>=10&&x<470&&(y-109)%41<39){
  int i=page*3+(y-109)/41;
  auto&c=st.sets[tab];
  if(i<c.count&&send("select",c.ids[i]))copy(c.selected,c.ids[i]);
  return;
 }
 if(y>=264&&y<313){
  if(x>=10&&x<108&&page>0)--page;
  if(x>=116&&x<214&&page+1<pages())++page;
  if(x>=222&&x<470){
   if(eq(st.status,"busy")){screen=Waiting;deadline=m.now+125000;}
   else if(eq(st.status,"loading"))copy(notice,"Đang tải danh sách, vui lòng chờ.");
   else if(available){
    agreedReady=st.sets[0].ready;copy(agreedModel,st.sets[0].selected);screen=Confirm;
   }
   else copy(notice,"Dịch vụ AI chưa sẵn sàng trên Pi");
  }
 }
}
static inline void draw(){
 const auto&c=st.sets[tab];
 char line[260];
 back(example?"AI Core · Minh họa":"AI Core");
 if(screen==Models){
  txt(84,81,5,"GPT · OpenAI",online()?cyan:white,0,148);
  pill(168,60,160,42,"Ngoại tuyến",online()?white:bg,online()?panel:cyan,5);
  pill(336,60,134,42,"Làm mới",blue,panel,5);
  if(!c.count){
   txt(240,147,6,available?"Chưa có danh sách mô hình":"Chưa kết nối dịch vụ AI",gold);
   txt(240,185,4,available?"Cấu hình trên Pi rồi chọn Làm mới.":"Kiểm tra dịch vụ AI Core trên Pi.",muted);
  }
  for(int r=0;r<3;r++){
   int i=page*3+r,y=109+41*r;if(i>=c.count)break;
   bool chosen=eq(c.selected,c.ids[i]);
   press::mark(10,y,460,39,10);outlineCard(10,y,460,39,10,chosen?rgb(0x103746):panel,chosen?cyan:edge);
   disc(31,y+19,8,chosen?cyan:muted);disc(31,y+19,6,panel);if(chosen)disc(31,y+19,4,cyan);
   txt(51,y+19,5,c.ids[i],chosen?cyan:white,-1,402);
  }
  const char*status=*notice?notice:eq(st.status,"loading")?"Đang tải danh sách…":eq(st.status,"error")&&*st.message?st.message:!available?"Không có dịch vụ":!c.ready?"Chẩn đoán ngoại tuyến":!*c.selected?"Chọn mô hình hoặc dùng ngoại tuyến":c.selected;
  txt(13,247,3,status,*notice||!online()?gold:cyan,-1,345);
  snprintf(line,sizeof line,"%d / %d",pages()?page+1:0,pages());txt(463,247,4,line,muted,1,98);
  pill(10,264,98,49,"Trước",page?white:muted,panel,4);
  pill(116,264,98,49,"Sau",page+1<pages()?white:muted,panel,4);
  pill(222,264,248,49,"Chẩn đoán",bg,cyan,5);return;
 }
 if(screen==Confirm){
  txt(15,76,5,"Chẩn đoán",white,-1);txt(464,76,5,appName(),cyan,1,289);
  box(14,97,452,1,edge);
  txt(15,116,4,"Trạng thái",muted,-1);txt(464,116,5,statusName(),gold,1);
  txt(15,149,4,online()?providerNames[tab]:"Xử lý",muted,-1);
  txt(464,149,5,online()?c.selected:"Ngoại tuyến trên Pi",white,1,332);
  card(10,174,460,79,11,panel);
  txt(240,196,4,online()?"Gửi tên công cụ, trạng thái và chỉ số kỹ thuật.":"Dùng quy tắc có sẵn trên Pi.",white,0,438);
  txt(240,229,5,online()?"Nhà cung cấp có thể tính phí.":"Không gửi dữ liệu ra ngoài.",online()?gold:cyan);
  pill(10,264,180,49,"Hủy",white,panel,5);pill(200,264,270,49,online()?"Đồng ý gửi":"Chẩn đoán trên Pi",bg,cyan,5);return;
 }
 if(screen==Waiting){
  for(int i=0;i<3;i++)disc(216+i*24,120,6,i==1?cyan:blue);
  txt(240,167,6,"Đang chẩn đoán…",white);txt(240,203,4,appName(),cyan);
  txt(240,268,4,"Chỉ đọc thông tin, không tự sửa thiết bị.",muted);return;
 }
 txt(15,77,5,eq(st.status,"error")?"Không thể chẩn đoán":"Gợi ý · Chỉ đọc",eq(st.status,"error")?gold:cyan,-1,335);
 snprintf(line,sizeof line,"%d / %d",offset+1,resultPages());txt(464,77,4,line,muted,1);
 card(10,97,460,157,11,panel);
 if(!st.nlines)txt(240,175,4,*st.message?st.message:"Chưa có kết quả.",gold,0,438);
 for(int j=0;j<Rows&&offset*Rows+j<st.nlines;j++)txt(22,114+24*j,4,st.lines[offset*Rows+j],white,-1,434);
 pill(10,264,120,49,"Trước",offset?white:muted,panel,5);pill(140,264,200,49,"Chọn mô hình",bg,cyan,5);
 pill(350,264,120,49,"Sau",offset+1<resultPages()?white:muted,panel,5);
}
static inline void demo(int index){
 close();example=available=true;
 context("network","warn","link_up=1,ipv4=0");
 tab=0;page=index==1?1:0;
 const char*names[]={"gpt-4.1-mini","gpt-4.1","gpt-4o-mini","gpt-4o","gpt-4.1-nano","gpt-5-mini"};
 for(int i=0;i<6;i++)copy(st.sets[0].ids[i],names[i]);
 st.sets[0].count=6;
 for(auto&c:st.sets){c.ready=true;copy(c.selected,c.ids[0]);}
 if(index==2)st.sets[0].selected[0]=0;
 if(index==3)screen=Confirm;
 if(index==6)st.sets[0]=Catalog{};
 if(index==7)screen=Waiting;
 if(index==4||index==5){
  screen=Result;offset=index-4;
  wrap("Cáp LAN đã kết nối nhưng Pi chưa có IPv4.");
  wrap("1. Kiểm tra đèn báo trên cổng mạng.");
  wrap("2. Xác nhận router đang cấp IP qua DHCP.");
  wrap("3. Cắm lại cáp và chờ Pi nhận địa chỉ.");
  wrap("Nếu vẫn chưa có IP, xem thêm ở trang sau.");
  wrap("Đây là gợi ý minh họa.");
  wrap("4. Mở Cáp LAN để kiểm tra lại IPv4.");
  wrap("Nếu mạng dùng IP tĩnh, hãy hỏi người");
  wrap("quản trị về cấu hình phù hợp cho Pi.");
  wrap("Chưa có cài đặt nào bị thay đổi.");
 }
}
}
