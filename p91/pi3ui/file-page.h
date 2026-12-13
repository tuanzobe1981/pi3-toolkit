#pragma once
// Read only a bounded snapshot from the media daemon. File operations use opaque
// identifiers, never filesystem paths, and are never re-sent after a timeout.
struct FilePage {
 enum Page {ROOT,LIST,ACTIONS,COPY,MOVE,REMOVE,RENAME,WAIT,FAIL};
 struct Item {char id[17]{},name[241]{};unsigned long long bytes=0;};
 struct Frame {int folder=0,page=0,total=0,busy=0,percent=0,count=0;char note[91]{};Item rows[3]{};};
 struct Generation {
  ino_t ino=0;timespec ts{};
  void load(const struct stat&s){ino=s.st_ino;ts=s.st_ctim;}
  bool same(const struct stat&s)const{return ino==s.st_ino&&ts.tv_sec==s.st_ctim.tv_sec&&ts.tv_nsec==s.st_ctim.tv_nsec;}
 };
 Page view=ROOT;
 Frame current{};
 Item chosen{};
 Generation seen{};
 Ms deadline=0,guard=0;
 char stem[241]{},ending[241]{};
 int mode=0;
 bool shift=false;
 const char *warn=nullptr;
 const char *path="/run/pi3media/files";
 void clear(){*this=FilePage{};}
 void begin(){clear();}
 static const char* folder(int n){
  static const char*names[]={"Chung","Nhạc","Video","Hình ảnh","Tài liệu"};
  return n>=0&&n<5?names[n]:"";
 }
 static bool cleanText(const char*p){
  while(*p){
   const char*q=p;auto code=rune(p);
   if((unsigned char)*q>244||code<32||(code>=127&&code<=159)||code>0x10ffff||(code>=0xd800&&code<=0xdfff)||
     (code=='?'&&*q!='?')||(p-q>1&&code<128)||(p-q>2&&code<2048)||(p-q>3&&code<65536))return false;
  }
  return true;
 }
 static bool parse(char *data,Frame &t){
  auto row=[&]()->char*{
   char *p=data,*e=strchr(data,'\n');if(!e)return nullptr;
   *e=0;data=e+1;return p;
  };
  char *p=row();int end=0;
  if(!p||sscanf(p,"FM1 %1d %8d %8d %1d %3d%n",&t.folder,&t.page,&t.total,&t.busy,&t.percent,&end)!=5||
    p[end]||t.folder<0||t.folder>4||t.total<0||t.page<0||t.page>(t.total?(t.total-1)/3:0)||
    t.busy<0||t.busy>1||t.percent<0||t.percent>100)return false;
  p=row();if(!p||strlen(p)>90||!cleanText(p))return false;
  strcpy(t.note,p);
  while(*data){
   if(t.count==3)return false;
   p=row();if(!p||strspn(p,"0123456789abcdef")!=16||p[16]!=' ')return false;
   Item &item=t.rows[t.count];memcpy(item.id,p,16);p+=17;
   for(int i=0;i<t.count;i++)if(!strcmp(t.rows[i].id,item.id))return false;
   auto n=strspn(p,"0123456789");if(!n||n>18||p[n]!=' ')return false;
   for(size_t i=0;i<n;i++)item.bytes=item.bytes*10+(p[i]-'0');
   p+=n+1;
   if(!*p||*p=='.'||strlen(p)>240||strpbrk(p,"/\\:")||!cleanText(p))return false;
   strcpy(item.name,p);t.count++;
  }
  return t.busy||t.count==bound(t.total-3*t.page,0,3);
 }
 void issue(const char*op){
  struct stat s{};seen=Generation{};if(!lstat(path,&s))seen.load(s);
  view=transfer.send(op)?WAIT:FAIL;
  deadline=m.now+11000;current.busy=current.percent=0;
  strcpy(current.note,"Đang xử lý...");
  warn=nullptr;chosen=Item{};stem[0]=ending[0]=0;
 }
 void list(int n,int page){
  current=Frame{};current.folder=n;current.page=page;
  char op[44];snprintf(op,sizeof op,"fs list %d %d",n,page);
  issue(op);
 }
 bool poll(Ms now){
  if(view==REMOVE&&guard&&now>=guard){guard=0;return true;}
  if(view!=WAIT&&view!=LIST)return false;
  int fd=open(path,O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
  if(fd>=0){
   struct stat s{};char buf[1200]{};Frame next{};bool ok=false;
   if(!fstat(fd,&s)&&S_ISREG(s.st_mode)&&(s.st_mode&0777)==0600&&s.st_nlink==1&&
      s.st_size>0&&s.st_size<(off_t)sizeof buf&&!seen.same(s)&&
      read(fd,buf,sizeof buf-1)==s.st_size&&!memchr(buf,0,s.st_size)){
    ok=parse(buf,next)&&next.folder==current.folder&&
       (next.busy||next.page==bound(current.page,0,next.total?(next.total-1)/3:0));
   }
   close(fd);
   if(ok){
    seen.load(s);
    if(next.busy){
     current.busy=1;current.percent=next.percent;strcpy(current.note,next.note);
     view=WAIT;deadline=now+90000;
    }else{current=next;view=LIST;}
    return true;
   }
  }
  if(view==WAIT&&now>=deadline){view=FAIL;return true;}
  return false;
 }
 static void sizeText(char*out,size_t len,unsigned long long size){
  const char*units[]={"B","KiB","MiB","GiB","TiB"};int k=0;
  double amount=(double)size;
  while(k<4&&amount>=1024){amount/=1024;k++;}
  snprintf(out,len,k?"%.1f %s":"%.0f %s",amount,units[k]);
 }
 static KeyRect slot(int n){return {10+(n%2)*235,64+(n/2)*84,225,76};}
 static KeyRect action(int n){return {10+(n%2)*235,143+(n/2)*86,225,79};}
 void folders(){
  back(view==ROOT?"Quản lý tệp":view==MOVE?"Di chuyển đến":"Sao chép đến");
  const Color accents[]={blue,cyan,purple,gold,rgb(0xff9ea8)};
  for(int i=0;i<5;++i){
   auto r=slot(i);bool dim=view!=ROOT&&current.folder==i;
   Color tone=dim?edge:accents[i];card(r.x,r.y,r.w,r.h,14,panel);
   int x=r.x+16,y=r.y+24;
   card(x,y,18,12,4,tone);card(x,y+5,37,25,4,tone);box(x+3,y+10,31,2,mix(tone,bg,55));
   txt(r.x+67,r.y+38,6,folder(i),dim?muted:white,-1,143);
  }
  auto r=slot(5);
  if(view==ROOT){
   card(r.x,r.y,r.w,r.h,14,cyan);
   int x=r.x+31,y=r.y+38;
   line(x,y-13,x,y+6,2,bg);line(x,y-13,x-8,y-5,2,bg);line(x,y-13,x+8,y-5,2,bg);
   line(x-11,y+12,x+11,y+12,2,bg);
   txt(r.x+61,y,6,"Tải tệp lên",bg,-1,155);
  }else pill(r.x,r.y,r.w,r.h,"Hủy",white,edge,6);
 }
 void listing(){
  back(folder(current.folder));
  char b[60];snprintf(b,sizeof b,"%d tệp",current.total);
  brief(16,72,3,*current.note?current.note:b,*current.note?cyan:muted,450);
  if(!current.count)txt(240,163,6,"Thư mục trống",muted);
  for(int i=0;i<current.count;++i){
   int y=88+i*54;card(10,y,460,49,11,panel);
   brief(23,y+24,5,current.rows[i].name,white,298);
   sizeText(b,sizeof b,current.rows[i].bytes);txt(422,y+24,3,b,blue,1,92);chevron(446,y+24,muted);
  }
  int pages=current.total?(current.total-1)/3+1:1;
  snprintf(b,sizeof b,"%d / %d",current.page+1,pages);
  pill(10,255,88,55,"Trước",current.page?white:muted,panel,5);
  txt(157,282,3,b,white,0,110);
  pill(216,255,88,55,"Sau",current.page+1<pages?white:muted,panel,5);
  pill(313,255,157,55,"Làm mới",cyan,edge,5);
 }
 bool validStem()const{
  size_t n=strlen(stem);
  return n&&stem[0]!='.'&&stem[0]!=' '&&stem[n-1]!=' '&&stem[n-1]!='.'&&
    !strpbrk(stem,"/\\:")&&n+strlen(ending)<=240&&cleanText(stem);
 }
 void renameStart(){
  view=RENAME;mode=0;shift=false;warn=nullptr;
  strcpy(stem,chosen.name);ending[0]=0;char *p=strrchr(stem,'.');
  if(p&&p>stem){strcpy(ending,p);*p=0;}
 }
 void renameKey(int k){
  if(k<0||k>32)return;
  warn=nullptr;size_t n=strlen(stem);
  if(k==32){
   if(!validStem()){warn="Kiểm tra tên tệp";return;}
   char cmd[340];snprintf(cmd,sizeof cmd,"fs rename %s %s",chosen.id,stem);issue(cmd);return;
  }
  if(k==28){
   if(n){do{--n;}while(n&&((unsigned char)stem[n]&192)==128);stem[n]=0;}
   return;
  }
  if(k==20){if(mode){mode=0;shift=false;}else shift=!shift;return;}
  if(k==29||k==30){mode=mode==k-28?0:k-28;shift=false;return;}
  char ch=k==31?' ':keyRows[mode][k<10?0:k<20?1:2][k<20?k%10:k-21];
  if(ch=='/'||ch=='\\'||ch==':'){warn="Ký tự không hợp lệ";return;}
  if(shift&&ch>='a'&&ch<='z')ch=ch-'a'+'A';
  if(n+strlen(ending)>=240){warn="Tên quá dài";return;}
  stem[n]=ch;stem[n+1]=0;shift=false;
 }
 void renameView(){
  box(0,0,W,H,bg);
  pill(6,4,87,43,"Hủy",blue,panel);
  txt(240,25,6,"Đổi tên",white);
  pill(364,4,110,43,"Xóa hết",red,panel);
  card(6,51,468,45,10,rgb(0x0d263d));
  const char*show=stem;
  while(*show&&tw(5,show)>312)rune(show);
  if(show!=stem)txt(20,73,4,"...",muted);
  if(warn||!*stem)txt(17,73,5,warn?warn:"Tên mới",warn?gold:muted,-1,320);
  else{txt(35,73,5,show,white,-1,316);box(37+tw(5,show),62,2,22,cyan);}
  txt(462,73,5,ending,blue,1,100);
  // Only the two visual flags are shared temporarily. Never read the Wi-Fi field.
  int layout=entry.layout;bool caps=entry.caps;entry.layout=mode;entry.caps=shift;
  for(int k=0;k<32;++k)keyDraw(k);
  entry.layout=layout;entry.caps=caps;
  auto k=keyBox(32);pill(k.x,k.y,k.w,k.h,"Lưu tên",validStem()?bg:muted,validStem()?cyan:edge,5);
 }
 void draw(){
  if(view==ROOT||view==COPY||view==MOVE){folders();return;}
  if(view==LIST){listing();return;}
  if(view==RENAME){renameView();return;}
  if(view==ACTIONS){
   back("Tùy chọn tệp");
   brief(17,83,6,chosen.name,white,448);
   char b[48];sizeText(b,sizeof b,chosen.bytes);
   txt(16,116,4,folder(current.folder),cyan,-1);txt(461,116,4,b,blue,1);
   const char*labels[]={"Sao chép","Di chuyển","Đổi tên","Xóa"};
   for(int i=0;i<4;i++){
    auto r=action(i);pill(r.x,r.y,r.w,r.h,labels[i],i==3?red:i==2?cyan:white,i==3?rgb(0x3e2233):panel,6);
   }
   return;
  }
  if(view==REMOVE){
   back("Xóa tệp này?");
   const char*p=chosen.name;
   for(int y=78;*p&&y<=208;y+=20){
    auto start=p;int w=0;
    while(*p){auto next=p;w+=glyph(2,rune(next)).adv;if(w>438)break;p=next;}
    char lineText[241]{};memcpy(lineText,start,p-start);txt(240,y,2,lineText,white);
   }
   txt(240,223,4,"Không thể hoàn tác sau khi xóa.",gold);
   pill(10,251,218,58,"Xóa tệp",m.now<guard?muted:bg,m.now<guard?edge:red,5);
   pill(239,251,231,58,"Hủy",white,panel,5);
   return;
  }
  back(folder(current.folder));
  if(view==FAIL){
   txt(240,131,6,"Chưa nhận được phản hồi",gold);
   txt(240,175,4,"Đọc lại danh sách để kiểm tra kết quả.",muted);
   pill(10,247,460,62,"Đọc lại danh sách",bg,cyan,5);
  }else{
   txt(240,137,5,*current.note?current.note:"Đang xử lý...",white,0,446);
   if(current.busy){
    card(31,179,418,10,5,edge);
    int w=418*current.percent/100;if(w)card(31,179,w,10,5,cyan);
    char b[24];snprintf(b,sizeof b,"%d%%",current.percent);txt(240,224,6,b,cyan);
   }
  }
 }
 void tap(int x,int y){
  if(x<0||x>=W||y<0||y>=H)return;
  if(view==RENAME){
   if(y<49&&x<95){view=ACTIONS;stem[0]=ending[0]=0;return;}
   if(y<49&&x>=362){*stem=0;warn=nullptr;return;}
   renameKey(keyAt(x,y));return;
  }
  if(y<54){
   if(x>=412){m.set(HOME);return;}
   if(x>120)return;
   if(view==ROOT){m.set(MENU);return;}
   if(view==COPY||view==MOVE||view==REMOVE)view=ACTIONS;
   else if(view==ACTIONS)view=LIST;
   else view=ROOT;
   return;
  }
  if(view==WAIT)return;
  if(view==FAIL){if(y>=247&&y<309&&x>=10&&x<470)list(current.folder,current.page);return;}
  if(view==ROOT||view==COPY||view==MOVE){
   for(int k=0;k<6;k++)if(slot(k).contains(x,y)){
    if(view==ROOT){if(k==5)m.set(IMPORT);else list(k,0);return;}
    if(k==5){view=ACTIONS;return;}
    if(k==current.folder)return;
    char cmd[72];snprintf(cmd,sizeof cmd,"fs %s %s %d",view==COPY?"copy":"move",chosen.id,k);issue(cmd);return;
   }
   return;
  }
  if(view==LIST){
   if(y>=88&&y<250&&x>=10&&x<470&&(y-88)%54<49){
    int k=(y-88)/54;
    if(k<current.count){chosen=current.rows[k];view=ACTIONS;}
   }else if(y>=255&&y<310){
    if(x>=10&&x<98&&current.page)list(current.folder,current.page-1);
    else if(x>=216&&x<304&&current.page*3+3<current.total)list(current.folder,current.page+1);
    else if(x>=313&&x<470)list(current.folder,current.page);
   }
   return;
  }
  if(view==ACTIONS){
   for(int k=0;k<4;k++)if(action(k).contains(x,y)){
    if(k==2)renameStart();
    else if(k==3){view=REMOVE;guard=m.now+650;}
    else view=k==0?COPY:MOVE;
    return;
   }
  }else if(view==REMOVE&&y>=251&&y<309){
   if(x>=239&&x<470)view=ACTIONS;
   else if(x>=10&&x<228&&m.now>=guard){char cmd[72];snprintf(cmd,sizeof cmd,"fs delete %s",chosen.id);issue(cmd);}
  }
 }
 void demo(int n){
  clear();if(!n)return;
  char data[]="FM1 4 0 8 0 0\n8 tệp trên thẻ nhớ\n0123456789abcdef 2451132 Hướng dẫn lắp đặt.pdf\n123456789abcdef0 53124 Danh sách công việc.xlsx\n23456789abcdef01 13402 Ghi chú.txt\n";
  if(!parse(data,current))return;
  view=LIST;
  if(n>1){chosen=current.rows[0];view=ACTIONS;}
  if(n==3)renameStart();
 }
};
static FilePage fm;
