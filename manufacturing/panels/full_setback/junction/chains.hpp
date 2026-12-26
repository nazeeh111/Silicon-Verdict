// Group all permissible fill supports, then bound each group independently.
// A support may exceed the individual side caps. Coordinates are grid units.
#pragma once
#include "../space.hpp"
#include <map>
#include <numeric>

namespace packing {
struct Union {
    std::vector<int> h, size;
    explicit Union(int n):h(n),size(n,1) {std::iota(h.begin(),h.end(),0);}
    int root(int x) {
        while(x!=h[x]) {h[x]=h[h[x]];x=h[x];}
        return x;
    }
    void join(int x,int y) {
        int a=root(x),b=root(y);
        if(a==b)return;
        if(size[a]<size[b])std::swap(a,b);
        h[b]=a;size[a]+=size[b];
    }
};
struct Piece {
    Group free,init;
    Rect span;
};
inline std::vector<Piece> partition(const Group& fill,Group space){
    // Supports whose lower left corners occupy the same Min by Min cell
    // overlap. Only compare distinct cells, with envelope rejection first.
    std::sort(space.begin(),space.end());
    std::map<std::pair<int,int>,int> index;
    std::vector<Piece> cells;
    for(auto r:space) {
        auto k=index.emplace(std::make_pair(r.x/Min,r.y/Min),int(cells.size()));
        if(k.second)cells.push_back({{},{},r});
        auto& cell=cells[k.first->second];
        cell.span=envelope(cell.span,r);
        cell.free.push_back(r);
    }
    Union sets(cells.size());
    auto hit=[](const Piece& a,const Piece& b) {
        for(auto r:a.free)if(intersects(r,b.span))
            for(auto s:b.free)if(intersects(r,s))return true;
        return false;
    };
    for(int i=0;i<int(cells.size());i++) {
        auto& a=cells[i];
        for(int j=i+1;j<int(cells.size());j++) {
            auto& b=cells[j];
            if(b.span.x>=a.span.u+Gap)break;
            if(sets.root(i)!=sets.root(j)&&intersects(a.span,b.span)&&hit(a,b))sets.join(i,j);
        }
    }
    std::map<int,int> ids;
    std::vector<Piece> groups;
    for(int i=0;i<int(cells.size());i++) {
        auto x=ids.emplace(sets.root(i),int(groups.size()));
        if(x.second)groups.push_back({{},{},cells[i].span});
        auto& g=groups[x.first->second];
        g.span=envelope(g.span,cells[i].span);
        g.free.insert(g.free.end(),cells[i].free.begin(),cells[i].free.end());
    }
    for(auto& g:groups)std::sort(g.free.begin(),g.free.end());
    for(auto r:fill) {
        bool found=false;
        for(auto& g:groups)if(envelope(g.span,r)==g.span) {
            for(auto b:g.free) {
                if(b.x>r.x)break;
                if(envelope(b,r)==b){g.init.push_back(r);found=true;break;}
            }
            if(found)break;
        }
        check(found,"missed legal island");
    }
    return groups;
}

// A horizontal section through a connected interval of available material
// has at most k strips of width <= Max, with k-1 gaps. Maximize over k.
inline Area line_ceiling(int length) {
    int k=(length+Gap)/(Max+Gap);
    int m=(length+Gap)/(Min+Gap);
    return std::max(k*Max,k<m?length-k*Gap:0);
}
inline Area sections(const Group& free) {
    std::map<int,std::vector<Delta>> sweep;
    for(auto b:free) {
        sweep[b.y].push_back({b.x,b.u, 1});
        sweep[b.v].push_back({b.x,b.u,-1});
    }
    std::map<int,int> cuts;
    Area sum=0, row=0;
    int last=0;
    auto update=[&](int x,int value) {if(!(cuts[x]+=value))cuts.erase(x);};
    for(auto& [y,deltas]:sweep) {
        sum+=(y-last)*row;
        for(auto d:deltas) {update(d.l,d.sign);update(d.r,-d.sign);}
        row=0;
        int l=0,depth=0;
        for(auto [x,delta]:cuts) {
            if(depth==0)l=x;
            depth+=delta;
            if(depth==0)row+=line_ceiling(x-l);
        }
        check(depth==0,"unbalanced sweep");
        last=y;
    }
    return sum;
}

struct Range {
    int low=INT32_MAX,high=-1;
    void admit(Rect r) {low=std::min(low,r.y);high=std::max(high,r.v);}
    int span()const{return high-low;}
};
inline int budget(const Range& a,const Range& b,int gap){
    // If the horizontal gap is short the y intervals must be disjoint.
    // Bound the sum of both heights using their outermost possible faces.
    if(a.high<0||b.high<0)return 0;
    return std::min(2*Max,std::max(a.high-b.low,b.high-a.low)-clearance[gap]);
}
struct Step {
    Area value=0;
    int from=0,limit=0;
    Rect last;
};
struct Bound {
    Area value;
    Group witness;
    bool chain;
};
// If no column can carry two islands at once, project onto x. Compute a
// separate lower bound on required separation for every pair of end faces.
// Width and height caps apply before the dynamic program. Never assume that
// a relaxed solution is feasible without checking its actual rectangles.
inline Bound chain(Group free,Rect span,bool floors) {
    int begin=span.x,end=span.u;
    for(auto& r:free){r.x-=begin;r.u-=begin;}
    end-=begin;
    std::sort(free.begin(),free.end());
    std::vector<Range> at(end+1),start(end+1),finish(end+1);
    for(auto r:free) {
        for(int x=r.x;x<r.u;x++) {
            at[x].admit(r);
            if(at[x].span()>=2*Min+Gap) {
                // Count vertical sections in this orientation. A horizontal
                // bound is obtained in the separate transposed call.
                for(auto& t:free)t=t.transpose();
                return {sections(free),{},false};
            }
            if(x+Min<=r.u)start[x].admit(r);
            if(x+1-Min>=r.x)finish[x+1].admit(r);
        }
    }
    std::vector<int> height(end+1),bottom(end+1),prefix(end+1);
    // best[u][0] is unrestricted. Positive indices p cap the last
    // height at Min+p-1. Only create caps that a short gap could need.
    std::vector<std::vector<Step>> best(end+1);
    for(int u=0;u<=end;u++){
        int cap=0;
        for(int x=u;!floors&&x<=end&&x<u+Gap;++x)
            cap=std::max(cap,budget(finish[u],start[x],x-u)-2*Min+1);
        best[u].resize(cap+1);
    }
    size_t k=0;
    for(int x=0;x<=end;x++){
        auto& row=best[x];
        for(int p=2;p<int(row.size());p++)
            if(row[p-1].value>row[p].value)row[p]=row[p-1];
        prefix[x]=(x>0&&best[prefix[x-1]][0].value>=row[0].value)?prefix[x-1]:x;
        // At each end keep the tallest support starting no later than x.
        // Heights are monotone in the end index, so stop on domination.
        while(k<free.size()&&free[k].x==x) {
            auto r=free[k++];
            int h=std::min(Max,r.height());
            for(int u=r.u;u>=0 && height[u]<h;--u){height[u]=h;bottom[u]=r.y;}
        }
        if(start[x].high<0)continue;
        int full=std::max(0,x-Gap),before=prefix[full];
        Step base{best[before][0].value,before,0,{}};
        std::vector<Step> links(1,base);
        for(int e=full+1;e<=x;e++){
            if(best[e][0].value<=base.value)continue;
            int count=budget(finish[e],start[x],x-e)-2*Min+1;
            // Earlier comparison. Test the minimum possible combined
            // height, then let any supported heights use that transition.
            if(floors){
                if(count>0){
                    base={best[e][0].value,e,0,{}};
                    links[0]=base;
                }
                continue;
            }
            for(int index=1;index<=count;index++){
                int cap=count+1-index;
                auto v=best[e][cap].value;
                if(v<=base.value)break;
                if(index>=int(links.size()))links.push_back(base);
                if(v>links[index].value)links[index]={v,e,cap,{}};
            }
        }
        for(int u=x+Min;u<=std::min(x+Max,end)&&height[u];u++){
            auto& dest=best[u];
            auto add=[&](int h,const Step& old){
                Area score=old.value+Area(u-x)*h;
                int slot=h-Min+1;
                if(score<=dest[0].value&&(slot>=int(dest.size())||score<=dest[slot].value))return;
                Step candidate{score,old.from,old.limit,
                    {x+begin,bottom[u],u+begin,bottom[u]+h}};
                if(score>dest[0].value)dest[0]=candidate;
                if(slot<int(dest.size())&&score>dest[slot].value)dest[slot]=candidate;
            };
            add(height[u],base);
            int limit=std::min(height[u]-Min+2,int(std::max(dest.size(),links.size())));
            for(int p=1;p<limit;++p)add(Min+p-1,p<int(links.size())?links[p]:base);
        }
    }
    auto opt=best[prefix[end]][0];
    Group witness;
    for(auto s=opt;s.value>0;s=best[s.from][s.limit])witness.push_back(s.last);
    check(total(witness)==opt.value,"chain traceback error");
    return {opt.value,witness,true};
}
} // namespace packing
