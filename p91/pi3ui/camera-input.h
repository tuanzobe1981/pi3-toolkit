#pragma once
// Inputs are local, volatile and independent of wireless credentials.
struct CameraForm{
 enum Edit{None,Address,User,Password,Confirm};
 int brand=-1,layout=0;
 Edit edit=None;
 bool shift=false,enlarged=false;
 char address[16]{},user[33]{},password[65]{},draft[65]{};
 const char*warning=nullptr;
 void clear(){
  clearSensitive(this,sizeof *this);brand=-1;
 }
 static const char*title(int index){
  const char*labels[]={"Hikvision","Dahua","AXIS","Tùy chọn"};
  return labels[bound(index,0,3)];
 }
 void choose(int index){
  clear();brand=bound(index,0,3);
  // Editable suggestions. Do not make network requests here.
  const char*defaultIp[]={"192.168.1.64","192.168.1.108","192.168.0.90",""};
  strcpy(address,defaultIp[brand]);
 }
 bool validIP(const char*s)const{
  for(int i=0;i<4;i++){
   int n=0,v=0;const char*start=s;
   while(*s>='0'&&*s<='9'&&n<3){v=v*10+(*s++-'0');++n;}
   if(!n||v>255||(n>1&&*start=='0')||(!i&&(v==0||v==127||v>=224)))return false;
   if(i==3)return !*s;
   if(*s++!='.')return false;
  }
  return false;
 }
 void begin(Edit which){
  clearSensitive(draft,sizeof draft);warning=nullptr;shift=false;layout=0;edit=which;
  if(which==Address)strcpy(draft,address);
  if(which==User)strcpy(draft,user);
 }
 int limit()const{return edit==Address?15:edit==User?32:64;}
 void key(int k){
  warning=nullptr;
  if(k==32){
   if(edit==Address&&!validIP(draft)){warning="Kiểm tra địa chỉ IPv4";return;}
   if(edit==User&&(!*draft||strchr(draft,':'))){warning="Kiểm tra tên đăng nhập";return;}
   if(edit==Password&&!*draft){warning="Nhập mật khẩu";return;}
   if(edit==Address){if(strcmp(draft,address))clearSensitive(password,sizeof password);strcpy(address,draft);}
   if(edit==User){if(strcmp(draft,user))clearSensitive(password,sizeof password);strcpy(user,draft);}
   if(edit==Password){clearSensitive(password,sizeof password);strcpy(password,draft);}
   begin(None);return;
  }
  if(k==33){clearSensitive(draft,sizeof draft);return;}
  int n=int(strlen(draft));
  if(k==28){if(n)draft[n-1]=0;return;}
  if(k<0||k>31)return;
  char c=0;
  if(edit==Address){
   if(k>10)return;
   c="123456789.0"[k];
  }else{
   if(k==20){shift=!layout&&!shift;layout=0;return;}
   if(k==29||k==30){layout=layout==k-28?0:k-28;shift=false;return;}
   c=k==31?' ':keyRows[layout][k<10?0:k<20?1:2][k<20?k%10:k-21];
   if(shift&&c>='a'&&c<='z')c=char(c-32);
   shift=false;
  }
  if(n>=limit()){warning="Đã đủ ký tự";return;}
  draft[n]=c;draft[n+1]=0;
 }
};
