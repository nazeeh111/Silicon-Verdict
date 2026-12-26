// One-site interruptions followed by coupled displacements. The proposals
// can lose area temporarily. Only a feasible net gain changes the incumbent.
#include "../axis.hpp"
#include <string>

namespace packing {
using Ids=std::vector<int>;
static Group touching(const Group& group,Rect bounds) {
    Group out;
    for (Rect r:group) if(intersects(r,bounds)) out.push_back(r);
    return out;
}
static Area absdiff(Rect a,Rect b) {
    return std::abs(a.x-b.x)+std::abs(a.y-b.y)+std::abs(a.u-b.u)+std::abs(a.v-b.v);
}
static bool legal(Rect a) {
    return a.width()>=Min&&a.width()<=Max&&a.height()>=Min&&a.height()<=Max;
}
static void verify(const Tile& t) {
    for (size_t i=0;i<t.fill.size();++i) {
        auto b=t.fill[i];
        check(legal(b)&&envelope(t.room,b)==t.room,"illegal box");
        for (auto w:t.wires)check(!intersects(w,b),"fixed overlap");
        for(size_t j=0;j<i;++j)check(!intersects(b,t.fill[j]),"self overlap");
    }
}
// Step along alternate axes. Rebuild contact constraints after every step.
static Group relax(Tile& p,bool vertical,int limit) {
    int idle=0;
    for(int k=0;k<limit && idle<2;++k) {
        auto q=faces::solve(p,vertical);
        idle=q==p.fill?idle+1:0;
        p.fill=std::move(q);
        vertical=!vertical;
    }
    return p.fill;
}
static Group cases(const Tile& t,int at,Rect room,int floor,int spacing) {
    Group blocks=touching(t.wires,room);
    for(int j=0;j<int(t.fill.size());++j)if(j!=at&&intersects(t.fill[j],room))blocks.push_back(t.fill[j]);
    Rect source=t.fill[at];
    auto all=free_rectangles(room,blocks);
    Group proposed;
    auto starts=[](int low,int high,int original,int edge){
        std::vector<int> v={low};
        if(high-low>Max) {
            v.push_back(high-Max);
            for(int s:{original,edge-Max,(low+high-Max)/2})
                if(s>low&&s<high-Max)v.push_back(s);
        }
        return v;
    };
    for(auto r:all) {
        int w=std::min(Max,r.width()),h=std::min(Max,r.height());
        if(Area(w)*h*100 < floor*source.area())continue;
        for(int x:starts(r.x,r.u,source.x,source.u))
            for(int y:starts(r.y,r.v,source.y,source.v)){
                Rect b{x,y,x+w,y+h};
                // The center line proposals can move a shape into any
                // part of the local cavity, including across a narrow gap.
                if(!(b==source))proposed.push_back(b);
            }
    }
    std::sort(proposed.begin(),proposed.end(),[](Rect a,Rect b){
        if(a.area()!=b.area())return a.area()>b.area();
        return a<b;
    });
    Group diverse;
    for(auto r:proposed){
        bool include=true;
        for(auto b:diverse) if(absdiff(b,r)<spacing){include=false;break;}
        if(include) diverse.push_back(r);
    }
    return diverse;
}
static void sweep(Tile& t,int span,int pad,int floor,int spacing,int rev) {
    std::sort(t.fill.begin(),t.fill.end());
    int n=t.fill.size();
    Area stage=total(t.fill);
    long long searches=0;
    int changes=0;
    for(int h=0;h<n;h++) {
        int i=rev?n-1-h:h;
        Rect target=t.fill[i];
        Rect box=window(target,pad,t.room);
        Ids ids={i};
        Rect bounds=box;
        Group rest;
        for(int j=0;j<n;j++) {
            if(j==i)continue;
            auto b=t.fill[j];
            if(distance2(target,b)<=span*span) {
                ids.push_back(j);
                bounds=envelope(bounds,b);
            } else rest.push_back(b);
        }
        if(ids.size()==1)continue;
        bounds=window(bounds,pad,t.room);
        Tile p{bounds,touching(t.wires,bounds),{}};
        for(auto r:rest)if(intersects(r,bounds))p.wires.push_back(r);
        for(int j:ids)p.fill.push_back(t.fill[j]);
        auto initial=p.fill;
        Group winner=initial;
        auto gain=total(initial);
        auto tries=cases(t,i,box,floor,spacing);
        tries.push_back(target);
        for(auto b:tries) {
            for(bool vertical:{false,true}) {
                p.fill=initial;
                p.fill[0]=b;
                auto now=relax(p,vertical,14);
                searches++;
                if(total(now)>gain) {gain=total(now);winner=now;}
            }
        }
        if(gain>total(initial)) {
            std::cout<<"edit "<<i<<" "<<ids.size()<<" "<<(gain-total(initial))*25<<"\n";
            write_group(initial);
            write_group(winner);
            std::cout.flush();
            for(int k=0;k<int(ids.size());k++)t.fill[ids[k]]=winner[k];
            ++changes;
        }
        if(h%150==0)std::cerr<<h<<" tests "<<searches<<" changes "<<changes<<" gain "<<(total(t.fill)-stage)*25<<std::endl;
    }
    std::cout<<"pass "<<span<<" "<<pad<<" "<<floor<<" "<<spacing<<" "<<rev<<" "<<searches<<" "<<changes<<" "<<25*(total(t.fill)-stage)<<"\n";
    std::cerr<<"DONE "<<searches<<" "<<changes<<" "<<25*(total(t.fill)-stage)<<std::endl;
}
}
int main(int argc,char**argv) {
    using namespace packing;
    auto t=read_tile(std::cin);
    check(argc>=6 && (argc-1)%5==0,"arity");
    verify(t);
    for(int k=1;k<argc;k+=5) {
        int span=std::stoi(argv[k]),pad=std::stoi(argv[k+1]),floor=std::stoi(argv[k+2]),step=std::stoi(argv[k+3]),rev=std::stoi(argv[k+4]);
        check(span>=Gap&&span<=1800&&pad>=0&&pad<=1300&&floor>=0&&floor<=100&&step>0&&step<=400&&(rev==0||rev==1),"settings");
        sweep(t,span,pad,floor,step,rev);
        verify(t);
    }
    std::sort(t.fill.begin(),t.fill.end());
    std::cout<<"final "<<t.fill.size()<<" "<<total(t.fill)*25<<"\n";
    write_group(t.fill);
}
