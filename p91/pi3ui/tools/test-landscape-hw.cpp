// Synthetic samples at the SPI boundary. No actual descriptors or devices.
#ifndef PI3UI_FAKE_SPI
#error "Simulation only"
#endif
#include <sys/ioctl.h>
#include <linux/spi/spidev.h>
#include <cassert>
#include <cstdint>
static int rawX=0,rawY=0,contactMode=0;
static int fakeInput(int fd,unsigned long op,void*arg){
 assert(fd==101&&op==SPI_IOC_MESSAGE(1));
 auto*transfer=static_cast<spi_ioc_transfer*>(arg);
 assert(transfer->len==36&&transfer->bits_per_word==8&&transfer->speed_hz==1000000);
 auto *tx=reinterpret_cast<const unsigned char*>(uintptr_t(transfer->tx_buf));
 auto *rx=reinterpret_cast<unsigned char*>(uintptr_t(transfer->rx_buf));
 for(int i=0;i<12;i++){
  const int cmd=tx[3*i];
  bool pressed=contactMode==1||(contactMode==2&&i==0);
  int value=cmd==0xb0?(pressed?900:0):cmd==0xc0?3000:cmd==0xd0?rawX:rawY;
  if(i==4||i==8)value=4095; // single ADC outlier in each triplet
  assert(value>=0&&value<=4095);
  rx[3*i+1]=value>>5;rx[3*i+2]=(value&31)<<3;
 }
 return 36;
}
#define ioctl fakeInput
#include "../hw.cpp"
#undef ioctl
int sampleRaw(int x,int y,int action,int*px,int*py){
 assert(d.pen==-1);
 rawX=x;rawY=y;contactMode=action;d.pen=101;
 int state=hw_poll(px,py);d.pen=-1;
 return state;
}
