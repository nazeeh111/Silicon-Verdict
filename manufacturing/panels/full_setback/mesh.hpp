// Rectangular fill with arbitrary recursive cuts from two finite menus.
// A cut k leaves the interval [k,k+Gap] vacant. The two virtual cuts
// beyond the edges limit coordinates but consume no area in the room.
#pragma once
#include "space.hpp"

namespace packing::mesh {
using Menu = std::vector<int>;
struct Span {
    int a,b;              // First/last usable coordinates, half-open.
    int skip_low,skip_high;
    std::vector<std::pair<int,int>> splits;
};
struct Clip {int id, length;};
struct Axis {
    Menu cuts;
    std::vector<Span> spans;
    int full=0;
    Axis(int first,int last,Menu grid) {
        check(last-first>=Min,"short window");
        for(int p:grid) if(first+Min<=p && p+Gap+Min<=last) cuts.push_back(p);
        cuts.push_back(first-Gap);cuts.push_back(last);
        std::sort(cuts.begin(),cuts.end());
        cuts.erase(std::unique(cuts.begin(),cuts.end()),cuts.end());
        int n=int(cuts.size());
        std::vector<std::vector<int>> ids(n,Menu(n,0));
        spans.push_back({0,0,0,0,{}}); // Empty state.
        for(int len=1;len<n;++len)for(int i=0,j=len;j<n;++i,++j){
            int a=cuts[i]+Gap,b=cuts[j];
            if(b-a<Min)continue;
            Span s{a,b,ids[i+1][j],ids[i][j-1],{}};
            for(int k=i+1;k<j;++k){
                if(ids[i][k] && ids[k][j])
                    s.splits.emplace_back(ids[i][k],ids[k][j]);
            }
            ids[i][j]=int(spans.size());
            spans.push_back(std::move(s));
        }
        full=ids[0][n-1];
        check(full>0 && full==int(spans.size())-1,"invalid full interval");
    }
    // A single box fitting a shorter menu span is inherited in the DP.
    // Therefore register it only for spans it cannot vacate at either end.
    void options(int a,int b,std::vector<Clip>& result)const{
        result.clear();
        for(int i=1;i<=full;++i){
            auto& s=spans[i];
            int left=std::max(a,s.a), right=std::min(b,s.b);
            int length=std::min(Max,right-left);
            if(length<Min)continue;
            if(s.skip_low && right-std::max(a,spans[s.skip_low].a)>=length)continue;
            if(s.skip_high && std::min(b,spans[s.skip_high].b)-left>=length)continue;
            result.push_back({i,length});
        }
    }
};

struct Cell {
    Area value=0;
    int code=0;
    void update(Area v,int c) {if(v>value){value=v;code=c;}}
};

class Layout {
    const Group& free;
    Axis x,y;
    std::vector<Cell> table;
    Cell& at(int i,int j){return table[size_t(i)*y.spans.size()+j];}
    void trace(int i,int j,Group& out){
        auto& a=x.spans[i];auto& b=y.spans[j];
        int c=at(i,j).code;
        if(!c)return;
        if(c>0){
            Rect r=free[c-1];
            r.x=std::max(a.a,r.x);r.u=std::min({r.u,a.b,r.x+Max});
            r.y=std::max(b.a,r.y);r.v=std::min({r.v,b.b,r.y+Max});
            check(r.width()>=Min && r.height()>=Min &&
                  r.area()==at(i,j).value,"leaf");
            out.push_back(r);
        } else if(c==-1)trace(a.skip_low,j,out);
        else if(c==-2)trace(a.skip_high,j,out);
        else if(c==-3)trace(i,b.skip_low,out);
        else if(c==-4)trace(i,b.skip_high,out);
        else {
            int k=-5-c;
            if(k%2==0){
                auto [l,r]=a.splits.at(k/2);
                trace(l,j,out);trace(r,j,out);
            }else{
                auto [l,r]=b.splits.at(k/2);
                trace(i,l,out);trace(i,r,out);
            }
        }
    }
public:
    Layout(Rect room,const Group& templates,Menu xx,Menu yy):
        free(templates),x(room.x,room.u,xx),y(room.y,room.v,yy),
        table(x.spans.size()*y.spans.size()){}
    Group solve(){
        std::vector<Clip> xs,ys;
        for(int k=0;k<int(free.size());++k){
            Rect r=free[k];
            x.options(r.x,r.u,xs);y.options(r.y,r.v,ys);
            for(auto a:xs)for(auto b:ys)
                at(a.id,b.id).update(Area(a.length)*b.length,k+1);
        }
        for(int i=1;i<=x.full;++i) for(int j=1;j<=y.full;++j){
            auto& a=x.spans[i];auto& b=y.spans[j];
            Cell& v=at(i,j);
            v.update(at(a.skip_low,j).value,-1);
            v.update(at(a.skip_high,j).value,-2);
            v.update(at(i,b.skip_low).value,-3);
            v.update(at(i,b.skip_high).value,-4);
            int code=-5;
            for(auto [l,r]:a.splits){
                v.update(at(l,j).value+at(r,j).value,code);
                code-=2;
            }
            code=-6;
            for(auto [l,r]:b.splits){
                v.update(at(i,l).value+at(i,r).value,code);
                code-=2;
            }
        }
        Group out;
        trace(x.full,y.full,out);
        check(total(out)==at(x.full,y.full).value,"area reconstruction");
        return out;
    }
    size_t states() const{return table.size();}
};
} // namespace packing::mesh
