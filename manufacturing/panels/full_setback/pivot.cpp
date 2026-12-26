// A fixed legal rectangle can create a different topology. Select an anchor,
// remove exactly its conflicts and solve the remaining two-level cut problem.
// Bound the number of candidates per neighborhood. This is an adaptive search.
#include "split.hpp"
#include <map>
#include <set>
#include <string>

namespace packing {
using Ids=std::vector<int>;

struct Anchor {
    Rect box;
    Ids ids;
    Area balance=0;
    bool operator<(const Anchor& other)const{
        if(balance!=other.balance)return balance>other.balance;
        if(box.area()!=other.box.area())return box.area()>other.box.area();
        return box<other.box;
    }
};

// Retaining a subset of the old rectangle by clipping one side never
// introduces new conflicts. A no-op predicts zero in this screen.
inline Area remaining(Rect r,Rect p){
    int x=std::max(p.x-r.x-Gap,r.u-p.u-Gap);
    int y=std::max(p.y-r.y-Gap,r.v-p.v-Gap);
    return std::max(x>=Min?x*r.height():0,y>=Min?y*r.width():0);
}

Ids align(int a,int b,const Group& ref,bool vertical){
    if(b-a<=Max)return {a};
    Ids options={a,b-Max,(a+b-Max)/2};
    for(auto r:ref) {
        if(vertical)r=r.transpose();
        for(int t:{r.x,r.u-Max,r.x-Gap-Max,r.u+Gap})
            if(t>=a && t<=b-Max)options.push_back(t);
    }
    std::sort(options.begin(),options.end());
    options.erase(std::unique(options.begin(),options.end()),options.end());
    return options;
}

inline Group anchors(Rect r,const Group& related){
    auto x=align(r.x,r.u,related,false),y=align(r.y,r.v,related,true);
    Group out;
    for(int i:x)for(int j:y)out.push_back({i,j,std::min(r.u,i+Max),std::min(r.v,j+Max)});
    return out;
}


// Generate extra anchors whose end faces coincide with current faces or
// leave an exact gap to one of them. Also try the space needed to admit
// a new minimum square, and both ends of each long clear band.
using Interval=std::pair<int,int>;
inline std::vector<Interval> ends(int a,int b,const Group& hit,bool flip){
    std::vector<Interval> out;
    auto left=[&](int x){
        if(x>=a && x+Min<=b)out.emplace_back(x,std::min(x+Max,b));
    };
    auto right=[&](int u){
        if(u<=b && a+Min<=u)out.emplace_back(std::max(u-Max,a),u);
    };
    left(a);
    right(b);
    left(a+Min+Gap);
    right(b-Min-Gap);
    right(a+Min);
    left(b-Min);
    if(b-a>=Max)left((a+b-Max)/2);
    if(b-a>=2*Min+Gap){
        right((a+b-Gap)/2);
        left((a+b+Gap)/2);
    }
    for(auto v:hit){
        if(flip)v=v.transpose();
        left(v.x);
        left(v.u+Gap);
        right(v.u);
        right(v.x-Gap);
        right(v.x+Min);
        left(v.u-Min);
        right(v.u-Min-Gap);
        left(v.x+Min+Gap);
    }
    std::sort(out.begin(),out.end());
    out.erase(std::unique(out.begin(),out.end()),out.end());
    return out;
}
inline Group alternate(Rect r,const Group& hit){
    auto xx=ends(r.x,r.u,hit,false),yy=ends(r.y,r.v,hit,true);
    Group opts;
    for(auto [x,u]:xx)for(auto [y,v]:yy){
        bool long_x=u-x==std::min(Max,r.width());
        bool long_y=v-y==std::min(Max,r.height());
        if(long_x || long_y || (xx.size()*yy.size()<=36))opts.push_back({x,y,u,v});
    }
    return opts;
}
inline bool similar(Rect x,Rect y){
    return std::max({std::abs(x.x-y.x),std::abs(x.u-y.u),
        std::abs(x.y-y.y),std::abs(x.v-y.v)})<45;
}

std::vector<Anchor> screen(const Tile& t,const Group& regions,int loss,int count,bool varied) {
    std::map<Ids,std::vector<Anchor>> ranked;
    const auto& base=t.fill;
    int trials=0;
    std::set<Rect> seen;
    for(Rect zone:regions){
        Ids neighbors;
        Group hit;
        for(int i=0;i<(int)base.size();++i){
            if(base[i].x>=zone.u+Gap)break;
            if(intersects(base[i],zone)){neighbors.push_back(i);hit.push_back(base[i]);}
        }
        for(Rect r:(varied?alternate(zone,hit):anchors(zone,hit))){
            ++trials;
            if(!varied && !seen.insert(r).second)continue;
            Ids ids;
            Area delta=r.area();
            for(int i:neighbors){
                if(!intersects(r,base[i]))continue;
                delta+=remaining(base[i],r)-base[i].area();
                ids.push_back(i);
                if(delta < -loss || ids.size()>5)break;
            }
            if(ids.size()>5 || delta < -loss)continue;
            if(ids.size()==1 && envelope(r,base[ids.front()])==base[ids.front()])continue;
            auto& row=ranked[ids];
            Anchor candidate{r,ids,delta};
            if(varied){
                if(int(row.size())==count && !(candidate<row.back()))continue;
                if(std::any_of(row.begin(),row.end(),[&](auto &old){
                    return similar(r,old.box)&&!(candidate<old);
                }))continue;
                row.erase(std::remove_if(row.begin(),row.end(),[&](auto &old){
                    return similar(r,old.box);
                }),row.end());
            }
            auto pos=std::lower_bound(row.begin(),row.end(),candidate);
            if(pos-row.begin()<count){
                row.insert(pos,candidate);
                if(int(row.size())>count)row.pop_back();
            }
        }
    }
    std::vector<Anchor> result;
    for(const auto& entry:ranked)result.insert(result.end(),entry.second.begin(),entry.second.end());
    std::sort(result.begin(),result.end());
    std::cerr<<"Screen "<<regions.size()<<" "<<trials<<" "<<seen.size()<<" "
             <<ranked.size()<<" "<<result.size()<<std::endl;
    return result;
}

void visit(Tile& t,const std::vector<Anchor>& list,int pad){
    int n=int(t.fill.size());
    std::vector<bool> gone(n);
    int tried=0,accepted=0;
    Area base=total(t.fill),gain=0;
    for(const auto& seed:list){
        const auto& ids=seed.ids;
        if(std::any_of(ids.begin(),ids.end(),[&](int i){return gone[i];}))continue;
        Rect room=seed.box;
        Area previous=0;
        for(int i:ids){room=envelope(room,t.fill[i]);previous+=t.fill[i].area();}
        if(previous>=seed.box.area()+4*Max*Max)continue;
        room=window(room,pad,t.room);
        Group obstacles={seed.box};
        bool blocked=false;
        for(int i=0;i<int(t.fill.size());++i){
            if(i<n && (gone[i]||std::binary_search(ids.begin(),ids.end(),i)))continue;
            if(intersects(seed.box,t.fill[i])){blocked=true;break;}
            if(intersects(t.fill[i],room))obstacles.push_back(t.fill[i]);
        }
        if(blocked)continue;
        for(Rect r:t.wires)if(intersects(room,r))obstacles.push_back(r);
        auto pick=both_orders(free_rectangles(room,obstacles));
        ++tried;
        if(tried%500==0)std::cerr<<"Visited "<<tried<<" kept "<<accepted
                                <<" gain "<<gain*25<<std::endl;
        auto value=pick.value+seed.box.area()-previous;
        if(value<=0)continue;
        std::cout<<"move 0 "<<ids.size()<<" "<<1+pick.size<<" "<<value*25<<"\n";
        for(int i:ids){write_group(Group{t.fill[i]});gone[i]=true;}
        auto add=pick.boxes();
        add.insert(add.begin(),seed.box);
        write_group(add);
        gain+=value;
        ++accepted;
        t.fill.insert(t.fill.end(),add.begin(),add.end());
    }
    Group out;
    for(int i=0;i<int(t.fill.size());++i)if(i>=n||!gone[i])out.push_back(t.fill[i]);
    std::sort(out.begin(),out.end());
    check(total(out)==base+gain,"area accounting");
    std::cerr<<"Pivot "<<tried<<" "<<accepted<<" "<<total(out)*25<<" "<<gain*25<<std::endl;
    std::cout<<"round 0 0 "<<pad*Pitch<<" 5 0 "<<list.size()<<" "<<tried<<" "<<accepted
             <<" "<<out.size()<<" "<<total(out)*25<<"\n";
    std::cout<<"final "<<out.size()<<" "<<total(out)*25<<"\n";
    write_group(out);
}
} // namespace packing

int main(int argc,char** argv)try{
    using namespace packing;
    check(argc==4 || (argc==5&&std::string(argv[4])=="alternate"),"loss in grid cells, quota and pad");
    int loss=std::stoi(argv[1]),keep=std::stoi(argv[2]),pad=std::stoi(argv[3]);
    check(loss>=0&&loss<=400000&&keep>0&&keep<=12&&pad>=0&&pad<=700,"anchor budget");
    Tile t=read_tile(std::cin);
    std::sort(t.fill.begin(),t.fill.end());
    auto areas=free_rectangles(t.room,t.wires);
    auto proposals=screen(t,areas,loss,keep,argc==5);
    visit(t,proposals,pad);
} catch(const std::exception& e) {std::cerr<<e.what()<<"\n";return 2;}
