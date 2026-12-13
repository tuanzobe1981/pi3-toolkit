#pragma once
// Count only successful transfers; totals do not include pixels that did not change.
// No identifiers, SSIDs, QR or individual touch coordinates in the telemetry.
struct Perf {
 Ms start=0;
 View page=BOOT;
 int mhz=4;
 unsigned long long bytes=0,us=0;
 unsigned count=0,full=0,windows=0,writes=0;
 void report(Ms now){
  if(count&&now>start&&!inLocal(page)&&page!=IMPORT&&page!=FILES&&page!=CAMERA&&page!=PHOTO&&page!=PRINTER&&page!=ATTENDANCE&&page!=PC&&page!=LAN&&page!=WIFI_TEST){
   fprintf(stderr,"lcd view=%s limit_mhz=%d elapsed_ms=%llu updates=%u full=%u bytes=%llu windows=%u writes=%u send_us=%llu\n",
      ids[page],mhz,(unsigned long long)(now-start),count,full,bytes,windows,writes,us);
  }
  *this=Perf{};start=now;page=m.page;mhz=speed.current;
 }
 void prepare(Ms now){
  if(page!=m.page||mhz!=speed.current||now-start>=10000)report(now);
 }
 void add(HwStats st,unsigned long long duration){
  if(!st.bytes)return;
  ++count;if(st.bytes>=460811&&st.windows==1)++full;
  bytes+=st.bytes;windows+=st.windows;writes+=st.writes;us+=duration;
 }
};
static unsigned long long micros(){
 timespec t{};clock_gettime(CLOCK_MONOTONIC,&t);
 return (unsigned long long)t.tv_sec*1000000+t.tv_nsec/1000;
}
static bool changeSpeed(){
 if(!speed.apply)return false;
 speed.apply=false;
 int desired=speed.testing?speed.selected:speed.saved;
 if(!speed.available)return false;
 if(hw_set_hz(unsigned(desired)*1000000u)){
  speed.current=desired;hw_force_full();
  fprintf(stderr,"lcd requested_mhz=%d trial=%d\n",desired,speed.testing?1:0);
  return true;
 }
 if(speed.testing){
  speed.cancel("Không đổi được tốc độ");
  speed.apply=false;m.set(SPEED);hw_force_full();
 }else{
  // A retry at 4 MHz is permitted only on the LCD descriptor.
  speed.saved=speed.selected=4;
  if(!hw_set_hz(4000000))return false;
  speed.current=4;change();hw_force_full();speed.message="Đã về chế độ phục hồi";
 }
 return true;
}
