// Improve two adjacent filler islands together on the same integer lattice.
// The single-window routine is shared with the previous, tested solver.
#define SV_PAIR_LIBRARY
#include "../density/relax.cpp"
#include <tuple>

using Boxes = std::vector<Box>;
using Link = std::tuple<int,int,int>;
constexpr int reach = 240; // 1200 nm
constexpr int pad = 160;

// Only distances through reach enter the decision. Avoid int overflow on far pairs.
int bounded_square(Box a, Box b) {
    int x=std::min(reach+1,std::max({0,a.x-b.u,b.x-a.u}));
    int y=std::min(reach+1,std::max({0,a.y-b.v,b.y-a.v}));
    return x*x+y*y;
}

Box window(Box a, Box b, int w, int h, int setback) {
    return {std::max(setback,std::min(a.x,b.x)-pad),
            std::max(setback,std::min(a.y,b.y)-pad),
            std::min(w-setback,std::max(a.u,b.u)+pad),
            std::min(h-setback,std::max(a.v,b.v)+pad)};
}

Boxes obstacles(Box win,const Boxes &fixed,const Boxes &moving,int a,int b) {
    Boxes obs;
    for(Box q:fixed) if(bounded_square(win,q)<gap*gap) obs.push_back(q);
    for(int i=0;i<int(moving.size());i++)
        if(i!=a && i!=b && area(moving[i]) && bounded_square(win,moving[i])<gap*gap)
            obs.push_back(moving[i]);
    return obs;
}

Choice replacement(Box win, Boxes &obs) {
    auto best=choose(win,obs);
    for(auto &x:obs)x=transpose(x);
    auto turned=choose(transpose(win),obs);
    if(total(turned)>total(best))best={transpose(turned.a),transpose(turned.b)};
    for(auto x:obs) {
        auto q=transpose(x);
        check(bounded_square(q,best.a)>=gap*gap && (!area(best.b)||bounded_square(q,best.b)>=gap*gap));
    }
    if(area(best.b)) check(bounded_square(best.a,best.b)>=gap*gap);
    return best;
}

// Moving two individually saturated islands can change the axis of the cut.
// Each accepted replacement increases packed area. New neighbors are discovered
// on the next pass. No optimum outside the stated window and split is implied.
int main()try {
    int w=coord(),h=coord(),n=read(100000),k=read(20000),setback=coord();
    check(w<80000 && h<80000 && (setback==84 || setback==42 || setback==21));
    Boxes fixed, moving;
    for(int i=0;i<n;i++)fixed.push_back(get(w,h));
    for(int i=0;i<k;i++)moving.push_back(get(w,h));
    std::string tail;
    check(!(std::cin>>tail));
    auto sum=[](const Boxes &items) {
        Count weight=0;
        for(auto q:items)weight+=area(q);
        return weight*pitch*pitch;
    };
    for(int pass=0;pass<4;pass++){
        std::vector<Link> neighbors;
        for(int i=0;i<int(moving.size());i++) {
            auto a=moving[i];
            for(int j=0;j<i;j++) {
                int d=bounded_square(a,moving[j]);
                check(d>=gap*gap);
                if(d<=reach*reach)neighbors.emplace_back(d,i,j);
            }
            if(std::min({a.x,a.y,w-a.u,h-a.v})<=gap+pad)
                neighbors.emplace_back(0,i,i);
        }
        std::sort(neighbors.begin(),neighbors.end());
        if(pass%2)std::reverse(neighbors.begin(),neighbors.end());
        int updates=0;
        for(auto [d,i,j]:neighbors) {
            auto a=moving[i],b=moving[j];
            if(!area(a)||!area(b)||bounded_square(a,b)>reach*reach) continue;
            auto win=window(a,b,w,h,setback);
            auto obstacles_now=obstacles(win,fixed,moving,i,j);
            auto best=replacement(win,obstacles_now);
            const int current=area(a)+(d==0?0:area(b));
            if(total(best)<=current)continue;
            moving[i]=best.a;
            if(i!=j)moving[j]=best.b;
            else if(area(best.b))moving.push_back(best.b);
            ++updates;
        }
        moving.erase(std::remove_if(moving.begin(),moving.end(),
                 [](Box a){return !area(a);}),moving.end());
        std::cerr<<pass<<" "<<neighbors.size()<<" "<<updates<<" "<<moving.size()<<" "<<sum(moving)<<"\n";
        if(!updates)break;
    }
    for(auto q:moving)
        std::cout<<q.x*pitch<<" "<<q.y*pitch<<" "<<q.u*pitch<<" "<<q.v*pitch<<"\n";
}catch(const std::runtime_error& e){
    std::cerr<<e.what()<<"\n";
    return 2;
}
