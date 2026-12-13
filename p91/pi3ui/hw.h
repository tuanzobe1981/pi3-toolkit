#pragma once
// One owner, 480 x 320, pixels are native-endian RGB565. GPIO numbering is BCM.
int hw_open(int argc, char **argv);  // 0 on success, -1 on failure
void hw_show(const unsigned short *rgb565);
int hw_poll(int *x, int *y);         // 1 down, 0 up, -1 uncertain
void hw_close();
bool hw_fault();                     // persistent display or input fault
// Last synchronous call only. Counts logical SPI bytes including commands and
// successful write calls to the LCD. A framebuffer has no SPI statistics.
struct HwStats {unsigned long long bytes; unsigned windows; unsigned writes;};
HwStats hw_last_stats();
bool hw_set_hz(unsigned hz);   // Open LCD only. The XPT2046 remains at 1 MHz.
void hw_force_full();          // Resynchronize all LCD pixels on next hw_show.

// The caller has restored the old sprite and composited the new one. Only
// these two rectangles may differ. Keep hw_show as the single synchronous
// entry point for the LCD, framebuffer and alternate test backends.
struct HwRect { int x,y,w,h; };
namespace hw_detail {inline const HwRect* cursor=nullptr;}
inline void hw_show_cursor(const unsigned short*frame,HwRect oldBox,HwRect newBox){
    const HwRect boxes[]={oldBox,newBox};
    hw_detail::cursor=boxes;
    hw_show(frame);
    hw_detail::cursor=nullptr;
}
