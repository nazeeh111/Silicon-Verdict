// Locate legal 1-micrometre squares at every 5 nm origin. A larger rectangle
// is admissible if every square within it is admissible. The current fill is
// just another set of blockers. This is a greedy construction, not an upper bound.
#include <algorithm>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <vector>

using Word = std::uint64_t;
using Area = std::int64_t;
constexpr int spacing = 84, side = 200, pitch = 5;
struct Box { int x,y,u,v; };
void check(bool value) { if(!value) throw std::runtime_error("invalid floorplan"); }
int read(int limit) {
    int n;
    check(bool(std::cin >> n) && n>=0 && n<=limit);
    return n;
}
int coordinate() {
    int x=read(420000);
    check(x%pitch==0);
    return x/pitch;
}
Box flip(Box b, int w, int h, int direction) {
    if(direction&2) b={w-b.u,b.y,w-b.x,b.v};
    if(direction&4) b={b.x,h-b.v,b.u,h-b.y};
    return b;
}
Box transpose(Box b, int direction) {
    return (direction&1) ? Box{b.y,b.x,b.v,b.u} : b;
}
Area area(Box b) { return Area(b.u-b.x)*(b.v-b.y); }

struct Map {
    int rows,cols,stride;
    std::vector<Word> taken;
    std::vector<int> halo;
    explicit Map(int w,int h):rows(h-side-spacing+1),cols(w-side-spacing+1),
        stride((cols+63)/64),taken(Area(rows)*stride),halo(spacing) {
        int dx=spacing-1;
        for(int dy=0;dy<spacing;++dy) {
            while(dx*dx+dy*dy>=spacing*spacing) --dx;
            halo[dy]=dx;
        }
    }
    void occupy(int y,int x,int end) {
        if(x>=end) return;
        Word* row=&taken[Area(y)*stride];
        Word startmask=~Word{0}<<(x%64);
        Word stopmask=~Word{0}>>(63-(end-1)%64);
        int l=x/64, r=(end-1)/64;
        if(l==r) row[l]|=startmask&stopmask;
        else {
            row[l]|=startmask; row[r]|=stopmask;
            std::fill(row+l+1,row+r,~Word{0});
        }
    }
    void block(Box b) {
        int ymin=std::max(spacing,b.y-side-spacing+1);
        int end=std::min(rows,b.v+spacing);
        for(int y=ymin;y<end;++y) {
            int dx=halo[std::max({0,b.y-y-side,y-b.v})];
            occupy(y,std::max(spacing,b.x-side-dx),std::min(cols,b.u+dx+1));
        }
    }
    int first(int y,int x,int end,bool wanted) const {
        const Word* row=&taken[Area(y)*stride];
        Word mask=~Word{0}<<(x%64);
        for(int j=x/64;j*64<end;++j) {
            Word bits=mask&(wanted?row[j]:~row[j]);
            if(bits) return std::min(end,64*j+__builtin_ctzll(bits));
            mask=~Word{0};
        }
        return end;
    }
};
int main() try {
    int w=coordinate(),h=coordinate(),n=read(100000);
    int direction=read(7);
    int maximum=coordinate();
    check(w>=1000 && h>=1000 && maximum>=side && maximum<=1000);
    if(direction&1) std::swap(w,h);
    Map grid(w,h);
    Area metal=0;
    for(int i=0;i<n;++i) {
        Box b{coordinate(),coordinate(),coordinate(),coordinate()};
        b=flip(transpose(b,direction),w,h,direction);
        check(b.x>=0 && b.y>=0 && b.x<b.u && b.y<b.v && b.u<=w && b.v<=h);
        grid.block(b);
        metal+=area(b);
    }
    std::string tail;
    check(!(std::cin>>tail));
    std::vector<Box> shapes;
    for(int y=spacing;y<grid.rows;++y) {
        int x=spacing;
        while((x=grid.first(y,x,grid.cols,false))<grid.cols) {
            int u=std::min(grid.cols,x+maximum-side+1);
            Box best{x,y,x+side,y+side};
            for(int j=y;j<std::min(grid.rows,y+maximum-side+1);++j) {
                u=grid.first(j,x,u,true);
                if(u==x)break;
                Box b{x,y,u-1+side,j+side};
                if(area(b)>area(best))best=b;
            }
            grid.block(best);
            metal+=area(best);
            shapes.push_back(transpose(flip(best,w,h,direction),direction));
            ++x;
        }
    }
    std::cout<<metal*pitch*pitch<<" "<<shapes.size()<<"\n";
    for(auto b:shapes)
        std::cout<<b.x*pitch<<" "<<b.y*pitch<<" "<<b.u*pitch<<" "<<b.v*pitch<<"\n";
} catch(const std::runtime_error &e) {
    std::cerr<<e.what()<<"\n";return 2;
}
