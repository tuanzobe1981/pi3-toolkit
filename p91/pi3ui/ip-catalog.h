#pragma once
// OUI hints for presentation only. Neither an identity nor a connection profile.
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <strings.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <errno.h>
namespace catalog {
inline bool globalMAC(const uint8_t *p){
 return p&&!(p[0]&3)&&memcmp(p,"\0\0\0\0\0\0",6)!=0;
}
inline bool space(char c){return c==' '||c=='\t';}
inline int hex(char c){
 if(c>='0'&&c<='9')return c-'0';
 if(c>='A'&&c<='F')return c-'A'+10;
 if(c>='a'&&c<='f')return c-'a'+10;
 return -1;
}
// Upper bound for human-readable names. Keep complete UTF-8 characters, and
// reject controls, invalid encodings and text-direction overrides.
inline bool name(const char *s,char (&out)[64],bool csv){
 unsigned n=0;bool truncated=false,quoted=csv&&*s=='"',closed=!quoted;
 if(quoted)++s;
 while(*s){
  if(quoted&&*s=='"'){
   if(s[1]!='"'){closed=s[1]==','||!s[1];break;}
   ++s;
  }else if(csv&&!quoted&&*s==',')break;
  if(!csv&&*s=='#')break;
  if(space(*s)){
   if(!truncated&&n&&out[n-1]!=' '&&n<60)out[n++]=' ';
   ++s;continue;
  }
  const char *start=s;
  unsigned c=(unsigned char)*s++;
  int extra=c<128?0:c<194?-1:c<224?1:c<240?2:c<=244?3:-1;
  if(extra<0)return false;
  if(extra)c&=(1u<<(6-extra))-1;
  for(int i=0;i<extra;++i){
   unsigned b=(unsigned char)*s++;
   if((b&192)!=128)return false;
   c=c*64+(b&63);
  }
  if((extra==2&&c<2048)||(extra==3&&c<65536)||c<32||(c>=127&&c<160)||
     (c>=0xd800&&c<=0xdfff)||c>0x10ffff||(c>=0x200b&&c<=0x200f)||
     (c>=0x2028&&c<=0x202e)||(c>=0x2066&&c<=0x2069)||c==0xfeff)return false;
  if(n+1+extra>60)truncated=true;
  if(!truncated){memcpy(out+n,start,1+extra);n+=1+extra;}
 }
 while(n&&out[n-1]==' ')--n;
 out[n]=0;
 if(!closed||!n||!strcasecmp(out,"private")||!strcasecmp(out,"unknown")||
    !strcasecmp(out,"IEEE Registration Authority")||!strcasecmp(out,"IEEE Registration Authority, Inc."))return false;
 out[n++]=' ';out[n++]='?';out[n]=0;
 return true;
}
inline const char *hint(const char *vendor){
 // Broad product family, never infer an OS, reachable service or exact model.
 struct Pair {const char*brand,*kind;};
 static constexpr Pair pairs[]={
  {"Hikvision","Camera / đầu ghi?"},{"Dahua","Camera / đầu ghi?"},
  {"ZKTeco","Chấm công / ra vào?"},{"MikroTik","Thiết bị mạng?"},
  {"Ubiquiti","Thiết bị mạng?"},{"TP-Link","Thiết bị mạng?"},
  {"Epson","Máy in / máy chiếu?"},{"Brother Industries","Máy in?"}
 };
 for(auto&x:pairs){
  const size_t n=strlen(x.brand);
  for(auto p=vendor;*p;p++){
   if((p==vendor||p[-1]==' ')&&!strncasecmp(p,x.brand,n)&&
      (!p[n]||p[n]==' '||p[n]==','||p[n]=='.'))return x.kind;
  }
 }
 return "";
}
struct Lookup {
 Lookup()=default;
 Lookup(const Lookup&)=delete;
 Lookup&operator=(const Lookup&)=delete;
 ~Lookup(){clear();}
 const char *vendor()const{return shown;}
 const char *kind()const{return hint(shown);}
 bool busy()const{return pending;}
 void clear(){
  finishFile();memset(key,0,6);pending=false;shown[0]=0;next=0;spent=0;ticks=0;
 }
 void select(const uint8_t *mac){
  if(!globalMAC(mac)){clear();return;}
  if(!memcmp(key,mac,6))return;
  clear();memcpy(key,mac,6);pending=true;
 }
 // At most one open or one bounded read per UI tick. No I/O in draw/selection.
 bool step(){
  if(!pending)return false;
  if(++ticks>1056){finishFile();pending=false;return true;}
  if(fd<0){
   if(next>=sizeof(paths)/sizeof(*paths)||spent>=limit){pending=false;return true;}
   auto&src=paths[next++];
#if !defined(PI3_FIELD_TEST) && !defined(PI3UI_FAKE_SPI)
   fd=::open(src.file,O_RDONLY|O_CLOEXEC|O_NONBLOCK|O_NOFOLLOW);
   if(fd>=0){
    struct stat st{};
    if(fstat(fd,&st)||!trusted(st)){finishFile();return false;}
    bits=src.bits;
   }
#else
   (void)src;
   pending=false;return true;
#endif
   return false;
  }
  if(spent>=limit){finishFile();pending=false;return true;}
  char buffer[32768];
  size_t left=limit-spent;
  auto count=::read(fd,buffer,left<sizeof buffer?left:sizeof buffer);
  if(count<0&&(errno==EINTR||errno==EAGAIN))return false;
  if(count<=0){
   bool hit=count==0&&used&&feed("\n",1);
   finishFile();return hit;
  }
  spent+=size_t(count);
  if(feed(buffer,size_t(count))){finishFile();return true;}
  return false;
 }
 static bool trusted(const struct stat &st){
  return S_ISREG(st.st_mode)&&st.st_uid==0&&!(st.st_mode&0022)&&st.st_size>0&&st.st_size<=16*1024*1024;
 }
 // Test fixtures provide chunks directly. The live reader accepts only fixed paths.
 bool feed(const char *p,size_t n){
  if(!pending)return false;
  for(size_t i=0;i<n;++i){
   char b=p[i];
   if(b=='\n'){
    if(used&&line[used-1]=='\r')--used;
    line[used]=0;
    if(!skip&&parse()){pending=false;used=0;return true;}
    used=0;skip=false;
   }else if(!b||used>=sizeof line-1)skip=true;
   else if(!skip)line[used++]=b;
  }
  return false;
 }
private:
 struct Source {const char*file;int bits;};
 static constexpr Source paths[]={
  {"/usr/share/ieee-data/oui36.csv",36},{"/usr/share/ieee-data/mam.csv",28},
  {"/var/lib/ieee-data/oui36.csv",36},{"/var/lib/ieee-data/mam.csv",28},
  {"/usr/share/arp-scan/ieee-oui.txt",0},{"/usr/share/nmap/nmap-mac-prefixes",24},
  {"/usr/share/ieee-data/oui.csv",24},{"/usr/share/ieee-data/oui.txt",24},
  {"/var/lib/ieee-data/oui.csv",24},{"/var/lib/ieee-data/oui.txt",24},
  {"/usr/share/wireshark/manuf",0},{"/usr/share/hwdata/oui.txt",24}
 };
 static constexpr size_t limit=32u*1024u*1024u;
 size_t next=0,spent=0,used=0,ticks=0;int fd=-1,bits=0;
 bool pending=false,skip=false;
 uint8_t key[6]{};
 char shown[64]{},line[1024]{};
 void finishFile(){if(fd>=0)::close(fd);fd=-1;used=0;skip=false;bits=0;}
 bool parse(){
  const char *s=line;
  while(space(*s))++s;
  int required=bits;
  bool csv=false;
  if(!strncmp(s,"MA-L,",5)||!strncmp(s,"MA-M,",5)||!strncmp(s,"MA-S,",5)){
   int width=s[3]=='L'?24:s[3]=='M'?28:36;
   if(required&&required!=width)return false;
   required=width;csv=true;s+=5;
  }
  int d=0;char separator=0;
  while(*s){
   int v=hex(*s);
   if(v<0)break;
   if(d>=12||v!=((key[d/2]>>(d%2?0:4))&15))return false;
   ++d;++s;
   if(*s==':'||*s=='-'){
    if(d%2||hex(s[1])<0||(!separator&&d!=2)||(separator&&*s!=separator))return false;
    separator=*s++;
   }else if(separator&&d%2==0&&hex(*s)>=0)return false;
  }
  if(d!=6&&d!=7&&d!=9)return false;
  if(required&&d*4!=required)return false;
  if(csv){
   if(*s!=',')return false;
   ++s;
  }else{
   if(*s=='/'){
    ++s;
    if((d==6&&strncmp(s,"24",2))||(d==7&&strncmp(s,"28",2))||(d==9&&strncmp(s,"36",2)))return false;
    s+=2;
   }
   if(!space(*s))return false;
   while(space(*s))++s;
   if(!strncasecmp(s,"(hex)",5))s+=5;
   else if(!strncasecmp(s,"(base 16)",9))s+=9;
   else if(*s=='(')return false;
   else if(separator==':'){
    auto full=strchr(s,'\t');
    if(full&&full[1])s=full+1;
   }
  }
  while(space(*s))++s;
  char result[64]{};
  if(!name(s,result,csv))return false;
  memcpy(shown,result,sizeof shown);return true;
 }
};
}
