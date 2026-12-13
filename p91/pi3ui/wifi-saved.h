#pragma once
struct SavedList{
 struct Item{char id[37]{},name[33]{};bool automatic=false,active=false,open=false;};
 Item items[96]{};
 int count=0,page=0,ask=-1;
 bool waiting=false,error=false,updated=false;
 Ms until=0;
 ino_t inode=0;timespec stamp{};
 int pages()const{return count?(count+2)/3:1;}
 void request(Ms now,int i=-1){
  if(waiting||i>=count)return;
  char file[160]{},cmd[72]{};struct stat st{};
  if(entry.path(file,sizeof file,"saved")&&!lstat(file,&st)){inode=st.st_ino;stamp=st.st_ctim;}
  if(i>=0)snprintf(cmd,sizeof cmd,"auto %s %d",items[i].id,!items[i].automatic);
  else strcpy(cmd,"saved");
  ask=-1;updated=false;waiting=entry.command(cmd);until=now+15500;error=!waiting;
 }
 static bool parse(char*row,Item&k){
  size_t n=strcspn(row,"\r\n");
  if(n<44||n>75||row[n]!='\n')return false;
  for(int j=0;j<36;j++){
   if(j==8||j==13||j==18||j==23){if(row[j]!='-')return false;}
   else if(!strchr("0123456789abcdef",row[j]))return false;
  }
  if(row[36]!=' ')return false;
  for(int j=37;j<43;j+=2)if((row[j]!='0'&&row[j]!='1')||row[j+1]!=' ')return false;
  for(size_t j=43;j<n;j++)if((unsigned char)row[j]<32||row[j]==127)return false;
  memcpy(k.id,row,36);k.id[36]=0;k.automatic=row[37]=='1';k.active=row[39]=='1';k.open=row[41]=='1';
  row[n]=0;strcpy(k.name,row+43);return true;
 }
 bool readNew(Ms now){
  if(!waiting)return false;
  if(now>=until){waiting=false;error=true;return true;}
  char path[160]{};
  if(!entry.path(path,sizeof path,"saved"))return false;
  int fd=open(path,O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
  if(fd<0)return false;
  struct stat st{};
  if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_uid!=geteuid()||(st.st_mode&0077)||st.st_size>8200||
    (inode==st.st_ino&&stamp.tv_sec==st.st_ctim.tv_sec&&stamp.tv_nsec==st.st_ctim.tv_nsec)){close(fd);return false;}
  FILE*f=fdopen(fd,"r");if(!f){close(fd);return false;}
  waiting=false;count=0;
  char row[100]{};
  error=!fgets(row,sizeof row,f)||(strcmp(row,"ready\n")&&strcmp(row,"updated\n"));
  updated=!strcmp(row,"updated\n");
  while(!error&&fgets(row,sizeof row,f)){
   if(count>=96||!parse(row,items[count]))error=true;
   else ++count;
  }
  if(ferror(f))error=true;
  fclose(f);if(error)count=0;
  page=bound(page,0,pages()-1);
  return true;
 }
 void draw(){
  back("Mạng đã lưu",false);
  if(ask>=0&&ask<count){
   txt(240,92,6,"Tự kết nối mạng mở?",gold);
   txt(240,135,6,items[ask].name,white,0,424);
   txt(240,181,4,"Mạng này không yêu cầu mật khẩu.",muted);
   txt(240,208,4,"Chỉ bật nếu anh tin tưởng mạng này.",muted);
   pill(10,251,218,58,"Hủy",white,panel,5);
   pill(239,251,231,58,"Cho phép",bg,gold,5);
   return;
  }
  pill(379,5,91,44,"Tải lại",waiting?muted:blue,panel,4);
  if(error||!count){
   netSymbol(240,119,error?gold:cyan);
   txt(240,157,6,error?"Chưa đọc được mạng đã lưu":waiting?"Đang đọc Wi-Fi...":"Chưa lưu Wi-Fi nào",white);
   txt(240,198,4,error?"Bấm Tải lại để thử lại.":waiting?"Vui lòng chờ.":"Pi sẽ ghi nhớ sau khi kết nối thành công.",muted,0,444);
   return;
  }
  for(int i=0;i<3&&page*3+i<count;i++){
   auto& k=items[page*3+i];int y=62+61*i;
   card(10,y,460,55,13,k.active?rgb(0x113942):panel);
   txt(24,y+17,5,k.name,white,-1,255);
   txt(24,y+39,2,k.active?"Đang dùng":k.open?"Mạng mở":"Đã lưu",k.active?cyan:k.open?gold:muted,-1);
   txt(355,y+27,3,"Tự kết nối",k.automatic?cyan:muted,1,90);
   card(373,y+10,77,35,17,k.automatic?cyan:edge);
   disc(k.automatic?431:391,y+27,12,k.automatic?bg:white);
  }
  pill(10,251,108,58,"Trước",page?white:muted,panel,5);
  char s[32];snprintf(s,sizeof s,"%d / %d",page+1,pages());
  txt(240,270,4,s);txt(240,295,2,waiting?"Đang lưu...":updated?"Đã cập nhật":"Chạm để bật hoặc tắt",waiting?gold:cyan);
  pill(362,251,108,58,"Sau",page+1<pages()?white:muted,panel,5);
 }
};
static SavedList savedWifi;
