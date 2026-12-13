#pragma once
// Included inside namespace ipscan. Display-only additions, never an approval
// for the direct cable watcher, device launch or trusted inventory.
enum Origin {Announced=1,Leased=2,Beacon=4};
struct Notice {
 uint32_t addr=0;
 int tab=0;
 unsigned source=0;
 char name[64]{},kind[32]{};
 uint8_t mac[6]{};
 uint16_t ports[12]{};
 void services(char (&out)[128])const{
  const char*keys[]={"IPP","IPPS","LPR","Print","SMB","SSH","RDP","HTTP","HTTPS","RTSP","AirPlay","Cast"};
  out[0]=0;
  for(unsigned k=0;k<12;k++)if(ports[k]){
   char token[24];snprintf(token,sizeof token,"%s%s %u",out[0]?", ":"",keys[k],unsigned(ports[k]));
   if(strlen(out)+strlen(token)>=128)break;
   strcat(out,token);
  }
 }
};
struct Batch {
 Notice records[Max]{};
 int count=0;
 bool truncated=false;
 static bool label(const char*s){
  size_t len=strlen(s);
  return len&&len<64&&strspn(s,"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_.")==len;
 }
 Notice* lookup(int tab,uint32_t ip){
  for(int i=0;i<count;i++)if(records[i].tab==tab&&records[i].addr==ip)return records+i;
  return nullptr;
 }
 void add(const Notice&n){
  auto*old=lookup(n.tab,n.addr);
  if(old){
   if(*n.name&&(!*old->name||n.source==Announced))strcpy(old->name,n.name);
   if(*n.kind&&!*old->kind)strcpy(old->kind,n.kind);
   if(n.source==Leased)memcpy(old->mac,n.mac,6);
   for(int i=0;i<12;i++)if(n.ports[i])old->ports[i]=n.ports[i];
   old->source|=n.source;return;
  }
  if(count==Max){truncated=true;return;}
  records[count++]=n;
 }
 void avahi(char*line,const Cache&c){
  if(strncmp(line,"=;",2))return;
  char*part[10]={line};
  for(int i=1;i<10;i++){
   auto*split=strchr(part[i-1],';');if(!split)return;
   *split=0;part[i]=split+1;
  }
  if(strcmp(part[2],"IPv4")||strcmp(part[5],"local"))return;
  Notice n{};n.source=Announced;
  if(!strcmp(part[1],"wlan0"))n.tab=1;
  else if(strcmp(part[1],"eth0"))return;
  in_addr a{};
  if(inet_pton(AF_INET,part[7],&a)!=1)return;
  n.addr=ntohl(a.s_addr);
  if(!c.links[n.tab].local(n.addr)||n.addr==c.links[1-n.tab].self)return;
  const char*type=part[4];
  size_t tl=strlen(type);
  if(tl<7||tl>63||*type!='_'||(strcmp(type+tl-5,"._tcp")&&strcmp(type+tl-5,"._udp")))return;
  if(!strcmp(type,"_ipp._tcp")||!strcmp(type,"_ipps._tcp")||!strcmp(type,"_printer._tcp")||
     !strcmp(type,"_pdl-datastream._tcp"))strcpy(n.kind,"Máy in");
  else if(!strcmp(type,"_googlecast._tcp")||!strcmp(type,"_airplay._tcp"))strcpy(n.kind,"Phát đa phương tiện");
  else if(!strcmp(type,"_workstation._tcp"))strcpy(n.kind,"Máy tính?");
  const char*ports[]={"_ipp._tcp","_ipps._tcp","_printer._tcp","_pdl-datastream._tcp","_smb._tcp","_ssh._tcp","_rdp._tcp","_http._tcp","_https._tcp","_rtsp._tcp","_airplay._tcp","_googlecast._tcp"};
  if(*part[8]&&strlen(part[8])<=5&&strspn(part[8],"0123456789")==strlen(part[8])){
   int port=atoi(part[8]);if(port>0&&port<65536)for(int i=0;i<12;i++)if(!strcmp(ports[i],type))n.ports[i]=uint16_t(port);
  }
  char*host=part[6];size_t len=strlen(host);
  if(len&&host[len-1]=='.')host[--len]=0;
  if(len>6&&!strcasecmp(host+len-6,".local")){
   host[len-6]=0;if(label(host))strcpy(n.name,host);
  }
  // The TXT record and human-readable service instance can contain private data.
  // Neither is used. No advertised port is taken as proof of an open service.
  add(n);
 }
 void lease(const char*line,const Cache&c,int tab,unsigned long long now){
  char mac[18]{},ip[16]{},host[64]{};
  unsigned long long until=0;
  if(tab<0||tab>1||now<1609459200ull||sscanf(line,"%19llu %17s %15s %63s",&until,mac,ip,host)!=4||
     until<=now||strlen(mac)!=17)return;
  Notice n{};n.source=Leased;n.tab=tab;
  in_addr a{};if(inet_pton(AF_INET,ip,&a)!=1)return;
  n.addr=ntohl(a.s_addr);
  if(!c.links[tab].local(n.addr)||n.addr==c.links[1-tab].self)return;
  for(int j=0;j<6;j++){
   if(j&&mac[3*j-1]!=':')return;
   char h[]={mac[3*j],mac[3*j+1],0};
   if(strspn(h,"abcdefABCDEF0123456789")!=2)return;
   n.mac[j]=uint8_t(strtoul(h,nullptr,16));
  }
  if((n.mac[0]&1)||!memcmp(n.mac,"\0\0\0\0\0\0",6))return;
  if(label(host))strcpy(n.name,host);
  add(n);
 }
 void merge(Cache&c)const{
  for(int i=0;i<count;i++){
   const auto&n=records[i];auto&l=c.links[n.tab];if(!l.local(n.addr))continue;
   int k=0;while(k<l.count&&l.rows[k].addr<n.addr)++k;
   if(k<l.count&&l.rows[k].addr==n.addr)continue; // kernel MAC always wins
   if(l.count==Max){l.limited=true;continue;}
   for(int j=l.count;j>k;--j)l.rows[j]=l.rows[j-1];
   Peer p{};p.addr=n.addr;
   if(n.source&Leased)memcpy(p.mac,n.mac,6);
   l.rows[k]=p;++l.count;
  }
 }
};
struct Identity {
 int index[2]{};
 uint32_t address[2]{},mask[2]{},gw[2]{};
 void set(const Cache&c){
  for(int i=0;i<2;i++){
   auto&l=c.links[i];index[i]=l.online?l.idx:0;address[i]=l.self;mask[i]=l.mask;gw[i]=l.gateway;
  }
 }
 bool matches(const Cache&c)const{
  Identity that{};that.set(c);
  for(int i=0;i<2;i++)if(index[i]!=that.index[i]||address[i]!=that.address[i]||
      mask[i]!=that.mask[i]||gw[i]!=that.gw[i])return false;
  return true;
 }
};
#include "ip-ssdp.h"
struct Browser {
 Beacons ads{};
 const char*reason="idle";
 int exitCode=-1,files[2]{},arp[2]{};
 bool eof=false,active=false,listening=false,hasRun=false;
 Ms began=0,elapsed=0,lastSec=0;
 int remaining(Ms now)const{return active&&now<began+60000?int((began+60999-now)/1000):0;}
 void begin(Ms now){clear();active=hasRun=true;began=now;lastSec=now/1000;}
 void save(){
  for(int i=0;i<pending.count;i++)shown.add(pending.records[i]);
  shown.truncated|=pending.truncated;
 }
 void finish(Ms now,const char*why){
  save();stop();complete=true;reason=why;failed=strcmp(why,"ok")!=0;elapsed=now>=started?now-started:0;
 }
 void halt(Ms now){
  if(busy())finish(now,"truncated");
  ads.stop();active=false;
 }
 bool limited()const{return shown.truncated||leases.truncated||ads.entries.truncated;}
 static int count(const Batch&b,int tab){
  int n=0;for(int i=0;i<b.count;i++)if(b.records[i].tab==tab)++n;return n;
 }
 Batch shown{},pending{},leases{};Identity identity{};
 char buf[4097]{};size_t used=0,total=0;
 bool discard=false,failed=false,complete=false;
 int fd=-1;pid_t pid=-1;
 Ms deadline=0,next=0,started=0,check=0;
 bool busy()const{return fd>=0;}
 void stop(){
  if(fd>=0){::close(fd);fd=-1;}
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
  if(pid>0){
   int status=0;
   pid_t result;do{result=waitpid(pid,&status,WNOHANG);}while(result<0&&errno==EINTR);
   if(result==0){
    kill(pid,SIGKILL);
    while(waitpid(pid,&status,0)<0&&errno==EINTR){}
   }
  }
#endif
  pid=-1;
 }
 void clear(){
  stop();shown.count=pending.count=leases.count=0;
  shown.truncated=pending.truncated=leases.truncated=false;
  ads.clear();active=hasRun=listening=eof=false;files[0]=files[1]=arp[0]=arp[1]=0;
  exitCode=-1;reason="idle";elapsed=began=next=started=check=0;used=total=0;failed=complete=discard=false;
  identity=Identity{};memset(buf,0,sizeof buf);
 }
 void line(char ch,const Cache&c){
  if(ch=='\n'){
   buf[used]=0;if(!discard)pending.avahi(buf,c);else pending.truncated=true;
   used=0;discard=false;
  }else if(!ch||used>=sizeof buf-1)discard=true;
  else if(!discard)buf[used++]=ch;
 }
 void start(Ms now){
  if(busy()||now<next)return;
  started=now;next=now+15000;exitCode=-1;eof=false;pending.count=0;pending.truncated=false;
  used=total=0;discard=false;
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
  int pipefd[2];
  if(pipe2(pipefd,O_CLOEXEC)){finish(now,"pipe");return;}
  pid=fork();
  if(pid==0){
   ::close(pipefd[0]);
   int nullfd=::open("/dev/null",O_RDWR|O_CLOEXEC);
   if(nullfd<0||dup2(nullfd,0)<0||dup2(nullfd,2)<0||dup2(pipefd[1],1)<0)_exit(126);
   if(geteuid()==0&&(setgroups(0,nullptr)||setgid(65534)||setuid(65534)))_exit(126);
   char binary[]="/usr/bin/avahi-browse",flags[]="-aprtkl",option[]="-d",domain[]="local";
   char lc[]="LC_ALL=C.UTF-8",path[]="PATH=/usr/bin:/bin";
   char*args[]={binary,flags,option,domain,nullptr};char*env[]={lc,path,nullptr};
   execve(binary,args,env);_exit(127);
  }
  ::close(pipefd[1]);fd=pipefd[0];
  if(pid<0||fcntl(fd,F_SETFL,O_NONBLOCK)<0){finish(now,pid<0?"fork":"setup");return;}
  deadline=now+11000;check=now;
#endif
 }
 bool pump(const Cache&c,Ms now){
  if(!active)return false;
  if(now>=began+60000){halt(now);return true;}
  if(!identity.matches(c)){clear();reason="changed";return true;}
  bool visible=ads.pump(c,now);
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
  if(!busy()||now<check)return visible;
  check=now+70;
  char chunk[4096];
  const int old=pending.count;
  for(int i=0;!eof&&i<4;i++){
   ssize_t n=::read(fd,chunk,sizeof chunk);
   if(n<0&&(errno==EAGAIN||errno==EINTR))break;
   if(n<0){finish(now,"read");return true;}
   if(n==0){eof=true;break;}
   total+=size_t(n);
   if(total>262144){pending.truncated=true;finish(now,"limit");return true;}
   for(ssize_t j=0;j<n;j++)line(chunk[j],c);
  }
  if(old!=pending.count){save();visible=true;}
  if(now>=deadline&&!eof){finish(now,"timeout");return true;}
  if(!eof)return visible;
  int status=0;pid_t child=waitpid(pid,&status,WNOHANG);
  if(child<0&&errno==EINTR&&now<deadline)return visible;
  if(child<0){finish(now,"wait");return true;}
  if(!child){if(now<deadline)return visible;finish(now,"timeout");return true;}
  pid=-1;
  if(WIFEXITED(status))exitCode=WEXITSTATUS(status);
  finish(now,exitCode<0?"signal":exitCode==126?"setup":exitCode==127?"missing":exitCode?"exit":
         used||discard||pending.truncated?"truncated":"ok");
  return true;
#else
  return visible;
#endif
 }
 void localLeases(const Cache&c){
  files[0]=files[1]=0;leases.count=0;leases.truncated=false;
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
  const char*paths[]={"/var/lib/pi3ui/dhcp-eth0.leases","/var/lib/pi3ui/dhcp-wlan0.leases",
      "/var/lib/NetworkManager/dnsmasq-eth0.leases","/var/lib/NetworkManager/dnsmasq-wlan0.leases"};
  auto now=time(nullptr);
  if(now<1609459200)return;
  for(int i=0;i<4;i++){
   if(!c.links[i%2].online)continue;
   int f=::open(paths[i],O_CLOEXEC|O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
   if(f<0)continue;
   struct stat st{};
   if(fstat(f,&st)||!S_ISREG(st.st_mode)||st.st_nlink!=1||st.st_uid||
      (st.st_mode&0022)||st.st_size<=0||st.st_size>131072||
      (i<2&&(st.st_mtime>now+60||now-st.st_mtime>600))){::close(f);continue;}
   FILE*file=fdopen(f,"r");if(!file){::close(f);continue;}
   ++files[i%2];char data[1024];
   for(int k=0;k<512&&fgets(data,sizeof data,file);k++){
    if(!strchr(data,'\n'))break;
    leases.lease(data,c,i%2,now);
   }
   fclose(file);
  }
#else
  (void)c;
#endif
 }
 void sync(Cache&c,Ms now,bool withAds=true){
  if(!hasRun)begin(now);
  if(!identity.matches(c)){
   bool startedBefore=active;Ms original=began;
   clear();active=startedBefore;hasRun=true;began=original;identity.set(c);
  }
  if(active&&!remaining(now))halt(now);
  for(int i=0;i<2;i++)arp[i]=c.links[i].count;
  if(active){
   if((c.links[0].online&&c.links[0].self)||(c.links[1].online&&c.links[1].self)){
    if(withAds&&!listening){ads.start(c);listening=true;}
    start(now);
   }else reason="no_link";
  }
  localLeases(c);leases.merge(c);shown.merge(c);ads.entries.merge(c);
 }
 const Notice* info(int tab,const Peer&p){
  if(auto*n=shown.lookup(tab,p.addr))return n;
  auto*n=leases.lookup(tab,p.addr);
  if(n&&(!p.state||!memcmp(p.mac,n->mac,6)))return n;
  return ads.entries.lookup(tab,p.addr);
 }
};
static Browser browser;
