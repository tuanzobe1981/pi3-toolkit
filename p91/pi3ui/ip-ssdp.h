#pragma once
// Inside ipscan. Display-only reception of spontaneous IPv4 NOTIFY messages.
// No search request, response, DNS lookup or use of LOCATION, SERVER or USN as a label.
struct Beacons {
 Batch entries{};
 bool available[2]{};
 int fd=-1;
 static constexpr uint32_t Group=0xeffffffau;
 Ms expiry[Max]{},check=0;
 void stop(){
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
  if(fd>=0)::close(fd);
#endif
  fd=-1;
 }
 void clear(){
  stop();available[0]=available[1]=false;
  entries.count=0;entries.truncated=false;check=0;
 }
 void start(const Cache&c){
  clear();
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
  fd=::socket(AF_INET,SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);
  if(fd<0)return;
  sockaddr_in addr{};addr.sin_family=AF_INET;addr.sin_port=htons(1900);addr.sin_addr.s_addr=htonl(Group);
  int one=1;
  if(setsockopt(fd,SOL_SOCKET,SO_REUSEADDR,&one,sizeof one)<0||
     setsockopt(fd,IPPROTO_IP,IP_PKTINFO,&one,sizeof one)<0||
     ::bind(fd,reinterpret_cast<const sockaddr*>(&addr),sizeof addr)<0){stop();return;}
#ifdef IP_MULTICAST_ALL
  int zero=0;
  setsockopt(fd,IPPROTO_IP,IP_MULTICAST_ALL,&zero,sizeof zero);
#endif
  for(int t=0;t<2;t++){
   const auto&l=c.links[t];
   if(!l.online||!l.self||!l.mask||l.idx<=0)continue;
   ip_mreqn req{};req.imr_multiaddr=addr.sin_addr;req.imr_ifindex=l.idx;req.imr_address.s_addr=htonl(l.self);
   available[t]=setsockopt(fd,IPPROTO_IP,IP_ADD_MEMBERSHIP,&req,sizeof req)==0;
  }
  if(!available[0]&&!available[1])stop();
#else
  (void)c;
#endif
 }
 void removeAt(int i){
  int last=--entries.count;
  if(i!=last){entries.records[i]=entries.records[last];expiry[i]=expiry[last];}
 }
 static bool typeIs(const char*nt,const char*type){
  constexpr char prefix[]="urn:schemas-upnp-org:device:";
  if(strncasecmp(nt,prefix,sizeof prefix-1))return false;
  nt+=sizeof prefix-1;
  size_t k=strlen(type);
  if(strncasecmp(nt,type,k)||nt[k]!=':')return false;
  nt+=k+1;return *nt>='1'&&*nt<='9'&&strspn(nt,"0123456789")==strlen(nt);
 }
 // Host-order addresses. Source and destination must come from the kernel.
 bool observe(const Cache&c,Ms now,int index,uint32_t dest,uint32_t source,const char*data,size_t n){
  if(index<=0||dest!=Group||!data||n>4096||n<21)return false;
  int tab=-1;
  for(int t=0;t<2;t++)if(available[t]&&c.links[t].idx==index)tab=t;
  if(tab<0||!c.links[tab].local(source)||c.links[1-tab].self==source)return false;
  constexpr char first[]="NOTIFY * HTTP/1.1\r\n";
  if(memcmp(data,first,sizeof first-1)||memcmp(data+n-4,"\r\n\r\n",4)||memchr(data,0,n))return false;
  char buf[4097];memcpy(buf,data,n);buf[n]=0;
  char *host=nullptr,*nt=nullptr,*nts=nullptr,*usn=nullptr,*age=nullptr;
  char*p=buf+sizeof first-1;
  for(int lines=0;p!=buf+n-2;lines++){
   if(lines>=48)return false;
   char*end=strstr(p,"\r\n");if(!end||end==p||end-p>1024)return false;
   *end=0;
   char*val=strchr(p,':');if(!val||val==p)return false;
   *val++=0;
   if(strspn(p,"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.-_")!=strlen(p))return false;
   while(*val==' '||*val=='\t')++val;
   for(char*k=val;*k;k++)if((unsigned(*k)<32&&*k!='\t')||*k==127)return false;
   char*last=end;while(last>val&&(last[-1]==' '||last[-1]=='\t'))*--last=0;
   char**field=!strcasecmp(p,"host")?&host:!strcasecmp(p,"nt")?&nt:!strcasecmp(p,"nts")?&nts:
               !strcasecmp(p,"usn")?&usn:!strcasecmp(p,"cache-control")?&age:nullptr;
   if(field){if(*field||!*val)return false;*field=val;}
   p=end+2;
  }
  if(!host||strcmp(host,"239.255.255.250:1900")||!nt||!nts||!usn||
     strncasecmp(usn,"uuid:",5)||!usn[5]||strpbrk(usn," \t")||strpbrk(nt," \t"))return false;
  if(!strncasecmp(nt,"uuid:",5)){
   if(strcasecmp(nt,usn))return false;
  }else{
   if(strcasecmp(nt,"upnp:rootdevice")&&(strncasecmp(nt,"urn:",4)||!nt[4]))return false;
   char*sep=strstr(usn,"::");if(!sep||sep<=usn+5||strcasecmp(sep+2,nt))return false;
  }
  Notice*old=entries.lookup(tab,source);
  // The display aggregates all notifications per interface and address. On
  // withdrawal, discard this SSDP hint only. Other origins remain independent.
  if(!strcasecmp(nts,"ssdp:byebye")){
   if(!old)return false;
   removeAt(int(old-entries.records));return true;
  }
  if(strcasecmp(nts,"ssdp:alive")||!age||strncasecmp(age,"max-age",7))return false;
  age+=7;age+=strspn(age," \t");if(*age!='=')return false;
  ++age;age+=strspn(age," \t");
  size_t digits=strspn(age,"0123456789");
  if(!digits||digits>9||age[digits])return false;
  unsigned long ttl=strtoul(age,nullptr,10);if(!ttl)return false;
  if(ttl>60)ttl=60;
  Notice hint{};hint.addr=source;hint.tab=tab;hint.source=Beacon;
  if(typeIs(nt,"Printer"))strcpy(hint.kind,"Máy in");
  else if(typeIs(nt,"MediaRenderer")||typeIs(nt,"MediaServer"))strcpy(hint.kind,"Phát đa phương tiện");
  else if(typeIs(nt,"InternetGatewayDevice"))strcpy(hint.kind,"Router");
  bool wasLimited=entries.truncated,changed=!old||(!*old->kind&&*hint.kind);
  entries.add(hint);
  auto*record=entries.lookup(tab,source);
  if(!record)return wasLimited!=entries.truncated;
  expiry[record-entries.records]=now+ttl*1000;
  return changed;
 }
 bool pump(const Cache&c,Ms now){
  bool changed=false;
  for(int i=entries.count-1;i>=0;--i){
   const auto&r=entries.records[i];
   if(now>=expiry[i]||!c.links[r.tab].local(r.addr)||r.addr==c.links[1-r.tab].self){
    removeAt(i);changed=true;
   }
  }
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
  if(fd<0||now<check)return changed;
  check=now+80;
  for(int i=0;i<6;i++){
   char data[4096];iovec io{data,sizeof data};sockaddr_in src{};
   alignas(cmsghdr) unsigned char control[CMSG_SPACE(sizeof(in_pktinfo))]{};
   msghdr msg{};msg.msg_name=&src;msg.msg_namelen=sizeof src;
   msg.msg_iov=&io;msg.msg_iovlen=1;msg.msg_control=control;msg.msg_controllen=sizeof control;
   ssize_t n=recvmsg(fd,&msg,MSG_DONTWAIT);
   if(n<0){
    if(errno==EINTR)continue;
    if(errno!=EAGAIN&&errno!=EWOULDBLOCK){stop();available[0]=available[1]=false;changed=true;}
    break;
   }
   if((msg.msg_flags&(MSG_TRUNC|MSG_CTRUNC))||msg.msg_namelen<sizeof src||src.sin_family!=AF_INET)continue;
   for(auto*h=CMSG_FIRSTHDR(&msg);h;h=CMSG_NXTHDR(&msg,h)){
    if(h->cmsg_level!=IPPROTO_IP||h->cmsg_type!=IP_PKTINFO||h->cmsg_len<CMSG_LEN(sizeof(in_pktinfo)))continue;
    in_pktinfo info{};memcpy(&info,CMSG_DATA(h),sizeof info);
    changed|=observe(c,now,info.ipi_ifindex,ntohl(info.ipi_addr.s_addr),ntohl(src.sin_addr.s_addr),data,size_t(n));
    break;
   }
  }
#endif
  return changed;
 }
};
