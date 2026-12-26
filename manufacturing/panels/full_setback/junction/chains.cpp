#include "chains.hpp"
#include <string>

namespace packing {
inline void census(const Tile& t,Group space,bool floors){
    int k=0, tight_count=0,island_count=0;
    Area allowance=0,improve=0;
    auto groups=partition(t.fill,std::move(space));
    for(auto& g:groups) {
        auto b=g.span;
        auto forward=chain(g.free,b,floors);
        Group swapped=g.free;
        for(auto& r:swapped)r=r.transpose();
        auto cross=chain(swapped,b.transpose(),floors);
        for(auto& r:cross.witness)r=r.transpose();
        Area upper=std::min(forward.value,cross.value);
        Area prior=total(g.init),best=prior;
        Group solution=g.init;
        check(upper>=prior,"incumbent above bound");
        for(auto* p:{&forward,&cross}){
            bool legal=p->chain;
            auto& opts=p->witness;
            if(!legal||p->value<=best)continue;
            for(size_t i=0;i<opts.size();i++)for(size_t j=0;j<i;j++)
                if(intersects(opts[i],opts[j]))legal=false;
            if(legal){solution=opts;best=p->value;}
        }
        check(upper>=best,"solution above bound");
        if(best==upper) {++tight_count;island_count+=int(solution.size());}
        allowance+=upper-best;
        std::cout<<"group "<<k<<" "<<g.free.size()<<" "<<g.init.size()<<" "<<prior<<" "<<best<<" "<<upper
          <<" "<<forward.chain<<" "<<forward.value<<" "<<cross.chain<<" "<<cross.value
          <<" "<<b.x<<" "<<b.y<<" "<<b.u<<" "<<b.v<<"\n";
        if(best>prior) {
            improve+=best-prior;
            std::cout<<"accept "<<k<<" "<<g.init.size()<<" "<<solution.size()<<" "<<(best-prior)*25<<"\n";
            write_group(g.init);
            write_group(solution);
        }
        ++k;
    }
    std::cout<<"final "<<k<<" "<<tight_count<<" "<<island_count<<" "<<improve*25<<" "<<allowance*25<<"\n";
}
}
int main(int argc,char** argv){
    using namespace packing;
    bool floors=argc==2&&std::string(argv[1])=="--minimum-heights";
    check(argc==1||floors,"usage: chains [--minimum-heights]");
    while(std::cin>>std::ws&&!std::cin.eof()){
        auto t=read_tile(std::cin);
        census(t,free_rectangles(t.room,t.wires),floors);
    }
}
