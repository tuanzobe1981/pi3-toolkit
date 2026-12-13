#pragma once
static void chip(int x,int y,Color ink,Color fill){
 for(int i=-5;i<=5;i+=5){
  box(x-12,y+i-1,25,3,ink);box(x+i-1,y-12,3,25,ink);
 }
 outlineCard(x-9,y-9,19,19,4,fill,ink);
 card(x-4,y-4,9,9,2,ink);
}
static void systemPage(){
 back("Hệ thống",false);
 txt(462,27,5,clockText,ice,1);
 for(int row=0;row<2;row++){
  int y=63+102*row,cy=y+25;Color fg=row?gold:cyan;
  outlineCard(10,y,225,94,14,panel,edge);
  if(row){
   card(32,cy-12,9,20,4,fg);disc(36,cy+6,7,fg);
   card(34,cy-10,5,17,2,panel);
   box(35,cy-3,3,10,fg);disc(36,cy+6,4,fg);
   for(int j=0;j<3;j++)box(43,cy-10+j*5,4,2,fg);
  }else chip(36,cy,fg,panel);
  txt(56,cy,5,row?"Nhiệt độ":"CPU",white,-1);
  char value[64]="–";
  if(row&&sysInfo.temp>=0)snprintf(value,sizeof value,"%d,%d°C",sysInfo.temp/10,sysInfo.temp%10);
  if(!row&&sysInfo.load>=0)snprintf(value,sizeof value,"%d%%",sysInfo.load);
  txt(220,cy,7,value,fg,1,91);
  auto& history=row?sysInfo.tempHistory:sysInfo.loadHistory;
  int prevY=0;
  // CPU stays at a fixed 0-100%. Temperature follows recent min/max,
  // with 8 °C minimum span so small fluctuations stay legible.
  int lo=0,hi=100;
  if(row&&sysInfo.temp>=0){
   lo=hi=sysInfo.temp;
   for(int i=0;i<history.used;i++){
    int v=history.points[i];
    if(v>=0&&v<lo)lo=v;
    if(v>hi)hi=v;
   }
   int extra=(hi-lo<80)?(80-hi+lo+1)/2:0;
   lo-=extra;hi+=extra;
  }
  for(int i=0;i<3;i++)box(25,y+47+16*i,195,1,edge);
  for(int i=0;i<history.used;i++){
   int v=history.points[i];
   if(v<0){prevY=0;continue;}
   int yy=y+79-bound(v-lo,0,hi-lo)*32/(hi-lo),xx=218-8*(history.used-1-i);
   if(prevY){
    for(int j=1;j<=8;j++){
     int sy=prevY+(yy-prevY)*j/8;
     box(xx-8+j,sy,1,y+80-sy,mix(panel,fg,43));
    }
    line(xx-8,prevY,xx,yy,1,fg);
   }
   if(i+1==history.used)disc(xx,yy,3,fg);
   prevY=yy;
  }
  if(!prevY)txt(122,y+64,3,row?"Chưa có số liệu":"Đang đo...",muted);
  fg=row?violet:ice;
  outlineCard(245,y,225,94,14,panel,edge);
  txt(260,cy,5,row?"Thẻ nhớ":"RAM",white,-1);
  auto total=row?sysInfo.sdTotal:sysInfo.memTotal;
  auto remain=row?sysInfo.sdFree:sysInfo.memFree;
  if(!total){txt(260,y+64,3,"Chưa có số liệu",muted,-1);continue;}
  const int percent=bound(int(100.*double(total-remain)/double(total)+.5),0,100);
  snprintf(value,sizeof value,"%d%%",percent);
  txt(455,cy,7,value,fg,1,90);
  int w=(195*percent+50)/100;
  card(260,y+45,195,9,4,edge);
  if(w)card(260,y+45,w,9,bound(w/2,0,4),fg);
  if(row){
   auto tenth=static_cast<unsigned>(double(remain)*10./1073741824.+.5);
   snprintf(value,sizeof value,"Trống %u,%u GiB",tenth/10,tenth%10);
  }else snprintf(value,sizeof value,"%llu / %llu MiB",(total-remain+512)/1024,(total+512)/1024);
  txt(260,y+73,3,value,muted,-1,194);
 }
 outlineCard(10,267,460,44,12,mix(panel,edge,28),edge);
 netSymbol(34,295,*wifiState.ip?cyan:muted);
 txt(56,289,3,*wifiState.ip?wifiState.ip:"Wi-Fi chưa có IP",white,-1,165);
 box(229,276,1,26,edge);
 long s=sysInfo.uptime;
 char up[56]="Thời gian chạy  –";
 if(s>=86400)snprintf(up,sizeof up,"Đã chạy %ld ngày %02ld:%02ld",s/86400,s/3600%24,s/60%60);
 else if(s>=0)snprintf(up,sizeof up,"Đã chạy %02ld:%02ld:%02ld",s/3600,s/60%60,s%60);
 txt(454,289,3,up,white,1,209);
}
