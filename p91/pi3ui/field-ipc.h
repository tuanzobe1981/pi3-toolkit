#pragma once
#include "camera-input.h"
struct Field {
 CameraForm camera{};
 enum Page{Off,Net,Detail,Wifi,Cam,Report,Jack,Photo,Printer,ClockIn};
 enum PrinterMode{Choose,Found,USB,Setup,OverLan,ViaCable};
 PrinterMode printerMode=Choose;
 CameraForm printInput{};
 bool portEdit=false;int tcpPort=0;
 enum State{Idle,Busy,Ok,Warn,Error,Live};
 struct Snapshot{
  State status=Idle;
  int index=0;
  char rows[6][93]{};
 };
 struct Version{
  ino_t inode=0;timespec changed{};
  void set(const struct stat&st){inode=st.st_ino;changed=st.st_ctim;}
  bool same(const struct stat&st)const{
   return inode==st.st_ino&&changed.tv_sec==st.st_ctim.tv_sec&&changed.tv_nsec==st.st_ctim.tv_nsec;
  }
  void previous(const char*path){struct stat s{};*this=Version{};if(!lstat(path,&s))set(s);}
 };
 Snapshot current{};
 Page page=Off;
 bool directActive=false,live=false,watch=false,frameReady=false,received=false,failed=false;
 Ms launched=0,last=0,check=0,pulse=0,frameAt=0;
 Version initial{},imageVersion{};
 Color image[320*180]{},album[W*H]{};
 Version albumVersion{};
 bool largePhoto=false,photoReady=false;
#ifdef PI3_FIELD_TEST
 const char*stateFile=nullptr;
 const char*picFile=nullptr;
 const char*reportFile=nullptr;
 const char*photoFile=nullptr;
 const char*imageFile=nullptr;
#else
 static constexpr const char*stateFile="/run/pi3field/state";
 static constexpr const char*picFile="/run/pi3field/frame";
 static constexpr const char*reportFile="/run/pi3media/pc";
 static constexpr const char*photoFile="/run/pi3media/photo";
 static constexpr const char*imageFile="/run/pi3media/image";
#endif
 static const char* name(Page p){
  static constexpr const char*names[]={"idle","net","detail","wifi","camera","pc","jack","photo","printer","clockin"};
  return names[p];
 }
 const char* path()const{return page==Report?reportFile:page==Photo?photoFile:stateFile;}
 bool mediaPage()const{return page==Report||page==Photo;}
 bool allowed()const{return live&&!illustrationOnly&&!entry.diagnostic;}
 bool send(const char*msg)const{
  if(!allowed())return false;
#ifdef PI3_FIELD_TEST
  extern bool catchField(bool,const char*);
  return catchField(mediaPage(),msg);
#else
  return mediaPage()?transfer.send(msg):packetTo("/run/pi3field/control.sock",msg);
#endif
 }
 void forgetFrame(){
  if(frameReady||frameAt)clearSensitive(image,sizeof image);
  frameReady=false;frameAt=0;
 }
 void releaseCable(){
#ifndef PI3UI_FAKE_SPI
  if(directActive&&allowed())cableEnd();
#endif
  directActive=false;
 }
 void stop(){
  releaseCable();
  if(page!=Off)send(page==Report?"pc-close":page==Photo?"photo-close":"close");
  if(page==Photo){clearSensitive(album,sizeof album);photoReady=largePhoto=false;}
  forgetFrame();page=Off;watch=received=failed=false;
  clearSensitive(&current,sizeof current);
 }
 void start(Page next,int ix=0,bool preview=false,int volume=-1,bool speedTest=false,const char*request=nullptr,bool retainCable=false){
  if(!preview&&!retainCable)releaseCable();
  forgetFrame();clearSensitive(&current,sizeof current);
  page=next;watch=preview;failed=received=false;
  current.index=bound(ix,0,99);current.status=Busy;
  launched=last=fieldTime();check=0;pulse=launched+440;
  if(!allowed())return;
  initial.previous(path());if(watch)imageVersion.previous(picFile);
  if(page==Photo){
   largePhoto=photoReady=false;albumVersion.previous(imageFile);
  }
  char cmd[32]{};
  if(request){failed=!send(request);return;}
  if(speedTest)strcpy(cmd,page==Wifi?"speed":"speedlan");
  else if(page==Cam||mediaPage())snprintf(cmd,sizeof cmd,"%s %d",preview?"view":name(next),current.index);
  else if(page==Jack&&volume>=0)snprintf(cmd,sizeof cmd,"tone %d",bound(volume,0,100));
  else strcpy(cmd,name(next));
  failed=!send(cmd);
 }
 bool selectSinglePrinter=false;
 void changePage(View from,View to){
  if(page!=Off)stop();
  if(from==CAMERA||to==CAMERA)camera.clear();
  if(from==PRINTER||to==PRINTER||from==ATTENDANCE||to==ATTENDANCE)resetPrinter();
  if(to==ATTENDANCE)printerMode=Setup;
  if(to==PRINTER&&from!=IPSCAN&&!selectSinglePrinter)discover(0);
  if(to==LAN)start(Net);
  if(to==PHOTO)start(Photo);
  if(to==PC)start(Report);
  if(to==WIFI_TEST)start(Wifi);

  if(to==AUDIO)start(Jack);

 }
 void resetPrinter(){
  printInput.clear();printerMode=Choose;portEdit=false;tcpPort=0;
 }
 void discover(int index){
  printerMode=Found;int ix=bound(index,0,99);
  char cmd[24]{};snprintf(cmd,sizeof cmd,"discover %d",ix);
  start(Printer,ix,false,-1,false,cmd);
 }
 void usbInfo(int index){
  printerMode=USB;int ix=bound(index,0,99);
  char cmd[20]{};snprintf(cmd,sizeof cmd,"usb %d",ix);
  start(Printer,ix,false,-1,false,cmd);
 }
 bool privateHost(const char*ip)const{
  if(!printInput.validIP(ip))return false;
  int a,b,c,d;
  if(sscanf(ip,"%3d.%3d.%3d.%3d",&a,&b,&c,&d)!=4||!d||d==255)return false;
  return a==10||(a==192&&b==168)||(a==172&&b>=16&&b<=31);
 }
 void inspectTarget(bool direct,bool attendance){
  auto&f=printInput;
  if(!privateHost(f.address)||(direct&&f.edit!=CameraForm::Confirm))return;
  f.begin(CameraForm::None);printerMode=direct?ViaCable:OverLan;
#ifndef PI3UI_FAKE_SPI
  if(direct&&allowed()&&!directActive){
   directActive=cableBegin(f.address);
   if(!directActive){failed=true;return;}
  }
#endif
  char cmd[44]{};
  if(attendance)snprintf(cmd,sizeof cmd,"%s %s %d",direct?"clockdirect":"clockin",f.address,tcpPort);
  else snprintf(cmd,sizeof cmd,"%s %s",direct?"printdirect":"printer",f.address);
  start(attendance?ClockIn:Printer,0,false,-1,false,cmd,direct);
  if(failed)releaseCable();
 }
 void brandInfo(){
  char cmd[24]{};camera.enlarged=false;
  snprintf(cmd,sizeof cmd,"brand %d",camera.brand);
  start(Cam,camera.brand,false,-1,false,cmd);
 }
 void brandView(bool direct){
  auto&form=camera;
  form.begin(CameraForm::None);
  if(form.brand<0||form.brand>2||!form.validIP(form.address)||!*form.user||!*form.password)return;
  char cmd[168]{};
  int n=snprintf(cmd,sizeof cmd,"%s %d %s\n%s\n%s",direct?"direct":"viewbrand",form.brand,form.address,form.user,form.password);
  if(n>0&&size_t(n)<sizeof cmd){
#ifndef PI3UI_FAKE_SPI
   if(direct&&allowed()){
    directActive=cableBegin(form.address);
    if(!directActive)failed=true;
   }
   if(!direct||directActive)
#endif
   start(Cam,form.brand,true,-1,false,cmd);
   if(failed)releaseCable();
  }
  clearSensitive(cmd,sizeof cmd);
  clearSensitive(form.password,sizeof form.password);
 }
 void jack(int volume){if(allowed()&&page==Jack)start(Jack,0,false,volume);}
 void stopJack(){if(allowed()&&page==Jack)start(Jack,0,false,0);}
 bool parse(char*buf,Ms now,Snapshot&out,Ms&when)const{
  char*line=strchr(buf,'\n');if(!line)return false;
  *line++=0;
  char section[16]{},tag[16]{},extra;
  unsigned long long stamp;
  if(sscanf(buf,"F6 %19llu %15[a-z] %15[a-z] %2d%c",&stamp,section,tag,&out.index,&extra)!=4||
     out.index<0||out.index>99||strcmp(name(page),section)||stamp<launched||stamp<last||
     stamp>now+100||stamp+3000<=now)return false;
  static const char*tags[]={"idle","busy","ok","warn","error","live"};
  int k=0;while(k<=Live&&strcmp(tags[k],tag))k++;
  if(k>Live||(k==Live&&(!watch||page!=Cam)))return false;
  out.status=State(k);
  for(auto&row:out.rows){
   char*e=strchr(line,'\n');
   if(!e||size_t(e-line)>=sizeof row)return false;
   *e=0;
   const char*q=line;
   while(*q){
    const char*r=q;auto code=rune(q);
    if(code<32||(code>=127&&code<160)||code>0x10ffff||(code>=0xd800&&code<=0xdfff)||
       (code=='?'&&*r!='?')||(q-r>=2&&code<128)||(q-r>=3&&code<2048)||(q-r==4&&code<65536))return false;
   }
   strcpy(row,line);line=e+1;
  }
  when=stamp;return !*line;
 }
 static int openFile(const char*path,struct stat&st){
  int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
  if(fd<0)return -1;
  if(fstat(fd,&st)||!S_ISREG(st.st_mode)||(st.st_mode&0777)!=0600||st.st_nlink!=1){
   close(fd);return -1;
  }
  return fd;
 }
 bool readState(Ms now){
  struct stat st{};int fd=openFile(path(),st);if(fd<0)return false;
  char buf[700]{};Snapshot next{};Ms when=0;
  const bool ok=st.st_size>0&&size_t(st.st_size)<sizeof buf&&!initial.same(st)&&
                read(fd,buf,sizeof buf-1)==st.st_size&&!memchr(buf,0,st.st_size)&&parse(buf,now,next,when);
  close(fd);clearSensitive(buf,sizeof buf);
  if(!ok)return false;
  const bool changed=failed||!received||memcmp(&current,&next,sizeof next);
  received=true;last=when;current=next;failed=false;
  if(current.status!=Live)forgetFrame();
  if(current.status==Error)releaseCable();
  if(page==Photo&&current.status==Ok){
   struct stat picture{};int fp=openFile(imageFile,picture);
   if(fp>=0){
    photoReady=!albumVersion.same(picture)&&picture.st_size==ssize_t(sizeof album)&&
               read(fp,album,sizeof album)==ssize_t(sizeof album);
    close(fp);
   }
   if(!photoReady)failed=true;
  }
  return changed;
 }
 bool readPic(Ms now){
  struct stat st{};
  int fd=openFile(picFile,st);
  if(fd<0)return false;
  bool changed=false;
  if(st.st_size==ssize_t(sizeof image)&&!imageVersion.same(st)){
   imageVersion.set(st);
   ssize_t n=read(fd,image,sizeof image);
   frameReady=n==ssize_t(sizeof image);
   frameAt=now;changed=true;
   if(!frameReady)forgetFrame();
  }
  close(fd);
  return changed;
 }
 bool poll(View pageId,Ms now){
  if(!allowed()||page==Off||failed)return false;
  if(pageId!=LAN&&pageId!=WIFI_TEST&&pageId!=PC&&pageId!=CAMERA&&pageId!=AUDIO&&pageId!=PHOTO&&pageId!=PRINTER&&pageId!=ATTENDANCE)return false;
  if(mediaPage()&&received&&current.status!=Busy)return false;
  if(!mediaPage()&&now>=pulse){
   pulse=now+440;
   if(!send("ping")){releaseCable();forgetFrame();failed=true;return true;}
  }
  if(now<check)return false;
  bool redraw=readState(now);check=now+(watch?95:150);
  if(now>=last+(page==Photo?15000:3000)){
   if(!mediaPage())send("close");
   releaseCable();forgetFrame();failed=true;return true;
  }
  if(watch&&current.status==Live){
   if(readPic(now))redraw=true;
   if(frameReady&&now>=frameAt+2500){forgetFrame();redraw=true;}
  }
  return redraw;
 }
 void example(View v);
};
static Field field;
