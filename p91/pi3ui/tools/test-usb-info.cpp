#ifdef NDEBUG
#undef NDEBUG
#endif
#ifndef PI3UI_FAKE_SPI
#error Simulated USB bus only
#endif
#include <cassert>
#include <stdint.h>
#include <sys/stat.h>
#include <stdio.h>
#include <unistd.h>
#include <string.h>
#include <filesystem>
#include <string>
using Ms=uint64_t;
namespace fs=std::filesystem;
static void put(const std::string&path,const std::string&value){
 FILE*f=fopen(path.c_str(),"wb");assert(f);
 assert(fwrite(value.data(),1,value.size(),f)==value.size()&&!fclose(f));
}
static bool replug=false;
static int syntheticStat(int fd,const char*name,struct stat*st,int flags){
 if(!strcmp(name,"1-1.3")&&replug){
  put("device/devnum","7\n");replug=false;
 }
 return fstatat(fd,name,st,flags);
}
#define fstatat syntheticStat
#include "../usb-info.h"
#undef fstatat
using namespace usbinfo;
static usbplug::Device dev{"1-1.3",6};
static Info info;
static void expect(Kind expected){
 assert(usbinfo::read(dev,info,"bus")&&info.kind==expected);
 assert(!strcmp(info.port,dev.port)&&info.number==6);
}
static void setup(const char*cls,const char*driver=nullptr,const char*sub="",const char*protocol=""){
 fs::remove_all("iface");fs::create_directory("iface");
 put("iface/bInterfaceClass",cls);put("iface/bInterfaceSubClass",sub);put("iface/bInterfaceProtocol",protocol);
 if(driver)fs::create_symlink(std::string("../../../../drivers/")+driver,"iface/driver");
}
int main(){
 fs::create_directories("bus/1-1.30:1.0");
 put("bus/1-1.30:1.0/bInterfaceClass","07");
 fs::create_directory("device");
 fs::create_directory_symlink("../device","bus/1-1.3");
 fs::create_directory_symlink("../iface","bus/1-1.3:1.0");
 put("device/devnum","6\n");put("device/serial","not-for-display");
 setup("ff");expect(Unknown);assert(!*info.vidpid&&!*info.model&&!*info.maker&&!*info.speed&&!*info.driver&&!info.bytes);
 put("device/product","  Bộ nhớ \x1b\xff USB \xe2\x80\xae\tX #123\n");
 put("device/manufacturer","  Hãng A  \n");put("device/speed","1.5\n");
 put("device/idVendor","aAB1\n");put("device/idProduct","1234\n");
 expect(Unknown);
 assert(!strcmp(info.model,"Bộ nhớ USB X")&&!strcmp(info.maker,"Hãng A"));
 assert(!strcmp(info.speed,"1.5")&&!strcmp(info.vidpid,"aAB1:1234"));
 put("device/product",std::string(78,'x')+"ế");
 put("device/manufacturer",std::string("abc\0tail",8));put("device/speed","12..4");put("device/idVendor","TTTT");
 expect(Unknown);assert(strlen(info.model)==78&&!*info.maker&&!*info.vidpid&&!*info.speed);
 fs::remove("device/product");fs::create_symlink("serial","device/product");expect(Unknown);assert(!*info.model);
 fs::remove("device/product");
 setup("08","usb-storage");
 std::string disk="iface/host5/target5:0:0/5:0:0:0/block/sdb";
 fs::create_directories(disk+"/sdb1");put(disk+"/sdb1/size","42");put(disk+"/size","16777216\n");
 expect(Storage);assert(info.bytes==8589934592ULL&&!strcmp(info.driver,"usb-storage"));
 for(const char*s:{"-1","36028797018963968","18446744073709551616","1.2","8 KB",""}){
  put(disk+"/size",s);expect(Storage);assert(!info.bytes);
 }
 put(disk+"/size","8");fs::create_directories(disk+"x");put(disk+"x/size","9");expect(Storage);assert(!info.bytes);
 setup("08","uas");expect(Storage);assert(!info.bytes);
 setup("ff","rtl8xxxu");expect(Wifi);assert(!strcmp(info.driver,"rtl8xxxu")&&!*info.iface);
 setup("ff","new_driver");fs::create_directories("iface/net/wlx1/wireless");put("iface/net/wlx1/type","1");
 expect(Wifi);assert(!strcmp(info.iface,"wlx1"));
 fs::remove("iface/net/wlx1/wireless");fs::create_symlink("unused","iface/net/wlx1/phy80211");expect(Wifi);
 setup("ff","r8152");expect(Ethernet);
 setup("ff");fs::create_directories("iface/net/enx0");put("iface/net/enx0/type","1\n");
 expect(Ethernet);assert(!strcmp(info.iface,"enx0"));
 setup("06");expect(Unknown);
 setup("0e","uvcvideo");expect(Camera);
 setup("01","snd-usb-audio");expect(Audio);
 setup("03","usbhid","01","01");expect(Keyboard);
 setup("03","usbhid","01","02");expect(Mouse);
 setup("03","usbhid","00","02");expect(Hid);
 setup("02","cdc_acm","02");expect(Serial);
 setup("ff","cp210x");expect(Serial);
 setup("e0",nullptr,"01","01");expect(Bluetooth);
 setup("ff","ipheth");expect(Phone);
 setup("ff","bad name");expect(Unknown);assert(!*info.driver);
 setup("01");fs::create_directory("bus/1-1.3:1.1");put("bus/1-1.3:1.1/bInterfaceClass","0e");expect(Composite);
 setup("07","usblp");expect(Printer);assert(!strcmp(info.driver,"usblp"));
 fs::remove_all("bus/1-1.3:1.1");
 setup("ff");put("device/idVendor","04A9");put("device/product","Canon EOS");expect(Unknown);
 put("device/product","Canon LBP2900");expect(Printer);
 put("device/product","Canon USB");put("iface/ieee1284_id","SN:123;CMD:CAPT;");expect(Printer);
 put("device/idVendor","1111");expect(Unknown);
 dev.printer=true;expect(Printer);dev.printer=false;
 dev.ignore=true;assert(!usbinfo::read(dev,info,"bus")&&!info.number);dev.ignore=false;
 replug=true;assert(!usbinfo::read(dev,info,"bus")&&!replug&&!info.number&&!*info.port&&!*info.model);
 assert(!usbinfo::read(dev,info,"bus"));put("device/devnum","6extra");assert(!usbinfo::read(dev,info,"bus"));
 put("device/devnum","6");expect(Unknown);
 assert(!usbinfo::read(dev,info,"missing")&&!info.number);
 strcpy(dev.port,"../device");assert(!usbinfo::read(dev,info,"bus"));
 puts("PASS synthetic USB identity, UTF-8, capacity, network evidence, device classes, Canon, replug and missing fields");
}
