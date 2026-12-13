// Synthetic local records only. Test build cannot open system OUI files.
#ifndef PI3_FIELD_TEST
#define PI3_FIELD_TEST
#endif
#include "ip-catalog.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>

namespace {
using catalog::Lookup;
constexpr uint8_t mac[6]={0xA0,0xB1,0xC2,0xD3,0xE4,0xF5};
constexpr uint8_t next[6]={0x00,0x01,0x02,0x01,0x03,0x04};
void found(const char*src,const char*company,const char*type=""){
 for(size_t k=0;k<=strlen(src);++k){
  Lookup l;l.select(mac);assert(l.busy());
  bool hit=l.feed(src,k);
  l.select(mac); // Same selection during a refresh must not reset parsing.
  hit=l.feed(src+k,strlen(src)-k)||hit;
  assert(hit&&!l.busy());
  assert(!strcmp(l.vendor(),company)&&!strcmp(l.kind(),type));
  l.select(mac);assert(!l.busy()&&!strcmp(l.vendor(),company));
  l.select(next);assert(l.busy()&&!*l.vendor()&&!*l.kind());
  assert(!l.feed(src,strlen(src)));
  l.clear();assert(!l.busy()&&!*l.vendor());
 }
}
void rejected(const char *src){
 Lookup l;l.select(mac);
 assert(!l.feed(src,strlen(src))&&!*l.vendor());
 assert(l.step()&&!l.busy()&&!l.step());
}
}
int main(){
 found("  A0-B1-C2   (hex)\t\tExample Inc.\r\n","Example Inc. ?");
 found("a0b1c2     (base 16)  Máy tính thử nghiệm\n","Máy tính thử nghiệm ?");
 found("A0B1C2 Sample Epson Corp.\n","Sample Epson Corp. ?","Máy in / máy chiếu?");
 found("# comment\nA0:B1:C2\tShort\tSample Imaging Inc.\n","Sample Imaging Inc. ?");
 found("A0:B1:C2/24\tShort\tExample Company # note\n","Example Company ?");
 found("A0B1C2D\tOrganization\n","Organization ?");
 found("MA-L,A0B1C2,\"Example, \"\"Labs\"\"\",Address\n","Example, \"Labs\" ?");
 found("MA-M,A0B1C2D,Switch Maker,Address\n","Switch Maker ?");
 found("MA-S,A0B1C2D3E,Sample Hikvision Corp,Address\n","Sample Hikvision Corp ?","Camera / đầu ghi?");
 found("A0B1C2 IEEE Registration Authority\nA0B1C2  PRIVATE\nA0B1C2 ZKTeco\n","ZKTeco ?","Chấm công / ra vào?");
 found("A0B1C2 NotDahuaTech\n","NotDahuaTech ?");
 for(auto s:{"A0B1C Lab\n","A0B1C3 Lab\n","A0B1C2\n","A0B1C2 X\x01\n","A0B1C2 X\xf0\x80\x80\x80\n",
             "A0B1C2 X\xe2\x80\xae\n","A0B1C2 X\xc0\x80\n","A0B1C2 X\xed\xa0\x80\n","A0B1C2 X\xf4\x90\x80\x80\n",
             "A0B1C2 X\xc2\n","A0B1C2 G\xe1\xba\n","A0:B1-C2 Lab\n","A0-B1:C2 Lab\n",
             "A0B1C2E Lab\n","A0B1C2D3F Lab\n","MA-L,A0B1C2D,Lab\n","MA-M,A0B1C2,Lab\n",
             "MA-S,A0B1C2D3E,\"Invalid,Address\n","A0:B1:C2/28 Bad\n","A0:B1:C2: Invalid\n",
             "A0B1:C2 Lab\n","A0B1C2D3E4F5 Lab\n","A0B1C2 IEEE REGISTRATION AUTHORITY\n","A0B1C2 (bogus) Name\n"})rejected(s);
 Lookup l;
 assert(!catalog::globalMAC(nullptr));
 for(uint8_t start:{0x01,0xa1,0x02,0xaa,0x03,0xff}){
  uint8_t bad[6]={start,1,2,3,4,5};
  l.select(bad);assert(!l.busy()&&!*l.vendor());
 }
 uint8_t zero[6]{};l.select(zero);assert(!l.busy());
 l.select(mac);
 const char nul[]="A0B1C2 forged\0name\n";
 assert(!l.feed(nul,sizeof nul-1));
 char large[2048];memset(large,'a',sizeof large);
 memcpy(large,"A0B1C2 ",7);large[2047]='\n';
 assert(!l.feed(large,sizeof large));
 const char ok[]="A0B1C2 Example\n";
 assert(l.feed(ok,sizeof ok-1));assert(!strcmp(l.vendor(),"Example ?"));
 struct stat st{};st.st_mode=S_IFREG|0644;st.st_size=1;
 assert(Lookup::trusted(st));st.st_uid=1000;assert(!Lookup::trusted(st));
 st.st_uid=0;st.st_mode=S_IFREG|0666;assert(!Lookup::trusted(st));
 st.st_mode=S_IFLNK|0644;assert(!Lookup::trusted(st));
 st.st_mode=S_IFREG|0644;st.st_size=16777217;assert(!Lookup::trusted(st));
 puts("PASS offline OUI display hints, IEEE CSV, text and manuf, partial reads, invalid MAC, input filtering and file metadata");
}
