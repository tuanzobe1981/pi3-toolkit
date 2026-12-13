// Pi 3B+ TFT backend. Linux userspace character devices only, no /dev/mem.
// Direct mode is opt-in. No access to the backlight, sound or GPIO17 (IRQ).
// SPI: https://docs.kernel.org/spi/spidev.html
// ILI9488 commands: COLMOD=0x66, MADCTL=MV|BGR, CASET, PASET, RAMWR.
// See also https://github.com/moononournation/Arduino_GFX/blob/master/src/display/Arduino_ILI9488_18bit.cpp
#include "hw.h"
#include "regions.h"
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/gpio.h>
#include <linux/input.h>
#include <linux/spi/spidev.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

namespace {
constexpr int W=480,H=320;
using u8=unsigned char;
using u16=unsigned short;
static_assert(sizeof(u16)==2,"expected 16-bit pixels");

struct Hardware {
    int lcd=-1, pen=-1, lines=-1, fb=-1, ev=-1;
    bool raw=false, swap=false, turn=false, userCal=false;
    bool initial=true, fault=false, down=false, dropped=false;
    int rx=0, ry=0, xaxis=ABS_X, yaxis=ABS_Y, contact=0;
    int cal[4]={220,3860,220,3860};
    uint32_t hz=4000000;
    bool force=false;
    fb_var_screeninfo v{};
    fb_fix_screeninfo f{};
    u8 *pixels=nullptr;
};
Hardware d;
HwStats stats{};
bool allowedRate(unsigned hz){
    return hz==4000000 || hz==6000000 || hz==8000000 || hz==10000000 ||
           hz==12000000 || hz==14000000 || hz==16000000 || hz==18000000 || hz==20000000;
}
static_assert(W==tft_regions::Width&&H==tft_regions::Height,"planner dimensions");
#ifdef PI3UI_FAKE_SPI
#include "regions_fake.h"
#endif
u16 previous[W*H], inverted[W*H];

void report(const char *what) {
    if (!d.fault) fprintf(stderr,"TFT: %s: %s\n",what,strerror(errno));
    d.fault=true;
}
bool fail(const char *what,int code=EINVAL) {
    errno=code; report(what); return false;
}
void release(int &fd) {
    if(fd>=0) close(fd);
    fd=-1;
}
int device(const char *path,int mode,bool lock) {
    int fd=open(path,mode|O_CLOEXEC);
    if(fd<0){report(path);return -1;}
    struct stat st{};
    if(fstat(fd,&st)<0 || !S_ISCHR(st.st_mode)) {
        fail(path,ENODEV);close(fd);return -1;
    }
    if(lock && flock(fd,LOCK_EX|LOCK_NB)<0) {
        report(path);close(fd);return -1;
    }
    return fd;
}
bool setLines(bool dc,bool rst) {
#ifdef PI3UI_FAKE_SPI
    sim.dc=dc;return rst;
#endif
    gpio_v2_line_values val{};
    val.mask=3;val.bits=(dc?1:0)|(rst?2:0);
    if(ioctl(d.lines,GPIO_V2_LINE_SET_VALUES_IOCTL,&val)<0) {
        report("set BCM25 DC, BCM24 RESET");return false;
    }
    return true;
}
bool claimLines() {
    int chip=device("/dev/gpiochip0",O_RDONLY,false);
    if(chip<0)return false;
    gpiochip_info info{};
    if(ioctl(chip,GPIO_GET_CHIPINFO_IOCTL,&info)<0) {
        report("GPIO_GET_CHIPINFO_IOCTL");close(chip);return false;
    }
    if(info.lines<26 || (!strstr(info.label,"bcm2835") && !strstr(info.label,"bcm2837"))) {
        close(chip);return fail("gpiochip0 is not a Pi 3 BCM GPIO controller",ENODEV);
    }
    gpio_v2_line_request req{};
    req.num_lines=2; req.offsets[0]=25; req.offsets[1]=24;
    memcpy(req.consumer,"pi3-tft",8);
    req.config.flags=GPIO_V2_LINE_FLAG_OUTPUT;
    req.config.num_attrs=1;
    req.config.attrs[0].attr.id=GPIO_V2_LINE_ATTR_ID_OUTPUT_VALUES;
    req.config.attrs[0].attr.values=3;
    req.config.attrs[0].mask=3;
    if(ioctl(chip,GPIO_V2_GET_LINE_IOCTL,&req)<0) {
        report("claim BCM25/24 via GPIO v2 (stop if in use)");close(chip);return false;
    }
    d.lines=req.fd;close(chip);
    return true;
}
int spiDevice(const char *p,uint32_t hz) {
    int fd=device(p,O_RDWR,true);
    if(fd<0)return -1;
    u8 mode=SPI_MODE_0,bits=8;
    if(ioctl(fd,SPI_IOC_WR_MODE,&mode)<0 || ioctl(fd,SPI_IOC_WR_BITS_PER_WORD,&bits)<0 ||
       ioctl(fd,SPI_IOC_WR_MAX_SPEED_HZ,&hz)<0) {
        report("spidev configuration");close(fd);return -1;
    }
    return fd;
}
bool sendLCD(const u8* data,size_t n) {
#ifdef PI3UI_FAKE_SPI
    if(!sim.send(data,n))return fail("invalid SPI command in host simulation");
    const ssize_t sent=ssize_t(n);
#else
    ssize_t sent;
    do {sent=write(d.lcd,data,n);} while(sent<0 && errno==EINTR);
#endif
    if(sent>0){stats.bytes+=(unsigned long long)sent;++stats.writes;}
    if(sent==(ssize_t)n)return true;
    if(sent>=0)errno=EIO;
    report("LCD write");return false;
}
bool command(u8 c,const u8* p=nullptr,size_t n=0) {
    return setLines(false,true)&&sendLCD(&c,1)&&setLines(true,true)&&(!n||sendLCD(p,n));
}
bool direct(bool noTouch) {
#ifdef PI3UI_FAKE_SPI
    sim=FakeLcd{};d.lcd=0;return true;
#endif
    d.lcd=spiDevice("/dev/spidev0.0",d.hz);
    if(d.lcd<0)return false;
    if(!noTouch) {
        d.pen=spiDevice("/dev/spidev0.1",1000000);
        if(d.pen<0)return false;
    }
    if(!claimLines())return false;
    usleep(20000);
    if(!setLines(true,false))return false;
    usleep(20000);
    if(!setLines(true,true))return false;
    usleep(150000);
    // Command, data length and parameter bytes, for 4-wire ILI9488 SPI.
    static const u8 setup[][6]={
        {0xc0,2,0x17,0x15},{0xc1,1,0x41},{0xc5,3,0,0x12,0x80},
        {0x36,1,0x28},{0x3a,1,0x66},{0xb0,1,0},{0xb1,1,0xa0},
        {0xb4,1,2},{0xb6,3,2,2,0x3b},{0xb7,1,0xc6},{0xf7,4,0xa9,0x51,0x2c,0x82},
        {0x20,0},{0x11,0}
    };
    for(const auto& row:setup)if(!command(row[0],row+2,row[1]))return false;
    usleep(150000);
    // Turn on the panel only after uploading the first complete frame.
    return true;
}
bool region(const u16* im,int x0,int y0,int x1,int y1) {
    ++stats.windows;
    u8 x[]={u8(x0>>8),u8(x0),u8(x1>>8),u8(x1)};
    u8 y[]={u8(y0>>8),u8(y0),u8(y1>>8),u8(y1)};
    if(!command(0x2a,x,4)||!command(0x2b,y,4)||!command(0x2c))return false;
    u8 bytes[4095]; // default Linux spidev bufsiz 4096, keep RGB triples intact
    int count=0;
    for(int j=y0;j<=y1;++j){
        for(int i=x0;i<=x1;++i){
            const u16 c=im[j*W+i];
            bytes[count++]=u8(((c>>8)&248)|((c>>13)&4));
            bytes[count++]=u8((c>>3)&252);
            bytes[count++]=u8(((c<<3)&248)|((c>>2)&4));
            if(count==int(sizeof(bytes))){
                if(!sendLCD(bytes,count))return false;
                count=0;
            }
        }
    }
    return count==0||sendLCD(bytes,count);
}
bool goodChannel(fb_bitfield q,int bits) {
    return !q.msb_right && q.length>0 && q.length<=8 && q.offset+q.length<=unsigned(bits) && q.offset<32;
}
bool framebuffer(const char* path) {
    d.fb=device(path,O_RDWR,true);
    if(d.fb<0)return false;
    if(ioctl(d.fb,FBIOGET_VSCREENINFO,&d.v)<0||ioctl(d.fb,FBIOGET_FSCREENINFO,&d.f)<0){
        report("fbdev geometry");return false;
    }
    const auto& v=d.v;
    const auto& f=d.f;
    const int b=v.bits_per_pixel;
    if(v.xres!=W||v.yres!=H || (b!=16&&b!=24&&b!=32) ||
       f.type!=FB_TYPE_PACKED_PIXELS || f.visual!=FB_VISUAL_TRUECOLOR ||
       !goodChannel(v.red,b)||!goodChannel(v.green,b)||!goodChannel(v.blue,b)||
       (v.transp.length&&!goodChannel(v.transp,b))||v.nonstd||
       (uint64_t(v.xoffset)+W)*(b/8)>f.line_length ||
       (uint64_t(v.yoffset)+H)*f.line_length>f.smem_len)
        return fail("need a 480x320 packed 16/24/32-bit true-color framebuffer");
    void* m=mmap(nullptr,f.smem_len,PROT_WRITE|PROT_READ,MAP_SHARED,d.fb,0);
    if(m==MAP_FAILED){report("mmap framebuffer");return false;}
    d.pixels=(u8*)m;
    return true;
}
uint32_t scaleColor(unsigned value,unsigned max,fb_bitfield q) {
    return ((value*((1u<<q.length)-1)+max/2)/max)<<q.offset;
}
void fbRow(const u16* row,int y,int l,int r){
    const auto& v=d.v;
    const unsigned n=v.bits_per_pixel/8;
    u8* p=d.pixels+(v.yoffset+y)*d.f.line_length+(v.xoffset+l)*n;
    if(n==2&&v.red.offset==11&&v.red.length==5&&v.green.offset==5&&v.green.length==6&&v.blue.offset==0&&v.blue.length==5) {
        memcpy(p,row+l,2*(r+1-l));
        return;
    }
    const uint32_t a=v.transp.length?scaleColor(1,1,v.transp):0;
    for(int i=l;i<=r;++i,p+=n){
        const u16 c=row[i];
        const uint32_t rgba=scaleColor(c>>11,31,v.red)|scaleColor((c>>5)&63,63,v.green)|
                            scaleColor(c&31,31,v.blue)|a;
        memcpy(p,&rgba,n);
    }
}
int adc(const u8 *rx,int i){
    return (int(rx[3*i+1])<<5 | int(rx[3*i+2])>>3)&4095;
}
int middle(int a,int b,int c){
    if(a>b){int temp=a;a=b;b=temp;}
    return c<a?a:(c>b?b:c);
}
int xpt() {
    // Each command takes one 24-clock transfer. PD=00 leaves PENIRQ enabled.
    constexpr u8 cmds[]={0xb0,0xc0,0xd0,0xd0,0xd0,0xd0,0x90,0x90,0x90,0x90,0xb0,0xc0};
    u8 tx[3*sizeof(cmds)]={},rx[sizeof(tx)]={};
    for(size_t j=0;j<sizeof(cmds);++j)tx[j*3]=cmds[j];
    spi_ioc_transfer t{};
    t.tx_buf=uintptr_t(tx);t.rx_buf=uintptr_t(rx);t.len=sizeof(tx);t.speed_hz=1000000;t.bits_per_word=8;
    int got=ioctl(d.pen,SPI_IOC_MESSAGE(1),&t);
    if(got<0&&errno==EINTR)return -1;
    if(got!=int(sizeof(tx))){if(got>=0)errno=EIO;report("XPT2046 transfer");return -1;}
    auto contact=[&](int a){
        int z1=adc(rx,a),z2=adc(rx,a+1);
        return z1>=15 && z2>z1 && z1+4095-z2>=320;
    };
    if(!contact(0)&&!contact(10))return 0;
    if(!contact(0)||!contact(10))return -1;
    d.rx=middle(adc(rx,3),adc(rx,4),adc(rx,5));
    d.ry=middle(adc(rx,7),adc(rx,8),adc(rx,9));
    // The calibrated bottom edge is raw X=13 after the board's axis swap.
    // Only relax the default noise margin inside an explicitly measured axis.
    auto valid=[](int v,int axis){
        if(v>35&&v<4060)return true;
        if(!d.userCal||v<=0||v>=4095)return false;
        int a=d.cal[axis],b=d.cal[axis+1];
        return (a<=v&&v<=b)||(b<=v&&v<=a);
    };
    return valid(d.rx,d.swap?2:0)&&valid(d.ry,d.swap?0:2)?1:-1;
}
// Keep the Linux evdev kernel ABI even on 32-bit musl with 64-bit time_t.
struct KernelEvent {unsigned long sec,usec; u16 type,code; int32_t value;};
static_assert(sizeof(KernelEvent)==2*sizeof(long)+8,"unexpected event padding");
bool evdev(const char* path){
    d.ev=device(path,O_RDONLY|O_NONBLOCK,false);
    if(d.ev<0)return false;
    input_absinfo x{},y{},q{};
    if(ioctl(d.ev,EVIOCGABS(d.xaxis),&x)<0||ioctl(d.ev,EVIOCGABS(d.yaxis),&y)<0) {
        d.xaxis=ABS_MT_POSITION_X;d.yaxis=ABS_MT_POSITION_Y;
        if(ioctl(d.ev,EVIOCGABS(d.xaxis),&x)<0||ioctl(d.ev,EVIOCGABS(d.yaxis),&y)<0)
            return fail("touchscreen requires absolute coordinates");
    }
    d.rx=x.value;d.ry=y.value;
    if(!d.userCal) {
        if(d.swap){auto v=x;x=y;y=v;}
        d.cal[0]=x.minimum;d.cal[1]=x.maximum;d.cal[2]=y.minimum;d.cal[3]=y.maximum;
    }
    if(x.maximum<=x.minimum || y.maximum<=y.minimum)return fail("invalid touch limits");
    u8 flags[(KEY_MAX+8)/8]={};
    if(ioctl(d.ev,EVIOCGBIT(EV_KEY,sizeof(flags)),flags)>=0&&(flags[BTN_TOUCH/8]&(1<<(BTN_TOUCH%8))))d.contact=1;
    else if(ioctl(d.ev,EVIOCGABS(ABS_PRESSURE),&q)>=0)d.contact=2;
    else if(ioctl(d.ev,EVIOCGABS(ABS_MT_TRACKING_ID),&q)>=0)d.contact=3;
    else return fail("missing touch contact signal");
    return true;
}
int eventPoll() {
    KernelEvent e{};
    for(int k=0;k<128;++k){
        const ssize_t got=read(d.ev,&e,sizeof(e));
        if(got<0&&errno==EINTR)continue;
        if(got<0&&errno==EAGAIN)break;
        if(got!=sizeof(e)){if(got>=0)errno=EIO;report("touch event");return -1;}
        if(e.type==EV_SYN && e.code==SYN_DROPPED){
            d.dropped=true;d.down=false;return -1;
        }
        if(d.dropped){
            if(e.type==EV_SYN&&e.code==SYN_REPORT)d.dropped=false;
            continue;
        }
        if(e.type==EV_ABS){
            if(e.code==d.xaxis)d.rx=e.value;
            if(e.code==d.yaxis)d.ry=e.value;
            if(d.contact==2&&e.code==ABS_PRESSURE)d.down=e.value>0;
            if(d.contact==3&&e.code==ABS_MT_TRACKING_ID)d.down=e.value>=0;
        }
        if(d.contact==1&&e.type==EV_KEY&&e.code==BTN_TOUCH)d.down=e.value!=0;
        if(e.type==EV_SYN&&e.code==SYN_REPORT)break;
    }
    return d.dropped?-1:(d.down?1:0);
}
int coord(int raw,int a,int b,int span) {
    int64_t scaled=((int64_t(raw)-a)*(span-1))/(int64_t(b)-a);
    return scaled<0?0:scaled>=span?span-1:int(scaled);
}
bool calArgs(const char* str) {
    for(int i=0;i<4;++i){
        char* end=nullptr;
        errno=0;long value=strtol(str,&end,10);
        if(errno||end==str||value < -1000000||value>1000000||*end!=(i==3?'\0':','))return false;
        d.cal[i]=int(value);str=end+1;
    }
    return d.cal[0]!=d.cal[1]&&d.cal[2]!=d.cal[3];
}
} // namespace

