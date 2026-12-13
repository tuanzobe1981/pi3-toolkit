#pragma once

// Cost-aware LCD windows. All offsets are inclusive. No allocations, no
// frame-dependent recursion. The scan visits changed pixels once. Each
// projection groups two adjacent positions, but retains exact pixel bounds.
namespace tft_regions {
constexpr int Width=480, Height=320, MaxWindows=56;
struct Box {
    int x0=Width,y0=Height,x1=-1,y1=-1;
    bool empty()const{return x1<0;}
    void point(int x,int y){
        if(x<x0)x0=x;
        if(x>x1)x1=x;
        if(y<y0)y0=y;
        if(y>y1)y1=y;
    }
    void add(const Box& b){
        if(!b.empty()){point(b.x0,b.y0);point(b.x1,b.y1);}
    }
    int area()const{return empty()?0:(x1-x0+1)*(y1-y0+1);}
};
struct Plan {
    Box win[MaxWindows];
    int n=0, cost=0;
    bool append(Box b,int setup){
        if(n>=MaxWindows)return false;
        win[n++]=b;cost+=b.area()+setup;return true;
    }
};
struct Projection {
    Box bins[Width/2];
    int size=0;
    void point(int slot,int x,int y){
        bins[slot/2].point(x,y);
        if(slot/2>=size)size=slot/2+1;
    }
    void reset(){
        for(int i=0;i<size;++i)bins[i]=Box{};
        size=0;
    }
    // Minimize estimated wire pixels plus an overhead for each LCD window.
    // Dynamic programming considers every partition along this axis. A
    // bounded work counter keeps even random fragmented input predictable.
    bool appendTo(Plan& plan,int setup,int& budget){
        int n=0;
        for(int i=0;i<size;++i)if(!bins[i].empty())bins[n++]=bins[i];
        if(!n)return true;
        int work=n*(n+1)/2;
        if(work>budget)return false;
        budget-=work;
        int best[Width/2+1]={},parent[Width/2+1]={};
        for(int i=1;i<=n;++i){
            int cost=0x3fffffff;
            Box span;
            for(int j=i-1;j>=0;--j){
                span.add(bins[j]);
                int v=best[j]+setup+span.area();
                if(v<=cost){cost=v;parent[i]=j;}
            }
            best[i]=cost;
        }
        for(int i=n;i;){
            Box span;
            const int j=parent[i];
            while(i>j)span.add(bins[--i]);
            if(!plan.append(span,setup))return false;
        }
        return true;
    }
};
inline Plan diff(const unsigned short* current,const unsigned short* previous,unsigned hz){
    // Heuristic only. 11 command bytes plus ~200 us of spidev + GPIO work
    // expressed in pixel units, so higher clocks favour fewer small windows.
    const int setup=4+int(hz/120000);
    Plan best,bands;
    Projection rows,cols,strip;
    Box all;
    int changed=0,budget=70000,last=-1;
    bool possible=true;
    for(int y=0;y<Height;++y){
        const auto *a=current+Width*y,*b=previous+Width*y;
        if(__builtin_memcmp(a,b,Width*sizeof(*a))==0)continue;
        if(possible && last>=0 && y-last>=4){
            possible=strip.appendTo(bands,setup,budget);
            strip.reset();
        }
        last=y;
        for(int x=0;x<Width;++x){
            if(a[x]==b[x])continue;
            all.point(x,y);++changed;
            rows.point(y,x,y);cols.point(x,x,y);
            if(possible)strip.point(x,x,y);
        }
    }
    if(all.empty())return best;
    best.append(all,setup);
    // A dense change (e.g., a page switch) needs only a single address setup.
    if(changed*100>=all.area()*94 || all.area()-changed<=setup)return best;
    if(possible && strip.appendTo(bands,setup,budget) && bands.cost<best.cost)best=bands;
    int axisBudget=44000;
    Plan byRow,byCol;
    if(rows.appendTo(byRow,setup,axisBudget)&&byRow.cost<best.cost)best=byRow;
    if(cols.appendTo(byCol,setup,axisBudget)&&byCol.cost<best.cost)best=byCol;
    // The one-owner backend sends the plan in natural scan order.
    for(int i=1;i<best.n;++i){
        Box b=best.win[i];
        int k=i;
        while(k && (best.win[k-1].y0>b.y0 ||
                    (best.win[k-1].y0==b.y0&&best.win[k-1].x0>b.x0))){
            best.win[k]=best.win[k-1];--k;
        }
        best.win[k]=b;
    }
    return best;
}
} // namespace tft_regions
