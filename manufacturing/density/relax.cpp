// Within a window, find a best single rectangle or two separated by an
// axis-parallel gap. All coordinates are in 5 nm steps, including clearances.
#include <algorithm>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <vector>
using Count = std::int64_t;
#ifdef SV_TINY_TEST
constexpr int small = 3, large = 7, gap = 2, pitch = 5;
#else
constexpr int small = 200, large = 1000, gap = 84, pitch = 5;
#endif
struct Box {int x=0, y=0, u=0, v=0;};
int area(Box b) {return (b.u-b.x)*(b.v-b.y);}
Box transpose(Box b){return {b.y,b.x,b.v,b.u};}
int distance(Box a, Box b){
    int x=std::max({0,a.x-b.u,b.x-a.u});
    int y=std::max({0,a.y-b.v,b.y-a.v});
    return x*x+y*y;
}
void check(bool p){if(!p)throw std::runtime_error("bad packing");}
int read(int maxval=420000){
    int n; check(bool(std::cin>>n)&&n>=0&&n<=maxval); return n;
}
int coord(){int t=read();check(t%pitch==0);return t/pitch;}
Box get(int w,int h){
    Box b{coord(),coord(),coord(),coord()};
    check(b.x<b.u && b.y<b.v && b.u<=w && b.v<=h);
    return b;
}
struct Span {int pos, height;};
struct Choice {Box a,b;};
int total(Choice c){return area(c.a)+area(c.b);}

// An allowed block of w x h consecutive origins covers a rectangle of
// (w + small - 1) x (h + small - 1) lattice units. For every row, compute
// the largest such rectangle using origins on or before it. A second
// sweep in reverse yields a suffix maximum for every possible split.
Choice choose(Box win, const std::vector<Box>& obs) {
    int cols=win.u-win.x-small+1,rows=win.v-win.y-small+1;
    check(rows>0&&cols>0&&rows<=3000&&cols<=3000);
    int halo[gap], dx=gap-1;
    for(int dy=0;dy<gap;dy++){
        while(dx*dx+dy*dy>=gap*gap)--dx;
        halo[dy]=dx;
    }
    std::vector<unsigned char> free(Count(rows)*cols,1);
    for(Box b:obs){
        int lo=std::max(win.y,b.y-small-gap+1);
        int hi=std::min(win.y+rows,b.v+gap);
        for(int y=lo;y<hi;y++){
            int r=halo[std::max({0,b.y-y-small,y-b.v})];
            int x1=std::max(win.x,b.x-small-r),x2=std::min(win.x+cols,b.u+r+1);
            auto base=free.begin()+(y-win.y)*cols;
            if(x2>x1)std::fill(base+(x1-win.x),base+(x2-win.x),0);
        }
    }
    Choice best;
    std::vector<Box> prefix(rows);
    std::vector<Span> stack(cols+1);
    for(int rev=0;rev<=1;++rev){
        Box current;
        std::vector<int> hist(cols);
        for(int i=0;i<rows;i++){
            int y=rev?rows-1-i:i;
            int num=0;
            auto line=free.data()+y*cols;
            for(int j=0;j<=cols;++j){
                int h=0,l=j;
                if(j<cols)h=hist[j]=line[j]?hist[j]+1:0;
                while(num&&stack[num-1].height>h){
                    Span p=stack[--num];
                    l=p.pos;
                    int height=std::min(large,p.height+small-1),width=std::min(large,j-l+small-1);
                    if(height*width>area(current)){
                        int bottom=win.y+y+(rev?0:small-height);
                        current={win.x+l,bottom,win.x+l+width,bottom+height};
                    }
                }
                if(h&&(!num||h>stack[num-1].height))stack[num++]={l,h};
            }
            if(!rev)prefix[y]=current;
            else if(y>=small+gap){
                Choice c{prefix[y-small-gap],current};
                if(total(c)>total(best))best=c;
            }
        }
        if(area(current)>total(best))best={current,{}};
    }
    if(!area(best.a))std::swap(best.a,best.b);
    return best;
}

#ifndef SV_PAIR_LIBRARY
int main()try{
    int w=coord(),h=coord(),n=read(100000),k=read(20000);
    int steps=read(20),radius=coord();
    check(radius>0&&radius<=500);
    std::vector<Box> all;
    for(int i=0;i<k+n;++i){
        Box b=get(w,h);
        if(i>=n)check(b.u-b.x>=small&&b.u-b.x<=large&&b.v-b.y>=small&&b.v-b.y<=large&&b.x>=gap&&b.y>=gap&&b.u<=w-gap&&b.v<=h-gap);
        all.push_back(b);
    }
    std::string tail;
    check(!(std::cin>>tail));
    for(int p=0;p<steps;++p){
        int count=int(all.size())-n,changed=0;
        bool swap=p%2;
        for(int t=0;t<count;t++){
            int idx=n+((p/2)%2?count-1-t:t);
            Box a=all[idx];
            Box win{std::max(gap,a.x-radius),std::max(gap,a.y-radius),std::min(w-gap,a.u+radius),std::min(h-gap,a.v+radius)};
            std::vector<Box> obs;
            for(int j=0;j<int(all.size());++j) {
                if(j==idx)continue;
                Box b=all[j];
                if(b.x-win.u>=gap||win.x-b.u>=gap||b.y-win.v>=gap||win.y-b.v>=gap)continue;
                check(distance(a,b)>=gap*gap);
                obs.push_back(swap?transpose(b):b);
            }
            Choice c=choose(swap?transpose(win):win,obs);
            check(total(c)>=area(a));
            if(total(c)==area(a))continue;
            for(Box b:obs)check(distance(c.a,b)>=gap*gap&&(!area(c.b)||distance(c.b,b)>=gap*gap));
            ++changed;
            all[idx]=swap?transpose(c.a):c.a;
            if(area(c.b)){
                check(distance(c.a,c.b)>=gap*gap);
                all.push_back(swap?transpose(c.b):c.b);
            }
        }
        Count sum=0;
        for(Box b:all)sum+=area(b);
        std::cerr<<p<<" "<<changed<<" "<<all.size()-n<<" "<<sum*pitch*pitch<<"\n";
    }
    for(int i=n;i<int(all.size());i++){
        Box b=all[i];
        std::cout<<b.x*pitch<<" "<<b.y*pitch<<" "<<b.u*pitch<<" "<<b.v*pitch<<"\n";
    }
}catch(const std::runtime_error& e){
    std::cerr<<e.what()<<"\n";return 2;
}
#endif
