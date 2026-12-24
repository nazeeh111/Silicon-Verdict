// Optimize one or two islands with unrestricted Euclidean separation.
// The one-dimensional pairs are special cases of the horizontal cut.
#pragma once
#include "split.hpp"

namespace packing {
struct Range {
    int a,b;
};
inline Range extent(int left,int right,int budget,bool priority) {
    int x=priority?std::min(left,budget-Min):std::min(left,budget-right);
    x=std::max(x,Min);
    return {x,std::min(right,budget-x)};
}
inline Rect reflect(Rect r) {return {-r.u,r.y,-r.x,r.v};}

struct Corner {
    Rect box;
    int w,h;
    int weight;
    explicit Corner(Rect b):box(b),w(std::min(Max,b.width())),h(std::min(Max,b.height())),weight(w*h){}
};

inline void diagonal(Pick& best,const Corner& lo,const Corner& hi,bool mirror) {
    int width=hi.box.u-lo.box.x;
    int height=hi.box.v-lo.box.y;
    if(width<2*Min+1||height<2*Min+1)return;
    const int p=std::max(1,clearance[std::min(Gap,height-2*Min)]);
    const int q=std::min(Gap-1,width-2*Min);
    // For each non-dominated diagonal gap, keep each outer corner at its
    // maximal template's outer corner. The two width budgets and the two
    // height budgets are independent. The objective is bilinear so a
    // maximizing extreme allocation exists on each axis.
    for(int dx=p;dx<=q;++dx){
        int dy=clearance[dx];
        if(dy>=Gap||dy==clearance[dx-1])continue;
        int sx=width-dx, sy=height-dy;
        auto x=extent(lo.w,hi.w,sx,false), y=extent(lo.h,hi.h,sy,false);
        auto u=extent(lo.w,hi.w,sx,true), v=extent(lo.h,hi.h,sy,true);
        if(std::max(x.a,u.a)*std::max(y.a,v.a)+std::max(x.b,u.b)*std::max(y.b,v.b)<=best.value)continue;
        for(auto w:{x,u})for(auto h:{y,v}){
            int value=w.a*h.a+w.b*h.b;
            if(value<=best.value)continue;
            Rect l{lo.box.x,lo.box.y,lo.box.x+w.a,lo.box.y+h.a};
            Rect r{hi.box.u-w.b,hi.box.v-h.b,hi.box.u,hi.box.v};
            best.size=2;
            best.value=value;
            best.r[0]=mirror?reflect(l):l;
            best.r[1]=mirror?reflect(r):r;
        }
    }
}

inline Pick axis_pair(const Group& space){
    auto yy=cuts(space,true);
    Stack all;
    for(auto r:space){
        r.u=std::min(r.u,r.x+Max);
        all.clipped.push_back(r);
    }
    return Split<Stack>(yy,all).solve();
}

inline Pick pairs(Group space){
    Pick result=axis_pair(space);
    for(auto& r:space)r=r.transpose();
    Pick other=axis_pair(space);
    if(other.value>result.value){
        result=other;
        for(int i=0;i<result.size;++i)result.r[i]=result.r[i].transpose();
    }
    for(bool reflect_x:{false,true}){
        std::vector<Corner> candidates;
        for(auto r:space)candidates.emplace_back(reflect_x?reflect(r):r);
        std::sort(candidates.begin(),candidates.end(),[](const Corner& a,const Corner& b){
            if(a.weight!=b.weight)return a.weight>b.weight;
            return a.box<b.box;
        });
        for(const auto& a:candidates){
            if(a.weight+candidates.front().weight<=result.value)break;
            for(const auto& b:candidates){
                if(a.weight+b.weight<=result.value)break;
                Pick answer=result;
                diagonal(answer,a,b,reflect_x);
                if(answer.value>result.value){
                    result=answer;
                    for(int i=0;i<result.size;++i)result.r[i]=result.r[i].transpose();
                }
            }
        }
    }
    return result;
}
} // namespace packing
