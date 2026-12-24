#pragma once
// Exact inner cuts in a sequence of strips on a declared outer menu.
// Candidate templates can extend across strip boundaries. Only their
// intersection with the current strip may be used by this transition.
#include "split.hpp"
#include <numeric>
#include <string>

namespace packing {
struct Stage {
    Area score=0;
    int previous=-1;
    Pick placed;
};
// Dominance on start, end and available width for a fixed vertical cut pair.
// Among templates with identical vertical support retain the widest.
inline Pick stack_pick(Stack& s,const std::vector<int>& ys) {
    if(s.clipped.empty())return {};
    if(s.clipped.size()>16) {
        // space is already sorted by y ascending then v descending.
        int kept=0;
        int end=-1, largest=0, first=-1;
        for(auto b:s.clipped) {
            if(b.y!=first){first=b.y;largest=0;}
            if(b.width()<=largest)continue;
            largest=b.width();
            if(kept && s.clipped[kept-1].y==b.y && end==b.v)
                s.clipped[kept-1]=b;
            else {
                s.clipped[kept++]=b;
                end=b.v;
            }
        }
        s.clipped.resize(kept);
    }
    return Split<Stack>(ys,s).solve();
}

Group lane(Rect room,Group free,const Group& reference,int step,int span){
    // A cut p is just to the right of an island. A new strip begins
    // at p+Gap. The leftmost virtual cut includes the left margin.
    std::vector<int> cuts={room.x-Gap,room.u};
    // A first strip may leave space empty even before an island would
    // fit. Otherwise a span limit can accidentally trim the far edge.
    for(int p=room.x-Gap+step;p<room.x+Min;p+=step)cuts.push_back(p);
    for(int p=room.x+Min;p<room.u;p+=step)cuts.push_back(p);
    for(Rect r:reference) {
        cuts.push_back(r.x-Gap);
        cuts.push_back(r.u);
    }
    std::sort(cuts.begin(),cuts.end());
    cuts.erase(std::unique(cuts.begin(),cuts.end()),cuts.end());
    int n=int(cuts.size());
    std::vector<Stage> dp(n);
    std::vector<int> ys(room.height()+Gap+1);
    std::iota(ys.begin(),ys.end(),room.y-Gap);
    std::sort(free.begin(),free.end(),[](Rect a,Rect b) {
        if(a.y!=b.y)return a.y<b.y;
        if(a.v!=b.v)return a.v>b.v;
        return a<b;
    });
    // Index by the possible start cut to avoid traversing distant
    // templates. Use a small batch of consecutive cuts for each bucket.
    constexpr int Batch=10;
    std::vector<Group> index((n+Batch-1)/Batch);
    for(int i=0;i<n;i+=Batch) {
        int l=cuts[i]+Gap;
        int r=cuts[std::min(n-1,i+Batch-1)]+Gap+span;
        auto &items=index[i/Batch];
        for(Rect b:free) if(b.u-l>=Min&&r-b.x>=Min)items.push_back(b);
    }
    Stack fixed;
    for(int i=0;i<n;++i) {
        if(i && dp[i-1].score>dp[i].score)dp[i]={dp[i-1].score,i-1,{}};
        int l=cuts[i]+Gap;
        for(int j=i+1;j<n;++j) {
            int r=cuts[j];
            if(r-l>span)break;
            if(r-l<Min)continue;
            if(dp[j].score>=dp[i].score+Area(std::min(r-l,Max))*2*Max)continue;
            fixed.clipped.clear();
            for(Rect b:index[i/Batch]) {
                b.x=std::max(l,b.x);
                b.u=std::min({r,b.u,b.x+Max});
                if(b.width()>=Min)fixed.clipped.push_back(b);
            }
            auto pick=stack_pick(fixed,ys);
            if(dp[j].score<dp[i].score+pick.value)
                dp[j]={dp[i].score+pick.value,i,pick};
        }
    }
    Group answer;
    for(int pos=n-1;pos>0;pos=dp[pos].previous) {
        auto add=dp[pos].placed.boxes();
        answer.insert(answer.end(),add.begin(),add.end());
    }
    check(total(answer)==dp.back().score,"strip reconstruction");

    return answer;
}

Rect orient(Rect b,int direction,int w,int h,bool undo=false){
    if(undo && (direction&1))b=b.transpose();
    if(direction&2){
        if(direction&1)b={w-b.u,b.y,w-b.x,b.v};
        else b={b.x,h-b.v,b.u,h-b.y};
    }
    if(!undo && (direction&1))b=b.transpose();
    return b;
}
} // namespace packing
