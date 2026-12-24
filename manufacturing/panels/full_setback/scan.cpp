// Deterministic neighborhoods in an immutable starting layout for each pass.
// Skip a stale task when an earlier accepted move removed one of its islands.
#include "diagonal.hpp"
#include <set>
#include <string>
namespace packing {
using Ids=std::vector<int>;
using Selection=std::set<Ids>;

Selection neighborhoods(const Group& placed,int distance,int count) {
    const int n=int(placed.size());
    std::vector<Ids> near(n);
    Selection current,all;
    for(int i=0;i<n;++i) {
        current.insert(Ids{i});
        for(int j=0;j<i;++j)
            if(distance2(placed[i],placed[j])<=distance*distance) {
                near[i].push_back(j);
                near[j].push_back(i);
            }
    }
    for(int k=1;k<=count;++k) {
        all.insert(current.begin(),current.end());
        if(k==count)break;
        Selection next;
        for(auto s:current)
            for(int i:s)for(int j:near[i]) {
                auto ids=s;
                auto it=std::lower_bound(ids.begin(),ids.end(),j);
                if(it!=ids.end() && *it==j)continue;
                ids.insert(it,j);
                next.insert(ids);
            }
        current.swap(next);
    }
    return all;
}

void verify(const Tile& t) {
    for(int i=0;i<int(t.fill.size());++i) {
        Rect r=t.fill[i];
        check(r.width()>=Min && r.width()<=Max && r.height()>=Min &&
              r.height()<=Max && envelope(t.room,r)==t.room,"invalid island");
        for(auto w:t.wires)check(!intersects(r,w),"conductor spacing");
        for(int j=0;j<i;++j)check(!intersects(r,t.fill[j]),"island spacing");
    }
}
void sweep(Tile& t,int pass,int distance,int pad,int limit,int reverse) {
    std::sort(t.fill.begin(),t.fill.end());
    Group pool=t.fill;
    auto keys=neighborhoods(pool,distance,limit);
    const int n=int(pool.size());
    std::vector<bool> gone(n);
    std::vector<Ids> work(keys.begin(),keys.end());
    std::sort(work.begin(),work.end(),[&](auto const& a,auto const& b){
        if(a.size()!=b.size())return a.size()>b.size();
        return reverse?a>b:a<b;
    });
    int tested=0,updated=0;
    Area start=total(t.fill);
    std::cerr<<"Start "<<pass<<" "<<work.size()<<" tasks "<<start*25<<std::endl;
    Group obstacles;
    for(const auto& ids:work) {
        if(std::any_of(ids.begin(),ids.end(),[&](int i){return gone[i];}))continue;
        Rect bounds=pool[ids.front()];
        Area cost=0;
        for(int i:ids) {bounds=envelope(bounds,pool[i]);cost+=pool[i].area();}
        if(cost>=4*Max*Max)continue;
        const Rect box=window(bounds,pad,t.room);
        obstacles.clear();
        for(auto w:t.wires)if(intersects(box,w))obstacles.push_back(w);
        for(int i=0;i<int(pool.size());++i) {
            if(i<n && (gone[i] || std::binary_search(ids.begin(),ids.end(),i)))continue;
            if(intersects(box,pool[i]))obstacles.push_back(pool[i]);
        }
        auto free=free_rectangles(box,obstacles);
        auto best=limit<=2?pairs(free):both_orders(free);
        ++tested;
        if(best.value>cost) {
            std::cout<<"move "<<pass<<" "<<ids.size()<<" "<<best.size<<" "<<(best.value-cost)*25<<"\n";
            for(int i:ids){write_group(Group{pool[i]});gone[i]=true;}
            auto picked=best.boxes();
            write_group(picked);
            pool.insert(pool.end(),picked.begin(),picked.end());
            ++updated;
        }
        if(tested%250==0)std::cerr<<"Checked "<<tested<<" updated "<<updated<<std::endl;
    }
    t.fill.clear();
    for(int i=0;i<int(pool.size());++i)
        if(i>=n||!gone[i])t.fill.push_back(pool[i]);
    std::sort(t.fill.begin(),t.fill.end());
    verify(t);
    std::cout<<"round "<<pass<<" "<<distance*Pitch<<" "<<pad*Pitch<<" "<<limit<<" "<<reverse<<" "
             <<work.size()<<" "<<tested<<" "<<updated<<" "<<t.fill.size()<<" "<<total(t.fill)*25<<std::endl;
    std::cerr<<"Done "<<pass<<" "<<tested<<" "<<updated<<" "<<t.fill.size()<<" "<<total(t.fill)*25
             <<" gain "<<(total(t.fill)-start)*25<<std::endl;
}
} // namespace packing

int main(int argc,char** argv)try {
    using namespace packing;
    Tile t=read_tile(std::cin);
    std::string extra;
    check(!(std::cin>>extra),"trailing input");
    check(argc>1&&(argc-1)%4==0,"distance pad group-size reverse");
    verify(t);
    for(int i=1;i<argc;i+=4) {
        int d=std::stoi(argv[i]),pad=std::stoi(argv[i+1]),k=std::stoi(argv[i+2]),rev=std::stoi(argv[i+3]);
        check(d>=Gap && d<=600 && pad>=0 && pad<=800 && k>=1 && k<=4 && (rev==0||rev==1),"pass options");
        sweep(t,(i-1)/4,d,pad,k,rev);
    }
    std::cout<<"final "<<t.fill.size()<<" "<<total(t.fill)*25<<"\n";
    write_group(t.fill);
}
catch (const std::exception &e) {std::cerr<<e.what()<<"\n";return 2;}
