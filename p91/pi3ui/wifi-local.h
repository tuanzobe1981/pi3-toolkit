#pragma once
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/resource.h>
#include <errno.h>

static void clearSensitive(void*obj,size_t n){
 volatile unsigned char*p=(volatile unsigned char*)obj;
 while(n--)*p++=0;
}
struct WifiEntry {
 char names[48][33]{},ssid[33]{},field[65]{};
 unsigned length=0;
 int count=0,page=0,layout=0;
 bool caps=false,naming=false,scanPending=false,scanError=false,submitted=false;
 Ms revealUntil=0,holdAt=0,scanUntil=0,replyUntil=0;
 ino_t generation=0;timespec generationTime{};
 const char *warning=nullptr;
 const char *root="/run/pi3ui-wifi";
 bool diagnostic=false;
 bool enabled=false; // true only in hardware event loop or explicit mock tests
 bool path(char*out,size_t n,const char*file)const{
  int k=snprintf(out,n,"%s/%s",root,file);return k>0&&size_t(k)<n;
 }
 bool sendData(const char*data,size_t n)const{
  if(!enabled||diagnostic)return false;
#ifdef PI3UI_TEST_KEYS
  extern bool mockPacket(const char*,size_t);
  return mockPacket(data,n);
#else
  sockaddr_un a{};a.sun_family=AF_UNIX;
  if(!path(a.sun_path,sizeof a.sun_path,"local.sock"))return false;
  struct stat st{};
  if(lstat(a.sun_path,&st)||!S_ISSOCK(st.st_mode)||st.st_uid!=geteuid()||(st.st_mode&0077))return false;
  int fd=socket(AF_UNIX,SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);if(fd<0)return false;
  auto sent=sendto(fd,data,n,MSG_DONTWAIT|MSG_NOSIGNAL,(sockaddr*)&a,sizeof a);
  close(fd);return sent==(ssize_t)n;
#endif
 }
 bool command(const char*cmd)const{return sendData(cmd,strlen(cmd));}
 void clean(){
  clearSensitive(field,sizeof field);
  length=0;layout=0;caps=false;revealUntil=0;warning=nullptr;
 }
 void leave(){
  clean();clearSensitive(ssid,sizeof ssid);clearSensitive(names,sizeof names);
  count=page=0;naming=scanPending=scanError=false;holdAt=0;
  command("release");
 }
 void hold(Ms now){
  if(now>=holdAt){command("hold");holdAt=now+12000;}
 }
 void scan(Ms now){
  page=count=0;scanError=false;warning=nullptr;holdAt=0;hold(now);
  char file[160];struct stat s{};
  generation=path(file,sizeof file,"networks")&&!lstat(file,&s)?s.st_ino:0;
  generationTime=s.st_ctim;
  scanPending=command("scan");scanUntil=now+20000;
  scanError=!scanPending;
 }
 bool readScan(Ms now){
  if(!scanPending)return false;
  if(now>=scanUntil){scanPending=false;scanError=true;return true;}
  char file[160];struct stat s{};
  if(!path(file,sizeof file,"networks")||lstat(file,&s)||!S_ISREG(s.st_mode)||s.st_uid!=geteuid()||s.st_size>2500||
     (s.st_ino==generation&&s.st_ctim.tv_sec==generationTime.tv_sec&&s.st_ctim.tv_nsec==generationTime.tv_nsec))return false;
  FILE*f=fopen(file,"r");if(!f)return false;
  char line[100]={};
  if(!fgets(line,sizeof line,f)||!strncmp(line,"scanning",8)){
   fclose(f);generation=0;return false;
  }
  scanError=strncmp(line,"ready",5)!=0;
  count=0;
  while(!scanError&&count<48&&fgets(line,sizeof line,f)){
   size_t n=strcspn(line,"\r\n");if(!n||n>32)continue;
   bool ok=true;for(unsigned k=0;k<n;k++)if((unsigned char)line[k]<32||line[k]==127)ok=false;
   if(!ok)continue;
   memcpy(names[count],line,n);names[count++][n]=0;
  }
  fclose(f);scanPending=false;return true;
 }
 int pages()const{return count?(count+2)/3:1;}
 void choose(const char*name){
  clean();naming=name==nullptr;
  if(name){size_t n=strnlen(name,32);memcpy(ssid,name,n);ssid[n]=0;}else ssid[0]=0;
 }
 void append(char ch){
  if(ch<32||ch>126)return;
  if(length>=(naming?32u:64u)){warning=naming?"Tối đa 32 byte":"Tối đa 64 ký tự";return;}
  field[length++]=ch;field[length]=0;warning=nullptr;caps=false;
 }
 void erase(){
  if(length)field[--length]=0;
  warning=nullptr;
 }
 bool valid()const{
  if(naming)return length>0&&length<=32;
  if(length>=8&&length<=63)return true;
  if(length!=64)return false;
  for(unsigned i=0;i<length;++i){
   char c=field[i];
   if(!(('0'<=c&&c<='9')||('a'<=c&&c<='f')||('A'<=c&&c<='F')))return false;
  }
  return true;
 }
 bool submit(Ms now){
  if(naming||!*ssid||(length&&!valid()))return false;
  char data[110]{};const char*prefix=length?"join\n":"open\n";
  size_t n=strlen(prefix),len=strlen(ssid);
  memcpy(data,prefix,n);memcpy(data+n,ssid,len);n+=len;
  if(length){data[n++]='\n';memcpy(data+n,field,length);n+=length;}
  bool ok=sendData(data,n);clearSensitive(data,sizeof data);clean();
  submitted=ok;replyUntil=now+8000;
  return ok;
 }
};
static WifiEntry entry;
static bool inLocal(View v){return v==NETLIST||v==KEYPAD||v==VERIFY_WIFI||v==SAVED;}
// Use the same geometry to draw each key and map touches.
struct KeyRect{
 int x,y,w,h;
 bool contains(int px,int py)const{return px>=x&&px<x+w&&py>=y&&py<y+h;}
};
static KeyRect keyBox(int n){
 if(n<20)return {6+47*(n%10),102+53*(n/10),45,49};
 if(n==20)return {6,208,61,49};
 if(n<28)return {70+48*(n-21),208,46,49};
 if(n==28)return {407,208,67,49};
 constexpr int x[]={6,84,164,310,477};
 int k=n-29;return {x[k],261,x[k+1]-x[k]-3,53};
}
static int keyAt(int x,int y){
 for(int i=0;i<33;i++)if(keyBox(i).contains(x,y))return i;
 return -1;
}
static constexpr const char*keyRows[3][3]={
 {"qwertyuiop","asdfghjkl@","zxcvbnm"},
 {"1234567890","!@#$%^&*()","-_=+.,?"},
 {"[]{}<>/\\|~","`:;'\"!@#$%","_+-=.,?"}
};
static char keyChar(int i){
 int row=i<10?0:i<20?1:2,col=i<20?i%10:i-21;
 char c=keyRows[entry.layout][row][col];
 return entry.caps&&c>='a'&&c<='z'?c-'a'+'A':c;
}
static void keyDraw(int i){
 KeyRect k=keyBox(i);
 const char *label=nullptr;
 char name[2]={};
 Color fill=rgb(0x193451),ink=white;
 int font=6;
 switch(i){
 case 20:label=entry.layout?"ABC":entry.caps?"ABC":"Aa";font=3;
    fill=entry.caps?cyan:edge;ink=entry.caps?bg:blue;break;
 case 28:label="Xóa";ink=red;fill=rgb(0x372437);font=5;break;
 case 29:label=entry.layout==1?"ABC":"123";ink=blue;fill=panel;font=5;break;
 case 30:label=entry.layout==2?"ABC":"#+=";ink=blue;fill=panel;font=5;break;
 case 31:label="Khoảng trắng";fill=edge;font=3;break;
 case 32:
  label=entry.naming?"Tiếp":!entry.length?"Mạng mở":"Kết nối";
  fill=!entry.naming&&!entry.length?rgb(0x42342a):entry.valid()?cyan:edge;
  ink=!entry.naming&&!entry.length?gold:entry.valid()?bg:muted;font=5;break;
 default:name[0]=keyChar(i);label=name;break;
 }
 card(k.x,k.y,k.w,k.h,9,fill);
 txt(k.x+k.w/2,k.y+k.h/2,font,label,ink,0,k.w-6);
}
static void handleKey(int i){
 entry.warning=nullptr;
 if(i==20){if(entry.layout){entry.layout=0;entry.caps=false;}else entry.caps=!entry.caps;}
 else if(i==28)entry.erase();
 else if(i==29||i==30){int layout=i==29?1:2;entry.layout=entry.layout==layout?0:layout;entry.caps=false;}
 else if(i==31)entry.append(' ');
 else if(i>=0&&i<28)entry.append(keyChar(i));
}
static void keyboard(Ms now){
 box(0,0,W,H,bg);card(6,4,85,43,11,panel);chevron(20,25,blue,false);txt(56,25,3,"Hủy");
 txt(240,24,5,entry.naming?"Nhập tên mạng":entry.ssid,white,0,284);
 bool reveal=entry.naming||now<entry.revealUntil;
 if(!entry.naming)pill(391,4,83,43,reveal?"Ẩn":"Hiện",reveal?bg:blue,reveal?cyan:panel,3);

 card(6,51,468,45,10,entry.warning?rgb(0x452832):rgb(0x0d263d));
 char count[20];snprintf(count,sizeof count,"%u/%d",entry.length,entry.naming?32:64);
 if(entry.warning)txt(19,73,3,entry.warning,gold,-1,362);
 else if(!entry.length)txt(19,73,4,entry.naming?"Tên Wi-Fi (SSID)":"Nhập mật khẩu Wi-Fi",muted,-1,365);
 else if(reveal){
  const char*s=entry.field;
  while(*s&&tw(5,s)>337)++s;
  if(s!=entry.field)txt(16,73,3,"…",muted,-1);
  int x=s==entry.field?18:34;txt(x,73,5,s,white,-1,340);
  box(x+tw(5,s)+2,63,2,21,cyan);
 }else{
  int shown=bound(int(entry.length),0,30),x=21;
  if(entry.length>30){txt(18,73,3,"…",muted,-1);x+=16;}
  for(int i=0;i<shown;i++)disc(x+i*11,73,3,white);
  box(x+shown*11+3,63,2,21,cyan);
 }
 txt(460,73,3,count,blue,1);
 for(int i=0;i<33;i++)keyDraw(i);
}
static void networkList(){
 back("Chọn Wi-Fi",false);
 pill(370,5,100,44,"Quét lại",entry.scanPending?muted:blue,panel);
 int start=entry.page*3;
 if(!entry.count){
  netSymbol(240,124,entry.scanError?gold:blue);
  txt(240,158,5,entry.scanPending?"Đang quét Wi-Fi...":entry.scanError?"Chưa quét được Wi-Fi":"Không thấy mạng Wi-Fi",white);
  txt(240,193,3,entry.scanPending?"Đang tìm các mạng ở gần Pi.":"Quét lại hoặc nhập tên mạng bằng tay.",muted);
 }
 for(int k=0;k<3&&start+k<entry.count;k++){
   int y=64+k*60;
   const char*name=entry.names[start+k];
   bool active=wifiState.is("online")&&!strcmp(wifiState.name,name);
   card(10,y,460,55,13,active?rgb(0x103b42):panel);
   netSymbol(40,y+36,active?cyan:blue);txt(70,y+27,5,name,white,-1,active?242:347);
   if(active)txt(423,y+27,3,"Đang dùng",cyan,1);
   chevron(446,y+27,muted);
 }
 char page[32];snprintf(page,sizeof page,"%d / %d",entry.page+1,entry.pages());
 pill(10,252,183,58,"Nhập tên mạng",cyan,panel,5);
 card(205,252,69,58,11,panel);chevron(240,281,entry.page?white:muted,false);
 txt(338,281,5,page,white);
 card(401,252,69,58,11,panel);chevron(435,281,entry.page+1<entry.pages()?white:muted);
}
static void verifyWifi(){
 back("Xác nhận",false);netSymbol(240,100,cyan);
 txt(240,132,6,entry.ssid,white,0,442);
 txt(240,171,5,entry.length?"Chuyển sang mạng Wi-Fi này?":"Mạng mở, không có mật khẩu",entry.length?cyan:gold);
 txt(240,206,3,wifiState.is("ap")?"Pi sẽ dừng điểm phát tạm khi kết nối.":"Pi sẽ tạm ngắt kết nối Wi-Fi hiện tại.",muted,0,450);
 pill(10,250,190,58,"Sửa lại",white,panel,5);
 pill(211,250,259,58,entry.length?"Kết nối":"Dùng mạng mở",bg,entry.length?cyan:gold,5);
}
