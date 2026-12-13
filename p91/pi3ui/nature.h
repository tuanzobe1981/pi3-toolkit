#pragma once
#include <errno.h>
#include <stdlib.h>
extern "C" const unsigned char natureAtlas[];
namespace nature {
constexpr int num=3,frames=40,stepMs=200,side=16,block=512+frames*256;
constexpr size_t atlasBytes=size_t(num)*W*H/256*block;
static_assert(atlasBytes==19353600 && W%side==0 && H%side==0,"Unexpected clip dimensions");
constexpr const char* labels[]={"Biển chiều","Suối rừng","Cực quang"};
static int chosen=-1,view=-1;
static bool full=false,fromCard=false;
static Ms since=0,noteTill=0;
static const char* note=nullptr;
static char option[600]{};
static Color buffer[W*H];
inline void restore(const char*path){
 chosen=-1;option[0]=0;
 if(!path)return;
 int n=snprintf(option,sizeof option,"%s-nature",path);
 if(n<=0||n>=int(sizeof option)){option[0]=0;return;}
 struct stat st{};int fd=Field::openFile(option,st);if(fd<0)return;
 char b[8]{};
 if(st.st_size==5&&read(fd,b,sizeof b)==5&&!memcmp(b,"N1 ",3)&&b[4]=='\n'&&b[3]>='0'&&b[3]<'0'+num)
  chosen=b[3]-'0';
 close(fd);
}
inline bool select(int index){
 if(index< -1||index>=num)return false;
 if(index==chosen)return true;
 if(*option){
  if(index<0){
   if(unlink(option)&&errno!=ENOENT)return false;
  }else{
   char tmp[640];snprintf(tmp,sizeof tmp,"%s-XXXXXX",option);
   int fd=mkstemp(tmp);if(fd<0)return false;
   bool ok=dprintf(fd,"N1 %d\n",index)==5&&fsync(fd)==0;
   if(close(fd))ok=false;
   if(!ok||rename(tmp,option)){unlink(tmp);return false;}
  }
 }
 chosen=index;return true;
}
static void closeView(){view=-1;full=fromCard=false;note=nullptr;noteTill=0;}
inline int index(){return m.page==HOME?chosen:m.page==PHOTO?view:-1;}
static int frame(){
 if(m.page==BOOT||m.asleep||index()<0)return 0;
 Ms start=m.page==HOME?m.entered:since;
 return int((m.now-start)/stepMs%frames);
}
static const Color* decode(int clip,int n){
 if(unsigned(clip)>=num||unsigned(n)>=frames)return images;
 static int key=-1;
 if(key==clip*frames+n)return buffer;
 key=clip*frames+n;
 const unsigned char* ptr=natureAtlas+size_t(clip)*atlasBytes/num;
 for(int y=0;y<H;y+=side)for(int x=0;x<W;x+=side,ptr+=block){
  const auto* colors=reinterpret_cast<const Color*>(ptr);
  const unsigned char* code=ptr+512+n*256;
  for(int j=0;j<side;j++){
   Color* dst=buffer+(y+j)*W+x;
   for(int i=0;i<side;i++)dst[i]=colors[*code++];
  }
 }
 return buffer;
}
static const Color* background(){
 return decode(chosen,frame());
}
inline bool due(Ms now,Ms last,int prior){
 if(m.asleep||index()<0)return false;
 // 20 MHz RGB666: a complete transfer can take ~184 ms, allow input time too.
 int interval=(!speed.available||speed.current>=18)?190:speed.current>=14?280:
              speed.current>=10?385:980;
 if(m.page==PHOTO&&!full)interval=speed.available&&speed.current<10?390:180;
 return frame()!=prior&&now-last>=Ms(interval);
}
}
