#pragma once
#include <pwd.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <linux/input.h>
#undef KEY_FIRST
#undef KEY_LAST
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <sys/resource.h>
#include "apps-source.h"
namespace apps {
inline bool app(View v){return v==SHARE||v==TERMINAL;}
struct Row {char type[9]{},label[500]{},action[120]{};};
struct Screen {
 Row rows[6]{};
 int count=0,input=-1,cmd=0,rc=-1,issue=0,timeout=0,failed=0;
 char edit[251]{};
 bool parse(char*data){
  *this=Screen{};
  char*head=strsep(&data,"\n");
  if(!head||sscanf(head,"H %d %d %d %d %d",&cmd,&rc,&issue,&timeout,&failed)!=5||
     cmd<0||cmd>11||rc< -1||rc>255||issue<0||issue>7||(timeout&~1)||(failed&~1))return false;
  while(data){
   if(count>=6)return false;
   char*label=strsep(&data,"\n"),*t=strsep(&label,"\t"),*a=strsep(&label,"\t");
   Row&r=rows[count];
   if(!label||!t||!a||strlen(t)>=sizeof r.type||strlen(a)>=sizeof r.action||strlen(label)>=sizeof r.label||
      strspn(a,"0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_-|")!=strlen(a))return false;
   strcpy(r.type,t);strcpy(r.action,a);strcpy(r.label,label);
   if(!strcmp(t,"input")||!strcmp(t,"secret")){
    if(input>=0||strlen(label)>250)return false;
    for(auto q=label;*q;q++)if(*q<32||*q>126)return false;
    input=count;strcpy(edit,label);
   }else if(strcmp(t,"text")&&strcmp(t,"button")&&strcmp(t,"pair")&&strcmp(t,"triple"))return false;
   ++count;
  }
  return count>0;
 }
};
static View from=MENU;
static Screen ui;
static int sock=-1,child=-1;
static bool busy=false,publish=false,pad=false,caps=false;
static int layout=0;
static int confirm=0;
static Ms limit=0;
static unsigned version=0;
struct Reap {int pid=0;Ms until=0;};
[[maybe_unused]] static Reap waiting[6]{};
inline void reap(){
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
 for(auto&q:waiting)if(q.pid>0){
  int result=waitpid(q.pid,nullptr,WNOHANG);
  if(result==q.pid||(result<0&&errno==ECHILD))q={};
  else if(m.now>=q.until){kill(-q.pid,SIGKILL);kill(q.pid,SIGKILL);}
 }
#endif
}
inline void leave(){
 if(sock>=0)::close(sock);
 sock=-1;
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
 if(child>0){
  kill(-child,publish?SIGTERM:SIGKILL);
  int rc=waitpid(child,nullptr,WNOHANG);
  if(rc==0||(rc==-1&&errno==EINTR)){
   for(auto&q:waiting)if(q.pid==0){q={child,m.now+(publish?3000u:50u)};break;}
  }
 }
#endif
 child=-1;busy=publish=pad=caps=false;layout=0;confirm=0;ui=Screen{};++version;
}
inline void fail(const char*msg){
 leave();ui.failed=1;ui.count=2;
 strcpy(ui.rows[0].type,"text");snprintf(ui.rows[0].label,500,"%s",msg);
 strcpy(ui.rows[1].type,"button");strcpy(ui.rows[1].action,"restart");strcpy(ui.rows[1].label,"Mở lại");
}
inline bool spawn(int mode){
#if defined(PI3UI_FAKE_SPI) || defined(PI3_FIELD_TEST)
 (void)mode;return false;
#else
 if(!field.allowed()||!app(m.page)||(mode&&m.page!=SHARE))return false;
 bool slot=false;for(auto&q:waiting)if(!q.pid)slot=true;
 if(!slot)return false;
 const char*code=mode?publishCode:m.page==TERMINAL?terminalCode:shareCode;
 const char*user=m.page==SHARE?"pi3media":"nobody";
 auto*account=getpwnam(user);
 if(!account||!account->pw_uid||!account->pw_gid)return false;
 int ends[2];if(socketpair(AF_UNIX,SOCK_SEQPACKET|SOCK_CLOEXEC,0,ends))return false;
 int parent=getpid();int pid=fork();
 if(!pid){
  if(setpgid(0,0)||chdir("/")||prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0))_exit(126);
  int fd=::open("/dev/null",O_RDWR|O_CLOEXEC);
  if(fd<0||dup2(fd,1)<0||dup2(fd,2)<0||dup2(ends[1],0)<0)_exit(126);
  struct rlimit core={0,0};if(setrlimit(RLIMIT_CORE,&core))_exit(126);
#ifdef SYS_close_range
  if(syscall(SYS_close_range,3u,~0u,0u)<0)
#endif
  {long maxfd=sysconf(_SC_OPEN_MAX);for(long i=3;i<maxfd;i++)::close(int(i));}
  if(!mode&&geteuid()==0&&(setgroups(0,nullptr)||setgid(account->pw_gid)||setuid(account->pw_uid)))_exit(126);
  if((!mode&&geteuid()!=account->pw_uid)||(mode&&geteuid()!=0))_exit(126);
  if(prctl(PR_SET_PDEATHSIG,SIGTERM)||getppid()!=parent)_exit(126);
  char lc[]="LC_ALL=C.UTF-8",path[]="PATH=/usr/bin:/usr/sbin:/bin:/sbin",home[]="HOME=/nonexistent";
  char*env[]={lc,path,home,nullptr};
  execle("/usr/bin/python3","python3","-I","-B","-c",code,mode==2?"usb":"pi",(char*)nullptr,env);
  _exit(127);
 }
 ::close(ends[1]);
 if(pid<0){::close(ends[0]);return false;}
 setpgid(pid,pid);child=pid;sock=ends[0];publish=mode!=0;return true;
#endif
}
inline void submit(const char*op){
 if(busy||sock<0||!*op||publish)return;
 char pkt[300];int n=snprintf(pkt,sizeof pkt,"%s\t%s",op,ui.edit);
 if(n<=0||n>=int(sizeof pkt)||send(sock,pkt,n,MSG_DONTWAIT|MSG_NOSIGNAL)!=n){fail("Không gửi được thao tác.");return;}
 pad=false;busy=true;limit=m.now+(m.page==SHARE?900000u:25000u);
 ui=Screen{};++version;
}
inline void start(View origin){
 leave();from=origin;
 if(!spawn(0)){fail("Không mở được ứng dụng.");return;}
 submit("open");
}
inline bool poll(Ms now){
 if(sock<0)return false;
 if(busy&&now>=limit){fail("Hết thời gian chờ. Kiểm tra lại kết quả.");return true;}
 char data[7600];
 ssize_t n=recv(sock,data,sizeof(data)-1,MSG_DONTWAIT|MSG_TRUNC);
 if(n<0&&(errno==EINTR||errno==EAGAIN||errno==EWOULDBLOCK))return false;
 if(n<=0||size_t(n)>=sizeof data||memchr(data,0,n)){fail(publish?"Phiên chia sẻ đã kết thúc.":"Phiên ứng dụng đã dừng.");return true;}
 data[n]=0;
 if(!ui.parse(data)){fail("Phản hồi chưa hợp lệ.");return true;}
 busy=false;++version;return true;
}
inline int width(const Row&r){return !strcmp(r.type,"pair")?2:!strcmp(r.type,"triple")?3:1;}
inline const char*part(char*s,int i){
 char*q=nullptr;for(int j=0;j<=i;j++)q=strsep(&s,"|");
 return q?q:"";
}
inline void tap(int x,int y){
 if(pad&&ui.input>=0){
  if(y<54){if(x>=405)m.set(HOME);else if(x<123){pad=false;}return;}
  int k=keyAt(x,y);if(k<0)return;
  if(k==32){pad=false;return;}
  if(k==20){caps=!caps&&!layout;layout=0;return;}
  if(k==29||k==30){layout=layout==k-28?0:k-28;caps=false;return;}
  size_t n=strlen(ui.edit);
  if(k==28){if(n)ui.edit[n-1]=0;return;}
  if(n>=250)return;
  char c=k==31?' ':keyRows[layout][k<10?0:k<20?1:2][k<20?k%10:k-21];
  ui.edit[n]=caps&&c>='a'&&c<='z'?char(c-'a'+'A'):c;ui.edit[n+1]=0;return;
 }
 if(y<54){if(x<123)m.set(from);else if(x>=405)m.set(HOME);return;}
 if(confirm){
  if(y<247||y>=307)return;
  if(x<221)confirm=0;
  else if(x>239){
   int mode=confirm;leave();
   if(!spawn(mode))fail("Không khởi động được SMB.");
   else{busy=true;limit=m.now+18000;}
  }
  return;
 }
 if(busy){if(y>=244&&y<309)fail("Đã dừng. Kiểm tra lại thao tác dở dang.");return;}
 if(y<58||x<9||x>=471)return;
 int i=(y-58)/43;if(i>=ui.count||(y-58)%43>=40)return;
 auto&r=ui.rows[i];
 if(i==ui.input){pad=true;layout=0;caps=false;return;}
 if(!strcmp(r.type,"text"))return;
 char tmp[120];strcpy(tmp,r.action);
 const char*op=part(tmp,(x-9)*width(r)/462);
 if(!strcmp(op,"restart")||!strcmp(op,"stopshare")){start(from);return;}
 if(m.page==SHARE&&!publish&&(!strcmp(op,"publishpi")||!strcmp(op,"publishusb"))){confirm=!strcmp(op,"publishpi")?1:2;return;}
 submit(op);
}
inline bool key(unsigned k,char ch,bool ctrl){
 if(confirm||publish)return false;
 if(k==KEY_ESC&&pad){pad=false;return true;}
 if(k==KEY_ESC){if(busy)fail("Đã dừng. Kiểm tra lại thao tác dở dang.");else m.set(from);return true;}
 if(ctrl&&k==KEY_C&&busy){fail("Đã dừng phiên lệnh.");return true;}
 if(busy||ui.input<0)return false;
 char*s=ui.edit;int n=int(strlen(s));
 if(ctrl&&k==KEY_U)*s=0;
 else if(ctrl)return false;
 else if(k==KEY_ENTER||k==KEY_KPENTER){submit(ui.rows[ui.input].action);return true;}
 else if(k==KEY_BACKSPACE&&n)s[n-1]=0;
 else if(k==KEY_DELETE)*s=0;
 else if(ch>=32&&ch<127&&n<250){s[n]=ch;s[n+1]=0;}
 else return false;
 return true;
}
inline const char*title(){
 return m.page==TERMINAL?"Terminal":m.page==SHARE?"Thư mục mạng":
        m.page==CALENDAR?"Lịch âm dương":"Máy tính cầm tay";
}
inline void draw(){
 back(title());
 if(pad&&ui.input>=0){
  char mask[251]{};const char*value=ui.edit;
  if(!strcmp(ui.rows[ui.input].type,"secret")){memset(mask,'*',strlen(value));value=mask;}
  while(*value&&tw(5,value)>434)++value;
  card(7,55,466,40,8,panel);txt(18,75,5,value,white,-1,437);box(20+tw(5,value),64,2,22,cyan);
  int old=entry.layout;bool oldCaps=entry.caps;
  entry.layout=layout;entry.caps=caps;
  for(int i=0;i<32;i++){auto r=keyBox(i);press::mark(r.x,r.y,r.w,r.h,8);keyDraw(i);}
  entry.layout=old;entry.caps=oldCaps;
  auto ok=keyBox(32);pill(ok.x,ok.y,ok.w,ok.h,"Xong",bg,cyan,6);return;
 }
 if(confirm){
  txt(240,96,6,confirm==1?"Chia sẻ thư mục chung?":"Chia sẻ toàn bộ USB?",gold);
  txt(240,145,4,"Chỉ đọc · Mạng nội bộ · Tối đa 10 phút",white);
  txt(240,185,4,"Chỉ bật trên mạng bạn tin cậy.",muted);
  pill(10,247,210,60,"Hủy",white,panel,6);pill(240,247,230,60,"Đồng ý bật",bg,cyan,6);return;
 }
 if(busy){
  txt(240,133,6,"Đang xử lý…",cyan);
  txt(240,178,4,"Bạn có thể dừng tác vụ này.",muted);
  pill(10,244,460,60,"Dừng",white,panel,6);return;
 }
 for(int i=0;i<ui.count;i++){
  const Row&r=ui.rows[i];int y=58+43*i;
  if(i==ui.input){
   outlineCard(9,y,462,40,9,rgb(0x102238),cyan);
   char mask[251]{};const char*s=ui.edit;
   if(!strcmp(r.type,"secret")){memset(mask,'*',strlen(s));s=mask;}
   while(*s&&tw(4,s)>418)++s;
   if(!*s)txt(23,y+20,4,m.page==TERMINAL?"Nhập lệnh":"Chạm để nhập",muted,-1);
   else txt(23,y+20,4,s,white,-1,422);
   box(22+tw(4,s),y+10,2,20,cyan);
  }else if(!strcmp(r.type,"text")){
   if(m.page==TERMINAL)box(9,y,462,40,rgb(0x0c1625));
   int sz=4;while(sz>0&&tw(sz,r.label)>440)--sz;
   brief(16,y+20,sz,r.label,ui.failed?gold:white,445);
  }else{
   int n=width(r);
   for(int j=0;j<n;j++){
    char label[500];strcpy(label,r.label);const char*s=part(label,j);
    int x=9+j*462/n,w=462/n-(n>1?4:0);
    int sz=5;while(sz>1&&tw(sz,s)>w-18)--sz;
    pill(x,y,w,40,"",cyan,panel,4);brief(x+9,y+20,sz,s,cyan,w-18);
   }
  }
 }
}
}
namespace terminal {
inline bool key(unsigned k,char ch,bool ctrl){return apps::key(k,ch,ctrl);}
inline const char*suggestion(){
 auto&u=apps::ui;
 if(u.issue==3||u.issue==4||u.issue==7)return u.cmd==4?"lsblk":"df -h /";
 if(u.issue==6)return u.cmd==5?"ip route":"ip -br addr";
 if(u.issue==1)return "id";
 if(u.issue==2)return "uname -a";
 if(u.issue==5)return "uptime";
 const char*steps[]={"uptime","systemctl --failed --no-pager","free -h","df -h /","lsblk","ip route",
                     "ip -br addr","lsblk","uptime","uptime","df -h /","uptime"};
 return steps[bound(u.cmd,0,11)];
}
inline void read(char(&text)[512]){
 auto&u=apps::ui;
 const char*hint[]={"Chưa nhận ra lỗi cụ thể.","Quyền truy cập bị từ chối.","Thiếu lệnh hoặc đường dẫn.",
 "Ổ đĩa thiếu chỗ trống.","Hệ thống tệp chỉ đọc.","Lệnh bị ngắt hoặc hết giờ.","Mạng hoặc phân giải tên gặp lỗi.","Lỗi vào ra."};
 if(apps::busy)strcpy(text,"Đang xử lý lệnh. Hãy chờ kết quả hoặc nhấn Dừng.");
 else if(u.rc<0)strcpy(text,"Chọn Lệnh mẫu hoặc nhập lệnh trên bàn phím. Pi chỉ gửi mã chẩn đoán đến GPT.");
 else snprintf(text,sizeof text,"Mã kết thúc %d. %s\nCó thể kiểm tra thêm bằng %s.",u.rc,
  !u.issue&&!u.rc?"Lệnh đã hoàn tất.":hint[bound(u.issue,0,7)],suggestion());
}
}
