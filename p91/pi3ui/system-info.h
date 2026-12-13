#pragma once
#include <sys/statvfs.h>

// No periodic background worker. Drop stale sample baselines when the page closes.
struct SystemInfo {
 using Count = unsigned long long;
 enum {Samples=25};
 struct Series {
  int points[Samples]{};
  int used=0;
  void push(int value){
   if(used>=Samples){
    memmove(points,points+1,sizeof(int)*(Samples-1));
    used=Samples-1;
   }
   points[used++]=value;
  }
 } loadHistory,tempHistory;
 Ms next=0;
 Count lastTicks=0,lastIdle=0,memTotal=0,memFree=0,sdTotal=0,sdFree=0;
 long uptime=-1;
 int load=-1,temp=-1;
 void cpu(Count ticks,Count idle){
  load=-1;
  if(lastTicks&&ticks>lastTicks&&idle>=lastIdle&&idle-lastIdle<=ticks-lastTicks)
   load=bound(int(100.-100.*double(idle-lastIdle)/double(ticks-lastTicks)+.5),0,100);
  lastTicks=ticks;lastIdle=idle;
 }
 void readLinux(){
  // Total through steal only. The guest counters are already included.
  Count a=0,b=0,c=0,d=0,e=0,f=0,g=0,h=0;
  FILE*in=fopen("/proc/stat","re");
  bool ok=in&&fscanf(in,"cpu %llu %llu %llu %llu %llu %llu %llu %llu",&a,&b,&c,&d,&e,&f,&g,&h)==8;
  if(in)fclose(in);
  if(ok)cpu(a+b+c+d+e+f+g+h,d+e);else cpu(0,0);
  in=fopen("/proc/meminfo","re");
  memTotal=memFree=0;
  if(in){
   char line[160];bool available=false;
   while(fgets(line,sizeof line,in)){
    if(sscanf(line,"MemTotal: %llu",&a)==1)memTotal=a;
    if(sscanf(line,"MemAvailable: %llu",&b)==1){memFree=b;available=true;}
    if(memTotal&&available)break;
   }
   fclose(in);
   if(!available||memFree>memTotal)memTotal=memFree=0;
  }
  // Root is on the SD card. Use bytes available to unprivileged applications.
  struct statvfs fs{};
  sdTotal=sdFree=0;
  if(statvfs("/",&fs)==0&&fs.f_frsize&&fs.f_bavail<=fs.f_blocks){
   sdTotal=Count(fs.f_blocks)*fs.f_frsize;
   sdFree=Count(fs.f_bavail)*fs.f_frsize;
  }
  int mc=0;
  in=fopen("/sys/class/thermal/thermal_zone0/temp","re");
  temp=in&&fscanf(in,"%d",&mc)==1&&mc>=0&&mc<=150000?(mc+50)/100:-1;
  if(in)fclose(in);
  in=fopen("/proc/uptime","re");
  long value=0;
  uptime=in&&fscanf(in,"%ld",&value)==1&&value>=0?value:-1;
  if(in)fclose(in);
 }
 void example(Ms now){
  static const int demo[Samples]={19,17,24,18,12,22,26,14,26,53,27,21,22,13,32,71,44,23,18,21,16,28,39,22,24};
  for(int i=0;i<Samples;i++){
   int j=(i+int(now/1000%Samples))%Samples;
   load=demo[j];temp=495+i+demo[j]/3;
   if(i+1<Samples){loadHistory.push(load);tempHistory.push(temp);}
  }
  uptime=8294+long(now/1000);
  memTotal=922*1024;memFree=576*1024;
  sdTotal=Count(58)<<30;sdFree=Count(49)<<30;
 }
 bool update(Ms now,bool hardware){
  if(next&&now<next)return false;
  next=now+1000;
  if(illustrationOnly)example(now);
  else if(hardware&&!entry.diagnostic)readLinux();
  else return false;
  loadHistory.push(load);tempHistory.push(temp);
  return true;
 }
};
static SystemInfo sysInfo;
