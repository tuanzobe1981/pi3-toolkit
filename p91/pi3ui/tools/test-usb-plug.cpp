#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>
#include <stdint.h>
#include <sys/stat.h>
#include <dirent.h>
#include <string.h>
using Ms=uint64_t;
static bool illustrationOnly=false;
static struct {bool enabled=false;bool allowed()const{return enabled;}} field;
static unsigned int reads=0;
static DIR*fixture(const char*path){
 ++reads;
 assert(!strcmp(path,"/sys/bus/usb/devices"));
 return opendir("bus");
}
#define opendir fixture
#include "../usb-plug.h"
#undef opendir
static void put(const char*path,const char*value){
 FILE*f=fopen(path,"w");assert(f);assert(fputs(value,f)>=0);assert(!fclose(f));
}
static void device(const char*port,const char*num,const char*vendor,const char*klass="00"){
 assert(!mkdir(port,0700));
 assert(!chdir(port));put("devnum",num);put("idVendor",vendor);put("bDeviceClass",klass);
 assert(!chdir("../.."));
}
int main(){
 using usbplug::event;using usbplug::stillPrinter;using N=usbplug::Notice;
 using usbplug::currentDevice;usbplug::Device dev{};
 assert(!mkdir("bus",0700));device("bus/1-1.3","3","1234");
 assert(!mkdir("if0",0700));assert(!symlink("../if0","bus/1-1.3:1.0"));
 put("if0/bInterfaceClass","07\n");
 assert(event(0)==N::None&&!stillPrinter()&&!currentDevice(dev));field.enabled=true;illustrationOnly=true;
 assert(event(1000)==N::None&&!stillPrinter()&&!currentDevice(dev));illustrationOnly=false;assert(!reads);
#ifdef PI3UI_FAKE_SPI
 assert(event(2000)==N::None&&event(3000)==N::None&&!stillPrinter()&&!currentDevice(dev)&&!reads);
 puts("PASS USB disabled on simulated hardware");
#else
 device("bus/1-1.4","4","1d6b"); // existing, non-printer
 assert(!mkdir("bus/1-1.3:1.1",0700));
 put("bus/1-1.3:1.1/bInterfaceClass","07\n");put("bus/1-1.3:1.1/bInterfaceProtocol","04\n");
 assert(event(1000)==N::Inserted&&!stillPrinter());assert(event(1999)==N::None&&reads==1);
 assert(event(2000)==N::Printer&&reads==2);assert(stillPrinter());
 assert(currentDevice(dev)&&dev.printer&&dev.number==3&&!strcmp(dev.port,"1-1.3"));
 Ms now=2000;
 auto expect=[&](N result){now+=1000;assert(event(now)==result);};
 expect(N::None);device("bus/1-1","1","1234","09");device("bus/1-1.1","2","0424");
 put("bus/1-1.1/idProduct","ec00");expect(N::None);expect(N::None);
 put("bus/1-1.3/devnum","5\n");assert(!stillPrinter());
 expect(N::Inserted);expect(N::Printer);expect(N::None);assert(stillPrinter());
 put("bus/1-1.3/devnum","999\n");expect(N::None);assert(!stillPrinter());
 put("bus/1-1.3/devnum","5\n");expect(N::None);assert(stillPrinter());
 device("bus/2-5","4","04A9");assert(!mkdir("bus/2-5:1.0",0700));
 put("bus/2-5/product","Canon LBP2900\n");put("bus/2-5:1.0/bInterfaceClass","ff\n");
 assert(!stillPrinter());expect(N::Inserted);expect(N::Unknown);expect(N::None);
 assert(!currentDevice(dev)&&!dev.number);
 usbplug::Detector startup;assert(startup.tick(0)==N::None&&startup.tick(1000)==N::None);
 assert(!rename("bus/1-1.3","offline"));expect(N::Removed);expect(N::None);
 put("bus/2-5/devnum","7\n");put("bus/2-5/product","Canon EOS Camera\n");
 put("bus/2-5:1.0/ieee1284_id","SN:LBP2900;DES:CAPT;CMD:CAPTURE;");
 expect(N::Inserted);expect(N::Unknown);expect(N::None);
 put("bus/2-5/devnum","8\n");put("bus/2-5/product","Canon CanoScan LiDE 300 Scanner\n");
 expect(N::Inserted);expect(N::Unknown);expect(N::None);
 put("bus/2-5/devnum","9\n");put("bus/2-5/product","Canon USB\n");
 put("bus/2-5:1.0/ieee1284_id","MFG:Canon;MODEL:MF-3010;");
 expect(N::Inserted);expect(N::Printer);assert(stillPrinter());
 put("bus/2-5/idVendor","1234\n");put("bus/2-5/devnum","10\n");
 put("bus/2-5:1.0/ieee1284_id","MFG:Canon;CMD:UFRII,CAPT;");
 expect(N::Inserted);expect(N::Unknown);expect(N::None);
 put("bus/2-5/idVendor","04a9\n");put("bus/2-5/devnum","11\n");
 expect(N::Inserted);assert(!unlink("bus/2-5:1.0/bInterfaceClass"));
 expect(N::None);put("bus/2-5:1.0/bInterfaceClass","ff\n");
 expect(N::None);expect(N::Printer);assert(stillPrinter());
 assert(!rename("bus/2-5","gone"));assert(!stillPrinter());expect(N::Removed);expect(N::None);
 assert(!rename("gone","bus/2-5"));expect(N::Inserted);expect(N::Printer);
 device("bus/3-1","2","9876");expect(N::Inserted);assert(!currentDevice(dev));
 expect(N::Unknown);expect(N::None);
 assert(currentDevice(dev)&&!dev.printer&&dev.number==2&&!strcmp(dev.port,"3-1"));
 put("bus/3-1/devnum","4");assert(!currentDevice(dev)&&!*dev.port&&!dev.number);
 expect(N::Inserted);expect(N::Unknown);assert(currentDevice(dev)&&dev.number==4);
 device("bus/4-1","2","1234");device("bus/4-2","3","1234");assert(!currentDevice(dev));
 expect(N::Inserted);expect(N::Unknown);assert(!currentDevice(dev));
 device("bus/3-2","3","9876");expect(N::Inserted);assert(!rename("bus/3-2","transient"));
 expect(N::Removed);expect(N::None);
 assert(!currentDevice(dev));
 puts("PASS stable USB identity, same port and devnum, rejects simultaneous devices, ambiguity and detach");
 puts("PASS Canon FF on 04a9 + model or IEEE CAPT, excludes scanners, cameras and ambiguous printers");
 puts("PASS boot suppression, class 07 + IPP, added, removed, replug, unknown, debounce, resample and simulation guards");
#endif
}