void hw_close(){
#ifdef PI3UI_FAKE_SPI
    d.lcd=-1;
#endif
    stats=HwStats{};
    if(d.pixels)munmap(d.pixels,d.f.smem_len);
    release(d.ev);release(d.fb);release(d.pen);release(d.lcd);release(d.lines);
    d=Hardware{};
}
bool hw_fault(){return d.fault;}
int hw_open(int argc,char**argv) {
    hw_close();
    bool spi=false,off=false;
    const char *fb=nullptr,*event=nullptr;
    for(int i=1;i<argc;++i){
        const char* arg=argv[i];
        if(!strcmp(arg,"--spi-ili9488"))spi=true;
        else if(!strcmp(arg,"--no-touch"))off=true;
        else if(!strcmp(arg,"--raw"))d.raw=true;
        else if(!strcmp(arg,"--swap"))d.swap=true;
        else if(!strcmp(arg,"--fb")||!strcmp(arg,"--touch")||!strcmp(arg,"--rotate")||
                !strcmp(arg,"--cal")||!strcmp(arg,"--spi-hz")){
            if(++i>=argc){fail("missing hardware argument");return -1;}
            const char* p=argv[i];
            if(!strcmp(arg,"--fb"))fb=p;
            else if(!strcmp(arg,"--touch"))event=p;
            else if(!strcmp(arg,"--rotate")){
                if(strcmp(p,"0")&&strcmp(p,"180")){fail("--rotate 0|180");return -1;}
                d.turn=!strcmp(p,"180");
            }else if(!strcmp(arg,"--cal")){
                if(!calArgs(p)){fail("--cal X0,X1,Y0,Y1 (after --swap)");return -1;}
                d.userCal=true;
            }else{
                char *e=nullptr;errno=0;long hz=strtol(p,&e,10);
                if(errno==ERANGE || *e || hz<0 || hz>20000000 || !allowedRate(unsigned(hz))){
                    fail("expected --spi-hz in Hz for an even MHz limit from 4 through 20");return -1;
                }
                d.hz=uint32_t(hz);
            }
        }
    }
    if((spi&&fb)||(off&&event)||(!spi&&!fb&&event)) {
        fail("conflicting display/touch options");return -1;
    }
#ifdef PI3UI_FAKE_SPI
    if(!spi||event||fb){fail("host simulation supports SPI only");return -1;}
#endif
    if((event&&!evdev(event))||(fb&&!framebuffer(fb))||(spi&&!direct(off||event))){
        hw_close();return -1;
    }
    stats=HwStats{};
    return 0;
}
HwStats hw_last_stats(){return stats;}
void hw_force_full(){d.force=true;}
bool hw_set_hz(unsigned hz){
    if(d.lcd<0||d.fault||!allowedRate(hz)){errno=EINVAL;return false;}
    if(hz==d.hz)return true;
    d.force=true;
#ifndef PI3UI_FAKE_SPI
    auto request=[](uint32_t value){
        uint32_t configured=0;
        if(ioctl(d.lcd,SPI_IOC_WR_MAX_SPEED_HZ,&value)<0 ||
           ioctl(d.lcd,SPI_IOC_RD_MAX_SPEED_HZ,&configured)<0)return false;
        // This is spidev's configured limit, not a measurement of SCLK.
        if(!configured||configured>value){errno=ERANGE;return false;}
        return true;
    };
    if(!request(hz)){
        int error=errno;
        if(!request(d.hz))report("LCD clock restore failed");
        errno=error;return false;
    }
#endif
    d.hz=hz;
    return true;
}
namespace {
bool cursorBounds(const HwRect&r){
    return r.w>0&&r.h>0&&r.w<=W&&r.h<=H&&r.x>=0&&r.y>=0&&r.x<=W-r.w&&r.y<=H-r.h;
}
// Check only the old and new sprite footprints. The saved image and LCD
// always use physical coordinates, including during 180-degree rotation.
void cursorFrame(const u16*logical,const HwRect*boxes){
    tft_regions::Box changed[2];
    for(int k=0;k<2;k++){
        const auto&r=boxes[k];
        for(int y=r.y;y<r.y+r.h;y++)for(int x=r.x;x<r.x+r.w;x++){
            int i=y*W+x,j=d.turn?W*H-1-i:i;
            if(d.turn)inverted[j]=logical[i];
            if(logical[i]!=previous[j])changed[k].point(d.turn?W-1-x:x,d.turn?H-1-y:y);
        }
    }
    tft_regions::Box span=changed[0];span.add(changed[1]);
    if(span.area()<=changed[0].area()+changed[1].area()){
        changed[0]=span;changed[1]={};
    }
    const auto*frame=d.turn?inverted:logical;
    for(const auto&b:changed){
        if(b.empty())continue;
        if(d.lcd>=0&&!region(frame,b.x0,b.y0,b.x1,b.y1))return;
        for(int y=b.y0;y<=b.y1;y++){
            if(d.fb>=0)fbRow(frame+y*W,y,b.x0,b.x1);
            int start=y*W+b.x0;
            memcpy(previous+start,frame+start,sizeof(u16)*(b.x1-b.x0+1));
        }
    }
#ifdef PI3UI_FAKE_SPI
    if(sim.remaining||memcmp(previous,sim.ram,sizeof previous))fail("cursor LCD reconstruction");
    for(int i=0;i<W*H;i++)if(logical[i]!=previous[d.turn?W*H-1-i:i]){
        fail("cursor changed pixels outside its two windows");break;
    }
#endif
}
}
void hw_show(const unsigned short* frame) {
    stats=HwStats{};
    if(!frame||d.fault||(d.fb<0&&d.lcd<0))return;
    const auto*boxes=hw_detail::cursor;
    if(boxes&&!d.initial&&!d.force&&cursorBounds(boxes[0])&&cursorBounds(boxes[1])){
        cursorFrame(frame,boxes);return;
    }
    if(d.turn){
        for(int i=0;i<W*H;++i)inverted[W*H-1-i]=frame[i];
        frame=inverted;
    }
    if(d.fb>=0){
        for(int y=0;y<H;++y){
            const u16 *a=frame+y*W,*b=previous+y*W;
            int l=0,r=W-1;
            if(!d.force&&!d.initial){
                while(l<W&&a[l]==b[l])++l;
                while(r>=l&&a[r]==b[r])--r;
            }
            if(l<=r)fbRow(a,y,l,r);
        }
    }else if(d.initial||d.force){
        if(!region(frame,0,0,W-1,H-1))return;
    }else{
        auto plan=tft_regions::diff(frame,previous,d.hz);
        for(int i=0;i<plan.n;++i){
            const auto& b=plan.win[i];
            if(!region(frame,b.x0,b.y0,b.x1,b.y1))return;
        }
    }
    if(d.initial&&d.lcd>=0&&!command(0x29))return;
#ifdef PI3UI_FAKE_SPI
    if(sim.remaining||memcmp(frame,sim.ram,sizeof previous)!=0){
        fail("host reconstruction differs from target");return;
    }
#endif
    if(d.fb>=0||stats.windows)memcpy(previous,frame,sizeof previous);
    d.initial=d.force=false;
}
int hw_poll(int *x,int *y){
    if(d.fault||!x||!y)return -1;
    int state=d.pen>=0?xpt():d.ev>=0?eventPoll():0;
    if(state!=1)return state;
    const int rx=d.swap?d.ry:d.rx,ry=d.swap?d.rx:d.ry;
    *x=coord(rx,d.cal[0],d.cal[1],W);
    *y=coord(ry,d.cal[2],d.cal[3],H);
    if(d.turn){*x=W-1-*x;*y=H-1-*y;}
    if(d.raw)fprintf(stderr,"touch raw=%d,%d axes=%d,%d pixel=%d,%d\n",d.rx,d.ry,rx,ry,*x,*y);
    return 1;
}
