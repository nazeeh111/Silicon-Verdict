// Exact discrete envelope for legal, separate, rectangular dummy metal.
// All geometric coordinates are integer multiples of 5 nm. No raster rounding.
// Read a disjoint decomposition of original metal. Print areas in nm^2.
#include <algorithm>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <vector>

using Count = std::int64_t;
constexpr int pitch = 5, max_side = 1000, space = 84;  // conductor clearance
#ifdef SV_STRICT_FILL
constexpr int min_side = 400, between = 120;
#else
constexpr int min_side = 200, between = 84;
#endif
struct Box {int x, y, right, top;};
struct Event {int start, stop, delta;};

void check(bool ok) {
    if (!ok) throw std::invalid_argument("invalid geometry or sweep state");
}
int read(int limit=1000000) {
    int n;
    check(bool(std::cin >> n) && n >= 0 && n <= limit);
    return n;
}
int coordinate() {
    int nm = read();
    check(nm % pitch == 0);
    return nm / pitch;
}
// For k nonempty intervals in a run of length n, their total is at most
// min(k * max_side, n - (k - 1) * between). The upper envelope over k occurs
// on either side of the crossing of these two affine functions.
int cap(int n) {
    if (n < min_side) return 0;
    int k = (n + between) / (max_side + between);
    return std::max(k * max_side, n - k * between);
}
int main() try {
    const int w=coordinate(), h=coordinate(), n=read(100000);
    check(w>=min_side && h>=min_side && w<=85000 && h<=85000);
    std::vector<std::vector<Event>> events(w+1);
    Count drawn=0;
    // A possible square has lower left (i,j). A blocker excludes a
    // rounded rectangle of origins. Represent it by the union of boxes
    // whose corner distances are strictly less than the spacing rule.
    std::vector<std::pair<int,int>> corners;
    for(int dx=0; dx<space; ++dx) {
        int dy=space-1;
        while (dx*dx+dy*dy >= space*space) --dy;
        if ((dx+1)*(dx+1)+dy*dy >= space*space) corners.emplace_back(dx,dy);
    }
    for(int k=0;k<n;++k) {
        Box b{coordinate(),coordinate(),coordinate(),coordinate()};
        check(b.x<b.right && b.y<b.top && b.right<=w && b.top<=h);
        drawn+=Count(b.right-b.x)*(b.top-b.y);
        for(auto [dx,dy]:corners) {
            int i=std::max(0,b.x-min_side-dx);
            int end=std::min(w-min_side,b.right+dx)+1;
            int j=std::max(0,b.y-min_side-dy);
            int stop=std::min(h-min_side,b.top+dy)+1;
            check(i<end && j<stop);
            events[i].push_back({j,stop,1});
            events[end].push_back({j,stop,-1});
        }
    }
    std::string extra;
    check(!(std::cin>>extra));
    std::vector<int> delta(h+1), until(h), row(h);
    Count feasible=0, reach=0, rows=0, cols=0;
    for(int i=0;i<w;++i) {
        for (auto e:events[i]) {
            delta[e.start]+=e.delta;
            delta[e.stop]-=e.delta;
        }
        int active=0, top=0, length=0;
        for(int j=0;j<h;++j) {
            active+=delta[j];
            check(active>=0);
            if (i<=w-min_side && j<=h-min_side && active==0) {
                ++feasible;
                top=j+min_side;
            }
            // An origin below (i,j) at the current i can cover this row
            // up to i+min_side. The rightmost origin suffices for union.
            if(j<top) until[j]=i+min_side;
            if(i<until[j]) {
                ++reach;
                ++row[j];
                ++length;
            } else {
                if(row[j]) { rows+=cap(row[j]); row[j]=0; }
                if(length) { cols+=cap(length); length=0; }
            }
        }
        check(active==0);
        cols+=cap(length);
    }
    for(int length:row) rows+=cap(length);
    check(drawn+reach<=Count(w)*h && rows<=reach && cols<=reach);
    constexpr int a=pitch*pitch;
    std::cout<<drawn*a<<" "<<feasible<<" "<<reach*a<<" "<<rows*a<<" "<<cols*a<<"\n";
}
catch (const std::invalid_argument& problem) {
    std::cerr << problem.what() << "\n";
    return 2;
}
