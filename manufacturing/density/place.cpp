// Experimental rectangular filler. A candidate is an origin of a minimum
// square. Every larger rectangle corresponds to a rectangle of such origins.
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <tuple>
#include <vector>

using Area = std::int64_t;
struct Box { int x, y, u, v; };
void check(bool ok) {
    if (!ok) throw std::invalid_argument("invalid trial");
}
int value(int limit = 500000) {
    int r;
    check(bool(std::cin >> r) && r >= 0 && r <= limit);
    return r;
}
Area size(Box b) { return Area(b.u-b.x)*(b.v-b.y); }
Box swap_axes(Box b) { return {b.y,b.x,b.v,b.u}; }

int main() try {
    // All input/output files use integer nm. All decisions use integer ratios.
    int w=value(), h=value(), n=value(100000);
    int lo=value(), hi=value(), step=value(), clearance=value(), gap=value();
    int goal=value(100), orient=value(1);
    check(lo>=1000 && hi<=10000 && lo<=hi && step>=20 && step%5==0);
    check(lo%step==0 && hi%step==0 && gap>=420 && clearance>=420);
    if (orient) std::swap(w,h);
    check(w>lo+2*clearance && h>lo+2*clearance);
    const int x0=(clearance+step-1)/step;
    const int y0=x0;
    const int nx=(w-clearance-lo)/step+1;
    const int ny=(h-clearance-lo)/step+1;
    const int maximum=(hi-lo)/step+1;
    std::vector<unsigned char> used(Area(nx)*ny,0);
    const auto block=[&](Box b, int d) {
        // Strictly less clearance than required is disallowed. This
        // conservative square halo also protects diagonally separated edges.
        int u=std::min(nx,(b.u+d-1)/step+1);
        int v=std::min(ny,(b.v+d-1)/step+1);
        int x=std::max(x0,b.x-lo-d<0?0:(b.x-lo-d)/step+1);
        int y=std::max(y0,b.y-lo-d<0?0:(b.y-lo-d)/step+1);
        if (x>=u) return;
        for(int j=y;j<v;++j)
            std::memset(used.data()+Area(j)*nx+x,1,u-x);
    };
    Area metal=0;
    for(int k=0;k<n;++k) {
        Box b{value(),value(),value(),value()};
        if(orient) b=swap_axes(b);
        check(b.x<b.u && b.y<b.v && b.u<=w && b.v<=h);
        metal+=size(b);
        block(b,clearance);
    }
    std::string tail;
    check(!(std::cin >> tail));
    const Area target=(goal*Area(w)*h+99)/100;
    std::vector<Box> placed;
    for(int y=y0;y<ny && metal<target;++y) {
        int x=x0;
        while (x<nx && metal<target) {
            auto left=used.data()+Area(y)*nx+x;
            auto next=static_cast<unsigned char*>(std::memchr(left,0,nx-x));
            if (!next) break;
            x+=int(next-left);
            int width=std::min(maximum,nx-x);
            Box best{x*step,y*step,x*step+lo,y*step+lo};
            for(int j=y;j<std::min(ny,y+maximum);++j) {
                auto start=used.data()+Area(j)*nx+x;
                auto stop=static_cast<unsigned char*>(std::memchr(start,1,width));
                if (stop) width=int(stop-start);
                if (!width) break;
                Box choice{x*step,y*step,(x+width-1)*step+lo,j*step+lo};
                if (size(choice)>size(best)) best=choice;
            }
            block(best,gap);
            metal+=size(best);
            placed.push_back(orient?swap_axes(best):best);
            ++x;
        }
    }
    std::cout<<metal<<" "<<placed.size()<<"\n";
    for(auto b:placed)
        std::cout<<b.x<<" "<<b.y<<" "<<b.u<<" "<<b.v<<"\n";
} catch(const std::invalid_argument& error) {
    std::cerr<<error.what()<<"\n";
    return 2;
}
