// SPDX-License-Identifier: Apache-2.0
#include "row.hpp"
#include <iterator>
#include <set>
#include <string>
namespace packing::edge {

struct Orientation {
    int side,w,h;
    Orientation(Rect room, int direction):side(direction) {
        check(side>=0 && side<4 && room.x==Gap && room.y==Gap,"orientation");
        if (side%2) room=room.transpose();
        w=room.width();
        h=room.height();
    }
    Rect reflect(Rect r) const {return {r.x,h-r.v,r.u,h-r.y};}
    Rect normal(Rect r) const {
        if (side%2) r=r.transpose();
        r={r.x-Gap,r.y-Gap,r.u-Gap,r.v-Gap};
        return side>=2 ? reflect(r):r;
    }
    Rect original(Rect r) const {
        if (side>=2) r=reflect(r);
        r={r.x+Gap,r.y+Gap,r.u+Gap,r.v+Gap};
        return side%2 ? r.transpose():r;
    }
};

inline Menu alternatives(Rect r,const Group& fixed,int height,int pitch) {
    int low=std::max(1,r.v-Max),high=height;
    for (Rect f:fixed) {
        int d=std::max({0,r.x-f.u,f.x-r.u});
        if (d>=Gap) continue;
        int separation=clearance[d];
        if (f.v<=r.y) low=std::max(low,f.v+separation);
        else high=std::min(high,f.y-separation);
    }
    check(low<=r.y && high>=r.v,"lost original neighbor");
    // Above Max+Gap every base rectangle is compatible. Once the
    // neighbor height reaches Max, moving it away cannot reduce the score.
    int stop=std::min(high-Min,Max+Gap);
    std::set<int> faces={low,r.y,stop};
    for (int a:{r.v-Min,high-Max}) if (a>=low && a<=stop) faces.insert(a);
    if (pitch>0) for(int a=low;a<=stop;a+=pitch) faces.insert(a);
    Menu out{r.x,r.u,{{}}};
    for (int y:faces) out.options.push_back({r.x,y,r.u,std::min(y+Max,high)});
    return out;
}

inline Group subtract(const Group& a,const Group& b) {
    Group out;
    std::set_difference(a.begin(),a.end(),b.begin(),b.end(),std::back_inserter(out));
    return out;
}

void verify(const Tile& t) {
    for (size_t i=0;i<t.fill.size();++i) {
        auto b=t.fill[i];
        check(b.width()>=Min && b.width()<=Max && b.height()>=Min &&
              b.height()<=Max && envelope(t.room,b)==t.room,"shape");
        for (auto w:t.wires)
            if (w.u+Gap>b.x && w.x<b.u+Gap) check(!intersects(b,w),"wire");
        for (size_t j=0;j<i;++j) check(!intersects(t.fill[j],b),"islands");
    }
}

void stage(Tile& t,int side,int style,int stride,int pitch) {
    check(style>=0 && style<=4 && pitch>=0 && stride>0,"settings");
    Orientation orient(t.room,side);
    Group fixed,candidates,loose,base,remain;
    for (Rect w:t.wires) fixed.push_back(orient.normal(w));
    for (Rect b:t.fill) {
        Rect r=orient.normal(b);
        if (r.y==0) base.push_back(r);
        else if (style && r.y<Max+Gap) candidates.push_back(r);
        else {fixed.push_back(r);remain.push_back(b);}
    }
    std::sort(candidates.begin(),candidates.end(),[&](Rect a,Rect b) {
        if (style==1 || style==2) {
            if (a.y!=b.y) return style==1 ? a.y<b.y : a.y>b.y;
        }
        return style==4 ? b<a : a<b;
    });
    for (Rect b:candidates) {
        bool clear=true;
        for (Rect r:loose)
            if (b.x<r.u+Gap && r.x<b.u+Gap) {clear=false;break;}
        if (clear) loose.push_back(b);
        else {fixed.push_back(b);remain.push_back(orient.original(b));}
    }
    std::sort(loose.begin(),loose.end());
    std::vector<Menu> menus;
    int count=0;
    for (auto b:loose) {
        menus.push_back(alternatives(b,fixed,orient.h,pitch));
        count+=int(menus.back().options.size());
    }
    auto result=Row(orient.w,fixed,menus).solve(base,stride);
    Area before=total(base)+total(loose);
    check(result.score>=before,"failed to retain previous row");
    Group proposed=remain;
    for (Rect r:result.fill) proposed.push_back(orient.original(r));
    std::sort(proposed.begin(),proposed.end());
    check(total(proposed)-total(t.fill)==result.score-before,"gross area");
    auto removed=subtract(t.fill,proposed),added=subtract(proposed,t.fill);
    check(removed.size()+proposed.size()==added.size()+t.fill.size(),"move accounting");
    // The component solver handles fixed clearance. This independently
    // checks the translated boxes, including zero-gain proposals.
    for (auto r:added) {
        check(envelope(t.room,r)==t.room && r.width()>=Min && r.height()>=Min &&
            r.width()<=Max && r.height()<=Max,"bounds after rotation");
        for (auto v:t.wires) check(!intersects(r,v),"rotated wire");
        for (auto v:proposed) if (!(r==v)) check(!intersects(r,v),"rotated fill");
    }
    check(std::adjacent_find(proposed.begin(),proposed.end())==proposed.end(),"duplicate island");
    std::cout<<"step "<<side<<" "<<style<<" "<<stride<<" "<<pitch<<" "
        <<base.size()<<" "<<loose.size()<<" "<<count<<" "<<result.intervals<<" "
        <<before*25<<" "<<result.score*25<<" "<<total(t.fill)*25<<" "
        <<total(proposed)*25<<" "<<removed.size()<<" "<<added.size()<<"\n";
    write_group(removed);
    write_group(added);
    std::cout.flush();
    if (result.score>before) t.fill.swap(proposed);
}
} // namespace packing::edge

int main(int argc,char** argv) try {
    using namespace packing;
    check(argc>=5 && (argc-1)%4==0,"provide side style stride pitch for each stage");
    auto t=read_tile(std::cin);
    std::sort(t.fill.begin(),t.fill.end());
    edge::verify(t);
    for(int i=1;i<argc;i+=4) {
        edge::stage(t,std::stoi(argv[i]),std::stoi(argv[i+1]),std::stoi(argv[i+2]),std::stoi(argv[i+3]));
        if (total(t.fill)*25+5212009100LL>=10961425440LL) break;
    }
    edge::verify(t);
    std::cout<<"final "<<t.fill.size()<<" "<<total(t.fill)*25<<"\n";
    write_group(t.fill);
    return 0;
} catch(const std::exception& e) {std::cerr<<e.what()<<"\n";return 2;}
