#pragma once
#include <arpa/inet.h>
#include <errno.h>
#include <net/if.h>
#include <stdint.h>
#include <string.h>
#include <string_view>
#include <sys/socket.h>
#include <unistd.h>

// Optional display hint only. No WS-Discovery requests, remote addresses from
// XML, automatic profile selection, credentials, file or network callbacks.
namespace hello {
using Part=std::string_view;
constexpr uint32_t Group=0xeffffffau;
constexpr size_t Limit=8192;
inline bool space(char c){return c==' '||c=='\n'||c=='\r'||c=='\t';}
inline void skip(Part&s){while(!s.empty()&&space(s.front()))s.remove_prefix(1);}
inline Part trim(Part s){skip(s);while(!s.empty()&&space(s.back()))s.remove_suffix(1);return s;}
inline bool take(Part&s,char c){
 if(s.empty()||s.front()!=c)return false;
 s.remove_prefix(1);return true;
}
inline bool letter(char c){return (c>='a'&&c<='z')||(c>='A'&&c<='Z')||c=='_';}
inline bool validName(Part s){
 if(s.empty()||s.size()>96||!letter(s.front()))return false;
 for(char c:s)if(!letter(c)&&!(c>='0'&&c<='9')&&c!='.'&&c!='-')return false;
 return true;
}
struct QName{Part prefix,local;};
inline bool name(Part&s,QName&q){
 size_t n=s.find_first_of(" \t\r\n=/>");
 Part token=s.substr(0,n);s.remove_prefix(token.size());
 size_t sep=token.find(':');
 if(sep==Part::npos)q={{},token};
 else {
  q={token.substr(0,sep),token.substr(sep+1)};
  if(!validName(q.prefix))return false;
 }
 return validName(q.local);
}
inline bool uuid(Part s,uint8_t*out){
 if(s.size()!=45||s.substr(0,9)!="urn:uuid:")return false;
 bool any=false;unsigned hex=0;
 for(unsigned i=0;i<36;i++){
  char c=s[9+i];
  if(i==8||i==13||i==18||i==23){if(c!='-')return false;continue;}
  unsigned v;
  if(c>='0'&&c<='9')v=c-'0';
  else if(c>='a'&&c<='f')v=c-'a'+10;
  else if(c>='A'&&c<='F')v=c-'A'+10;
  else return false;
  if(hex&1)out[hex/2]|=uint8_t(v);else out[hex/2]=uint8_t(v<<4);
  any|=v!=0;++hex;
 }
 return any;
}
// Restricted, non-recursive SOAP subset. No DTD, entity expansion, CDATA,
// comments or processing instructions. Prefixes resolve in their local scope.
struct Soap {
 enum Kind {Root,Envelope,Header,Body,Hello,Endpoint,Address,Types,Other};
 struct Frame{QName tag;Kind kind;int mark;};
 struct NS{Part prefix,uri;};
 NS ns[48]{};
 Frame stack[13]{};
 int depth=0,used=0;
 Part discovery{},addressing{};
 bool envelope=false,header=false,body=false,hello=false,epr=false,identity=false,types=false,video=false;
 Part lookup(Part p)const{
  for(int j=used-1;j>=0;j--)if(ns[j].prefix==p)return ns[j].uri;
  return {};
 }
 bool attributes(Part&s,int mark){
  QName seen[48];int count=0;
  while(!s.empty()&&space(s.front())){
   skip(s);if(s.empty()||s.front()=='/'||s.front()=='>')break;
   QName attr;
   if(count>=48||!name(s,attr))return false;
   for(int i=0;i<count;i++)if(seen[i].prefix==attr.prefix&&seen[i].local==attr.local)return false;
   seen[count++]=attr;
   skip(s);if(!take(s,'='))return false;
   skip(s);if(s.empty()||(s.front()!='"'&&s.front()!=39))return false;
   char quote=s.front();s.remove_prefix(1);
   size_t n=s.find(quote);if(n==Part::npos)return false;
   Part val=s.substr(0,n);s.remove_prefix(n+1);
   if(val.find('<')!=Part::npos)return false;
   if(attr.prefix=="xmlns"||(attr.prefix.empty()&&attr.local=="xmlns")){
    Part p=attr.prefix.empty()?Part{}:attr.local;
    if(used>=48||p=="xmlns"||p=="xml"||val.empty()||val.find('&')!=Part::npos)return false;
    for(int j=mark;j<used;j++)if(ns[j].prefix==p)return false;
    ns[used++]={p,val};
   }
  }
  return true;
 }
 bool start(Frame&f,Kind parent){
  Part uri=lookup(f.tag.prefix),local=f.tag.local;
  if(uri.empty()&&!f.tag.prefix.empty())return false;
  bool soap=uri=="http://www.w3.org/2003/05/soap-envelope";
  bool wsd=uri=="http://schemas.xmlsoap.org/ws/2005/04/discovery"||
           uri=="http://docs.oasis-open.org/ws-dd/ns/discovery/2009/01";
  bool wsa=uri=="http://schemas.xmlsoap.org/ws/2004/08/addressing"||
           uri=="http://www.w3.org/2005/08/addressing";
  if(parent==Root){
   if(!soap||local!="Envelope"||envelope)return false;
   envelope=true;f.kind=Envelope;
  }else if(parent==Envelope){
   if(!soap||body)return false;
   if(local=="Body"){body=true;f.kind=Body;}
   else if(local=="Header"&&!header){header=true;f.kind=Header;}
   else return false;
  }else if(parent==Body){
   if(!wsd||local!="Hello"||hello)return false;
   hello=true;discovery=uri;f.kind=Hello;
  }else if(parent==Hello&&local=="Types"){
   if(types||uri!=discovery)return false;
   types=true;f.kind=Types;
  }else if(parent==Hello&&local=="EndpointReference"){
   if(epr||!wsa)return false;
   epr=true;addressing=uri;f.kind=Endpoint;
  }else if(parent==Endpoint&&local=="Address"){
   if(identity||uri!=addressing)return false;
   identity=true;f.kind=Address;
  }else if(parent==Address||parent==Types||local=="Hello"||local=="Body"||local=="Envelope")return false;
  else f.kind=Other;
  return true;
 }
 bool content(Kind k,Part s,uint8_t*out){
  s=trim(s);
  if(k==Address)return uuid(s,out);
  if(k!=Types)return s.empty()||k==Other;
  while(!s.empty()){
   QName q;
   if(!name(s,q))return false;
   Part uri=lookup(q.prefix);
   if(uri.empty()&&!q.prefix.empty())return false;
   if(q.local=="NetworkVideoTransmitter"){
    if(video||uri!="http://www.onvif.org/ver10/network/wsdl")return false;
    video=true;
   }
   if(!s.empty()&&!space(s.front()))return false;
   skip(s);
  }
  return video;
 }
 bool parse(Part s,uint8_t*out){
  if(s.empty()||s.size()>Limit)return false;
  for(char c:s)if((unsigned char)c<32&&!space(c))return false;
  if(s.substr(0,3)=="\xef\xbb\xbf")s.remove_prefix(3);
  skip(s);
  if(s.substr(0,6)=="<?xml "){
   size_t n=s.find("?>");
   if(n==Part::npos||n>120||s.substr(2,n-2).find_first_of("<>")!=Part::npos)return false;
   s.remove_prefix(n+2);
  }
  unsigned nodes=0;
  while(!s.empty()){
   auto n=s.find('<');
   if(n==Part::npos)break;
   Kind parent=depth?stack[depth-1].kind:Root;
   if(!content(parent,s.substr(0,n),out))return false;
   s.remove_prefix(n+1);
   if(take(s,'/')){
    QName q;
    if(!depth||!name(s,q))return false;
    Frame&f=stack[--depth];
    if(f.tag.local!=q.local||f.tag.prefix!=q.prefix)return false;
    used=f.mark;skip(s);if(!take(s,'>'))return false;
   }else{
    if(depth>=12||++nodes>96)return false;
    Frame&f=stack[depth];f.mark=used;
    if(!name(s,f.tag)||!attributes(s,f.mark)||!start(f,parent))return false;
    bool empty=take(s,'/');
    if(!take(s,'>'))return false;
    if(empty){if(!content(f.kind,{},out))return false;used=f.mark;}
    else ++depth;
   }
  }
  return !depth&&trim(s).empty()&&body&&hello&&epr&&identity&&types&&video;
 }
};
inline bool local(uint32_t ip){
 if((ip&255)==0||(ip&255)==255)return false;
 return ip>>24==10||ip>>20==0xac1||ip>>16==0xc0a8||(ip>=0xa9fe0100&&ip<=0xa9fefeff);
}
struct Listener {
 int fd=-1,index=0;
 unsigned count=0;
 uint32_t source=0;
 uint8_t id[16]{};
 bool ambiguous=false;
 Listener()=default;
 Listener(const Listener&)=delete;
 Listener&operator=(const Listener&)=delete;
 ~Listener(){stop();}
 void stop(){if(fd>=0)close(fd);fd=-1;index=0;}
 void begin(int verifiedEth0Index){
  stop();ambiguous=false;source=count=0;memset(id,0,sizeof id);
#if !defined(PI3UI_FAKE_SPI) && !defined(PI3_FIELD_TEST)
  if(verifiedEth0Index<=0||if_nametoindex("eth0")!=unsigned(verifiedEth0Index))return;
  fd=socket(AF_INET,SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK,IPPROTO_UDP);
  if(fd<0)return;
  index=verifiedEth0Index;
  int on=1,off=0,capacity=65536;
  sockaddr_in addr{};addr.sin_family=AF_INET;addr.sin_port=htons(3702);addr.sin_addr.s_addr=htonl(Group);
  ip_mreqn req{};req.imr_multiaddr=addr.sin_addr;req.imr_ifindex=index;
  if(setsockopt(fd,SOL_SOCKET,SO_BINDTODEVICE,"eth0",5)||
     setsockopt(fd,SOL_SOCKET,SO_REUSEADDR,&on,sizeof on)||
     setsockopt(fd,SOL_SOCKET,SO_RCVBUF,&capacity,sizeof capacity)||
     setsockopt(fd,SOL_SOCKET,SO_RXQ_OVFL,&on,sizeof on)||
     setsockopt(fd,IPPROTO_IP,IP_PKTINFO,&on,sizeof on)||
     setsockopt(fd,IPPROTO_IP,IP_MULTICAST_ALL,&off,sizeof off)||
     bind(fd,reinterpret_cast<sockaddr*>(&addr),sizeof addr)||
     setsockopt(fd,IPPROTO_IP,IP_ADD_MEMBERSHIP,&req,sizeof req))stop();
#else
  (void)verifiedEth0Index;
#endif
 }
 bool matches(uint32_t ip)const{return !ambiguous&&source&&source==ip;}
 bool reject(){
  bool change=source&&!ambiguous;
  ambiguous=true;stop();return change;
 }
 bool notice(int link,uint32_t dst,uint32_t src,Part payload){
  if(ambiguous||index<=0||index!=link||dst!=Group||!local(src))return false;
  uint8_t who[16]{};
  if(!Soap{}.parse(payload,who))return false;
  if(source){
   if(source!=src||memcmp(id,who,sizeof id))return reject();
   return false;
  }
  source=src;memcpy(id,who,sizeof id);return true;
 }
 bool packet(msghdr&msg,const sockaddr_in&sender,Part data){
  if(msg.msg_flags&(MSG_TRUNC|MSG_CTRUNC))return reject();
  if(msg.msg_namelen!=sizeof sender||sender.sin_family!=AF_INET||!sender.sin_port)return false;
  int link=0;uint32_t dst=0;
  for(auto*c=CMSG_FIRSTHDR(&msg);c;c=CMSG_NXTHDR(&msg,c)){
   if(c->cmsg_level==SOL_SOCKET&&c->cmsg_type==SO_RXQ_OVFL)return reject();
   if(c->cmsg_level!=IPPROTO_IP||c->cmsg_type!=IP_PKTINFO)continue;
   if(link||c->cmsg_len!=CMSG_LEN(sizeof(in_pktinfo)))return reject();
   in_pktinfo pkt{};memcpy(&pkt,CMSG_DATA(c),sizeof pkt);
   link=pkt.ipi_ifindex;dst=ntohl(pkt.ipi_addr.s_addr);
  }
  return notice(link,dst,ntohl(sender.sin_addr.s_addr),data);
 }
 bool poll(){
  if(fd<0)return false;
  bool change=false;
  for(int i=0;i<4&&fd>=0;i++){
   char data[Limit];alignas(cmsghdr) char control[128]{};
   iovec iov{data,sizeof data};sockaddr_in src{};msghdr msg{};
   msg.msg_name=&src;msg.msg_namelen=sizeof src;msg.msg_iov=&iov;msg.msg_iovlen=1;
   msg.msg_control=control;msg.msg_controllen=sizeof control;
   ssize_t n=recvmsg(fd,&msg,MSG_DONTWAIT);
   if(n<0){
    if(errno==EAGAIN||errno==EWOULDBLOCK||errno==EINTR)break;
    return reject()||change;
   }
   if(++count>96||n>ssize_t(Limit))return reject()||change;
   change|=packet(msg,src,{data,size_t(n)});
  }
  return change;
 }
};
}
