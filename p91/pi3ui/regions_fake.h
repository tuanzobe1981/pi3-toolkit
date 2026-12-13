// Host-only ILI9488 simulator. Included inside hw.cpp's anonymous namespace.
// Parse the very same command/data byte stream the actual display receives.
struct FakeLcd {
    bool dc=false;
    int cmd=0,x0=0,x1=-1,y0=0,y1=-1,x=0,y=0,remaining=0;
    u16 ram[W*H]{};
    bool send(const u8* p,size_t n){
        if(!dc){
            if(n!=1||remaining)return false;
            cmd=p[0];
            if(cmd==0x2c){
                if(x0<0||x1<x0||x1>=W||y0<0||y1<y0||y1>=H)return false;
                x=x0;y=y0;remaining=(x1-x0+1)*(y1-y0+1);
            }
            return cmd==0x2a||cmd==0x2b||cmd==0x2c||cmd==0x29;
        }
        if(cmd==0x2a||cmd==0x2b){
            if(n!=4)return false;
            int lo=p[0]*256+p[1],hi=p[2]*256+p[3];
            if(cmd==0x2a){x0=lo;x1=hi;}else{y0=lo;y1=hi;}
            return true;
        }
        if(cmd!=0x2c || n%3 || !n || int(n/3)>remaining)return false;
        for(size_t i=0;i<n;i+=3){
            const int r=p[i],g=p[i+1],b=p[i+2];
            if(((r|g|b)&3) || ((r>>7)&1)!=((r>>2)&1) || ((b>>7)&1)!=((b>>2)&1))return false;
            ram[y*W+x]=u16((r>>3)<<11|(g>>2)<<5|(b>>3));
            if(++x>x1){x=x0;++y;}
            --remaining;
        }
        return true;
    }
};
static FakeLcd sim;
