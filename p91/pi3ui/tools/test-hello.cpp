#ifndef PI3_FIELD_TEST
#error "Synthetic only"
#endif
#ifdef NDEBUG
#undef NDEBUG
#endif
#include "../camera-hello.h"
#include <cassert>
#include <cstdio>
#include <string>
namespace {
using namespace hello;
const std::string fixture=
 "<?xml version='1.0' encoding='UTF-8'?>"
 "<s:Envelope xmlns:s='http://www.w3.org/2003/05/soap-envelope'"
 " xmlns:d='http://schemas.xmlsoap.org/ws/2005/04/discovery'"
 " xmlns:w='http://schemas.xmlsoap.org/ws/2004/08/addressing'>"
 "<s:Header><w:Action>unused</w:Action></s:Header><s:Body>"
 "<d:Hello><w:EndpointReference><w:Address>"
 "urn:uuid:11815df2-70aa-431c-9012-abc12deff001"
 "</w:Address></w:EndpointReference>"
 "<d:Types xmlns:q='http://www.onvif.org/ver10/network/wsdl'> q:Other\tq:NetworkVideoTransmitter </d:Types>"
 "<d:XAddrs>ignored</d:XAddrs><d:MetadataVersion>1</d:MetadataVersion>"
 "</d:Hello></s:Body></s:Envelope>";
std::string replace(std::string v,const char*a,const char*b){
 auto pos=v.find(a);assert(pos!=v.npos);return v.replace(pos,strlen(a),b);
}
bool accepts(Part data){uint8_t id[16]{};return Soap{}.parse(data,id);}
void grammar(){
 assert(accepts(fixture));
 auto modern=replace(fixture,"http://schemas.xmlsoap.org/ws/2005/04/discovery",
                      "http://docs.oasis-open.org/ws-dd/ns/discovery/2009/01");
 assert(accepts(replace(modern,"http://schemas.xmlsoap.org/ws/2004/08/addressing","http://www.w3.org/2005/08/addressing")));
 assert(accepts(replace(fixture,"<w:Action>unused</w:Action>","<w:Action/>")));
 for(size_t i=0;i<fixture.size();i++)assert(!accepts(Part(fixture.data(),i)));
 assert(!accepts(fixture+fixture));
 assert(!accepts(std::string(Limit+1,' ')));
 assert(!accepts("<!DOCTYPE p>"+fixture));
 const char* invalid[][2]={
  {"<d:Hello>","<d:Probe>"},{"<s:Body>","<s:BodyX>"},{"urn:uuid:","urn:untrusted:"},
  {"abc12deff001","abc12deff00g"},{"2003/05/soap-envelope","2003/05/not-soap"},
  {"ver10/network/wsdl","ver10/network/wsdl/invalid"},
  {"q:NetworkVideoTransmitter","q:NetworkVideoTransmitterX"},
  {"q:NetworkVideoTransmitter","other:NetworkVideoTransmitter"},
  {"q:Other","q:NetworkVideoTransmitter"},{"<d:Hello>","<d:Hello><d:Types/>"},
  {"<d:Types ","<d:Types xmlns:q='invalid' "},{"<d:Hello>","<d:Hello><!--"},
  {"<d:Hello>","<d:Hello xmlns:d='wrong'>"},{"ignored","<![CDATA[anything]]>"},
  {"<d:Types ","<w:ReferenceParameters><d:Types "},{"</s:Body>","</s:Body><s:Body/>"},
  {"unused","<w:Action>nested</w:Action><s:Body/>"}
 };
 for(auto&pair:invalid)assert(!accepts(replace(fixture,pair[0],pair[1])));
 puts("PASS SOAP/Discovery namespaces, direct Hello Types and endpoint UUID, malformed and truncated packets");
}
constexpr uint32_t ip=0xc0a8014du;
void evidence(){
 Listener l;l.begin(2);assert(l.fd==-1&&!l.poll()&&!l.matches(ip));l.index=2;
 assert(!l.notice(1,Group,ip,fixture)&&!l.notice(2,ip,ip,fixture));
 for(unsigned addr:{0u,0x7f000001u,0xc0a801ffu,0xe0000001u,0x08080808u,0xa9fe0001u,0xa9feff01u})
  assert(!l.notice(2,Group,addr,fixture));
 assert(l.notice(2,Group,ip,fixture)&&!l.matches(ip+1)&&l.matches(ip));
 assert(!l.notice(2,Group,ip,fixture)&&l.matches(ip));
 assert(l.notice(2,Group,ip,replace(fixture,"abc12deff001","abc12deff002"))&&!l.matches(ip));
 assert(!l.notice(2,Group,ip,fixture)&&!l.matches(ip));
 l.begin(2);l.index=2;
 assert(l.notice(2,Group,ip,fixture)&&l.notice(2,Group,ip+1,fixture)&&!l.matches(ip));
 l.begin(2);l.index=2;
 assert(l.notice(2,Group,0xa9fe0101,fixture));l.stop();assert(l.matches(0xa9fe0101));
 l.begin(0);assert(!l.matches(0xa9fe0101));
 puts("PASS exact IPv4 correlation, repeated identity, conflict latch, link-local, stop and reset");
}
void metadata(){
 Listener l;l.index=4;
 sockaddr_in sender{};sender.sin_family=AF_INET;sender.sin_addr.s_addr=htonl(ip);sender.sin_port=htons(3702);
 msghdr msg{};msg.msg_namelen=sizeof sender;
 assert(!l.packet(msg,sender,fixture));
 alignas(cmsghdr) unsigned char buf[CMSG_SPACE(sizeof(in_pktinfo))]{};
 msg.msg_control=buf;msg.msg_controllen=sizeof buf;
 auto h=CMSG_FIRSTHDR(&msg);h->cmsg_level=IPPROTO_IP;h->cmsg_type=IP_PKTINFO;
 h->cmsg_len=CMSG_LEN(sizeof(in_pktinfo));
 in_pktinfo p{};p.ipi_ifindex=3;p.ipi_addr.s_addr=htonl(Group);
 memcpy(CMSG_DATA(h),&p,sizeof p);assert(!l.packet(msg,sender,fixture));
 p.ipi_ifindex=4;memcpy(CMSG_DATA(h),&p,sizeof p);
 assert(l.packet(msg,sender,fixture)&&l.matches(ip));
 msg.msg_flags=MSG_CTRUNC;assert(l.packet(msg,sender,fixture)&&!l.matches(ip));
 puts("PASS synthetic IP_PKTINFO, interface and multicast destination checks, truncated control invalidation");
}
}
int main(){grammar();evidence();metadata();}
