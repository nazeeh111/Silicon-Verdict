// Rectangular free space for a 5 nm origin grid. Coordinates are in grid steps.
// Like the line solver, use minimum-size squares to represent all larger
// rectangles. Expose the maximal empty rectangles to the partition search.
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <tuple>
#include <vector>

namespace packing {
using Area = std::int64_t;
#ifdef SMALL_ORACLE
constexpr int Min = 3, Max = 7, Gap = 5;
#else
constexpr int Min = 200, Max = 1000, Gap = 84;
#endif
constexpr int Pitch = 5;
struct Rect {
    int x=0, y=0, u=0, v=0;
    int width() const {return u-x;}
    int height() const {return v-y;}
    Area area() const {return Area(width())*height();}
    Rect transpose() const {return {y,x,v,u};}
    auto key() const {return std::tie(x,y,u,v);}
    bool operator<(const Rect& r) const {return key()<r.key();}
    bool operator==(const Rect& r) const {return key()==r.key();}
};
using Group = std::vector<Rect>;
inline Area total(const Group& g) {
    Area sum=0;
    for (Rect r:g) sum+=r.area();
    return sum;
}
inline int distance2(Rect a, Rect b) {
    int dx=std::max({a.x-b.u,b.x-a.u,0}), dy=std::max({a.y-b.v,b.y-a.v,0});
    // The tile diagonal can exceed the signed 32 bit limit.
    return int(std::min<Area>(INT32_MAX,Area(dx)*dx+Area(dy)*dy));
}
inline bool intersects(Rect a,Rect b) {return distance2(a,b)<Gap*Gap;}
inline Rect envelope(Rect a,Rect b) {
    return {std::min(a.x,b.x),std::min(a.y,b.y),std::max(a.u,b.u),std::max(a.v,b.v)};
}
inline Rect window(Rect a,int pad,Rect room) {
    return {std::max(a.x-pad,room.x),std::max(a.y-pad,room.y),
            std::min(a.u+pad,room.u),std::min(a.v+pad,room.v)};
}
inline void check(bool ok,const char *why) {
    if (!ok) throw std::runtime_error(why);
}
inline auto distances() {
    std::array<int,Gap+1> clear{};
    for(int dx=0,dy=Gap;dx<=Gap;++dx) {
        while(dy && dx*dx+(dy-1)*(dy-1)>=Gap*Gap) --dy;
        clear[dx]=dy;
    }
    return clear;
}
inline const auto clearance=distances();
struct Delta {int l,r,sign;};
struct Bar {int left,depth;};

// All cells of a w x h origin submatrix are legal iff the rectangle of
// dimensions (w+Min-1) x (h+Min-1) is legal. Return every inclusion-maximal
// submatrix. Side caps are imposed on each individual island later.
inline Group free_rectangles(Rect room,const Group& obstacles) {
    const int w=room.width()-Min+1, h=room.height()-Min+1;
    if(w<=0||h<=0)return {};
    std::vector<std::vector<Delta>> events(h+1);
    for(Rect r:obstacles) {
        if(!intersects(r,room)) continue;
        // The origin is forbidden if the separation is strictly less than
        // Gap. A union of concentric bands gives the exact rounded corners.
        for(int dy=0;dy<Gap;++dy) {
            if(clearance[dy]==clearance[dy+1])continue;
            const int dx=clearance[dy]-1;
            int l=std::max(0,r.x-Min-dx-room.x), j=std::min(w,r.u+dx+1-room.x);
            int b=std::max(0,r.y-Min-dy-room.y), t=std::min(h,r.v+dy+1-room.y);
            if(l>=j || b>=t)continue;
            events[b].push_back({l,j,1});
            events[t].push_back({l,j,-1});
        }
    }
    // Visit only rows where free intervals may change. Scan heights from
    // the previous band before recording any blockages at the current row.
    std::vector<int> delta(w+1), first(w);
    std::vector<Bar> stack(w+1);
    Group result;
    for(int y=0;y<=h;++y) {
        if(y<h && events[y].empty() && y>0) continue;
        for(auto event:events[y]){
            delta[event.l]+=event.sign;
            delta[event.r]-=event.sign;
        }
        int level=0,k=0,blocked=-1;
        for(int x=0;x<=w;++x) {
            int depth=x==w?0:std::max(0,y-first[x]);
            int left=x;
            while(k>0 && stack[k-1].depth>depth) {
                auto bar=stack[--k];
                left=bar.left;
                // A maximal span must also be unable to extend upward.
                if(blocked>=left)
                    result.push_back({room.x+left,room.y+y-bar.depth,
                        room.x+x+Min-1,room.y+y+Min-1});
            }
            if(depth && (!k||stack[k-1].depth<depth))stack[k++]={left,depth};
            level+=delta[x];
            if(x<w && (level||y==h)) {
                blocked=x;
                first[x]=y+1;
            }
        }
        check(!level,"unmatched obstacle event");
        int next=y+1;
        while(next<h && events[next].empty()) ++next;
        if(next>y+1) {
            level=0;
            for(int x=0;x<w;++x) {
                level+=delta[x];
                if(level)first[x]=next;
            }
            y=next-1;
        }
    }
    return result;
}

struct Tile {
    Rect room;
    Group wires,fill;
};
inline Tile read_tile(std::istream& in) {
    auto read=[&](){
        int x=-1;
        in>>x;
        check(x>=0&&x<=300000,"coordinate or count");
        return x;
    };
    auto step=[&](){
        int k=read();
        check(k%Pitch==0,"off grid");
        return k/Pitch;
    };
    int w=step(),h=step(),n=read(),k=read();
    Tile tile{{Gap,Gap,w-Gap,h-Gap},{},{}};
    for(int i=0;i<n+k;++i) {
        Rect r{step(),step(),step(),step()};
        check(r.x<r.u&&r.y<r.v&&r.u<=w&&r.v<=h,"invalid rectangle");
        (i<n?tile.wires:tile.fill).push_back(r);
    }
    return tile;
}
inline void write_group(const Group& r) {
    for(auto b:r)std::cout<<b.x*Pitch<<" "<<b.y*Pitch<<" "<<b.u*Pitch<<" "<<b.v*Pitch<<"\n";
}
} // namespace packing
