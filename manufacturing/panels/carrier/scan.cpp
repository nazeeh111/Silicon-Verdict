// Build an independent binary support mask. All coordinates are in nm.
// Each event adds or removes a blocked run of lower-left origin boxes.
// The last possible origin in each dimension determines the enlarged cover.
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <stdexcept>
#include <utility>
#include <vector>

struct Event {
    int lo;
    int hi;
    int change;
};

int main() {
    std::ios::sync_with_stdio(false);
    int width, height, side, step, count;
    if (!(std::cin >> width >> height >> side >> step >> count) ||
        width < 1 || width > 202080 || height < 1 || height > 154980 ||
        count < 0 || count > 30000 || !(step == 10 || step == 20) ||
        !(side == 1000 || side == 3500) || width % step || height % step)
        return 1;
    const int extra = 420 / step;
    const int shift = side / step;
    const int cols = width / step + shift;
    const int rows = height / step + shift;
    const int size = width / step + extra;

    std::vector<std::vector<Event>> events(rows + 1);
    const std::array<std::pair<int,int>,6> directions{{
        {419,0},{392,150},{298,295},{295,298},{150,392},{0,419}
    }};
    for (int i=0; i<count; ++i) {
        int x,y,r,t;
        if (!(std::cin>>x>>y>>r>>t) || x<0 || y<0 || r>width || t>height ||
            r<=x || t<=y) return 2;
        for (auto [dx,dy]:directions) {
            if (dx*dx+dy*dy >= 420*420) return 3;
            int l = std::max(0,(x-dx+step-1)/step);
            int b = std::max(0,(y-dy+step-1)/step);
            int u = std::min(cols,(r+dx)/step+shift);
            int v = std::min(rows,(t+dy)/step+shift);
            if (l<u && b<v) {
                events[b].push_back({l,u,1});
                events[v].push_back({l,u,-1});
            }
        }
    }
    std::cin >> std::ws;
    if (!std::cin.eof()) return 4;
    std::vector<int> delta(cols+1,0);
    std::vector<int> last(size,-1);
    std::vector<std::uint8_t> output((size+7)/8);
    // Compute runs of possible columns once for each distinct row strip.
    for (int j=0; j<rows+extra; ++j) {
        if (j<rows && (j==0 || !events[j].empty())) {
            for (auto e: events[j]) {
                delta[e.lo]+=e.change;
                delta[e.hi]-=e.change;
            }
            int stop=j+1;
            while (stop<rows && events[stop].empty()) ++stop;
            int coverage=0;
            int recent=-cols-extra;
            for (int i=0;i<cols+extra;++i) {
                if (i<cols) {
                    coverage+=delta[i];
                    if (coverage<0) return 5;
                    if (coverage==0) recent=i;
                }
                if (i>=shift && recent>=i-shift-extra)
                    last[i-shift]=stop-1+extra;
            }
            if (coverage+delta[cols]!=0) return 6;
        }
        if (j<shift) continue;
        int row = j-shift;
        std::fill(output.begin(),output.end(),0);
        for (int x=0;x<size;++x) {
            if (last[x]>=row)
                output[x/8] |= static_cast<std::uint8_t>(1u<<(x%8));
        }
        if (std::fwrite(output.data(),1,output.size(),stdout)!=output.size()) return 7;
    }
    return std::fflush(stdout)!=0;
}
