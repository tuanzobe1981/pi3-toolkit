#pragma once
namespace inventory {
struct Record {
 char name[64]{},kind[48]{},vendor[64]{},os[80]{},services[128]{},date[20]{};
 bool known=false;
};
static inline Record sample(const uint8_t*mac){
 static constexpr Record items[]={
  {"Router chính","Router","MikroTik","RouterOS","SSH 22, HTTP 80","2026-12-12 09:00",true},
  {"Văn phòng 01","Máy tính","Dell","Windows 10 Pro","SSH 22, RDP 3389, SMB 445","2026-12-12 09:10",true},
  {"Cổng phía đông","Camera","Hikvision","","HTTP 80, RTSP 554","2026-12-12 09:20",true},
  {"Máy in kế toán","Máy in","Canon","","HTTP 80, IPP 631","2026-12-12 09:30",true},
  {"Chấm công xưởng","Máy chấm công","ZKTeco","","CHAMCONG 5001","2026-12-12 09:40",true},
  {},
  {"Router phụ","Router","TP-Link","","HTTP 80","2026-12-12 09:45",true},
  {"Laptop kỹ thuật","Máy tính","Lenovo","Ubuntu","SSH 22, SMB 445","2026-12-12 09:50",true},
  {"Kho hàng","Camera","Dahua","","HTTP 80","2026-12-12 09:55",true}
 };
 static const uint8_t end[]={1,23,46,82,114,216};
 int j=int(mac[4])-10;
 if(mac[0]!=2||mac[1]!=70||mac[3]!=151||j<0||j>=6||mac[5]!=end[j]||
    (mac[2]!=1&&(mac[2]!=2||j>2)))return Record{};
 return items[(mac[2]-1)*6+j];
}
inline bool validText(const char*s){
 while(*s){
  const char*start=s;
  unsigned c=rune(s);
  if(c<32||(c>=127&&c<160)||c>0x10ffff||(c>=0xd800&&c<=0xdfff)||
    (c=='?'&&*start!='?')||(s-start>=2&&c<128)||(s-start>=3&&c<2048)||(s-start>=4&&c<65536))return false;
 }
 return true;
}
static inline Record parse(char*buf,size_t n,const uint8_t*mac){
 if(!n||buf[n-1]!='\n'||memchr(buf,0,n))return Record{};
 char key[18];snprintf(key,sizeof key,"%02X:%02X:%02X:%02X:%02X:%02X",mac[0],mac[1],mac[2],mac[3],mac[4],mac[5]);
 Record r{};
 int lines=0;
 for(char*p=buf;p<buf+n;){
  if(++lines>256)return Record{};
  char*end=static_cast<char*>(memchr(p,'\n',size_t(buf+n-p)));
  if(!end||end-p>418||end-p<24)return Record{};
  *end=0;
  char*v[7];v[0]=p;
  for(int i=1;i<7;i++){
   char*tab=strchr(v[i-1],'\t');if(!tab)return Record{};
   *tab=0;v[i]=tab+1;
  }
  if(strlen(v[0])!=17||strlen(v[6])!=16||strchr(v[6],'\t'))return Record{};
  if(!strcmp(v[0],key)){
   if(r.known)return Record{};
   char*fields[]={r.name,r.kind,r.vendor,r.os,r.services,r.date};
   const size_t cap[]={sizeof r.name,sizeof r.kind,sizeof r.vendor,sizeof r.os,sizeof r.services,sizeof r.date};
   for(int j=0;j<6;j++){
    if(strlen(v[j+1])>=cap[j]||!validText(v[j+1]))return Record{};
    strcpy(fields[j],v[j+1]);
   }
   r.known=true;
  }
  p=end+1;
 }
 return r;
}
static inline Record lookup(const uint8_t*mac,bool demo){
 if(demo)return sample(mac);
#if defined(PI3UI_FAKE_SPI) || defined(PI3_FIELD_TEST)
 return Record{};
#else
 if(!field.allowed())return Record{};
 struct stat st{};
 int fd=Field::openFile("/var/lib/pi3ui/inventory.tsv",st);if(fd<0)return Record{};
 static char buf[256*419];
 Record r{};
 if(!st.st_uid&&!st.st_gid&&st.st_size>0&&size_t(st.st_size)<=sizeof buf&&read(fd,buf,sizeof buf)==st.st_size){
  r=parse(buf,size_t(st.st_size),mac);
  clearSensitive(buf,size_t(st.st_size));
 }
 ::close(fd);return r;
#endif
}
}
