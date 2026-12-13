#pragma once
// Verified kernel choice for ordinary outbound IPv4. No SSID or address retained.
namespace uplink {
enum PathKind {NoData,Wire,Wireless,Other,Offline};
static PathKind current=NoData;
inline PathKind parse(const char*line,Ms now){
 unsigned long long stamp=0;
 char nic[12]{},mode[49]{};int used=0;
 if(sscanf(line,"N1 %20llu %11[a-z0-9] %48[A-Za-z0-9_-]%n",&stamp,nic,mode,&used)!=3||
    !used||strcmp(line+used,"\n")||stamp>now+200||(stamp<=now&&now-stamp>=20000))return NoData;
 if(!strcmp(nic,"eth0"))return Wire;
 if(!strcmp(nic,"wlan0"))return Wireless;
 if(!strcmp(nic,"other"))return Other;
 return !strcmp(nic,"none")?Offline:NoData;
}
inline bool readPath(Ms now){
 PathKind k=NoData;
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
 if(!illustrationOnly&&field.allowed()){
  struct stat st{};int f=Field::openFile("/run/pi3net/status",st);
  if(f>=0){
   char row[99]{};
   if(!st.st_uid&&!st.st_gid&&st.st_size>0&&st.st_size<ssize_t(sizeof row)&&
      read(f,row,sizeof row-1)==st.st_size&&!memchr(row,0,st.st_size))k=parse(row,now);
   ::close(f);
  }
 }
#else
 (void)now;
#endif
 bool changed=k!=current;current=k;return changed;
}
static inline const char* caption(){
 return current==Wire?"Dùng LAN":current==Wireless?"Dùng Wi-Fi":
        current==Other?"Mạng khác":current==Offline?"Chưa có tuyến":"Chưa rõ tuyến";
}
}
