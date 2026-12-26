// Flexible local slicing search. Each collection of removed rectangles
// is fixed before the sweep. Accept only strict gains against the incumbent.
#include "mesh.hpp"
#include "axis.hpp"
#include <set>
#include <string>

namespace packing::mesh {
using Ids = std::vector<int>;
struct Recipe {int count, near, pad, cap, variant;};

// Prioritize the cuts already used by the local layout. Then try the
// sizes of free rectangles, sites for new minimum leaves and long gaps.
Menu proposed(Rect room,const Group& current,const Group& space,
              bool flip,int budget,int variant){
    auto align=[&](Rect a){return flip?a.transpose():a;};
    room=align(room);
    int l=room.x+Min,r=room.u-Min-Gap;
    if(r<l)return {};
    Menu result;
    auto consider=[&](int p,int distance){
        if(p<l || p>r || int(result.size())>=budget)return;
        for(int q:result)if(std::abs(q-p)<distance)return;
        result.push_back(p);
    };
    for(auto b:current){
        Rect a=align(b);
        consider(a.x-Gap,1);consider(a.u,1);
    }
    auto spread=[&](int n,int d){
        for(auto b:space){
            Rect a=align(b);
            int k=(n==0?0:n==1?Min:n==2?Max:n==3?Min+Gap+Min:Max+Gap+Min);
            if(n==0){consider(a.x-Gap,d);consider(a.u,d);}
            else {consider(a.x+k,d);consider(a.u-k-Gap,d);}
            if(int(result.size())>=budget)return;
        }
    };
    if(variant==0){
        spread(0,22);spread(1,28);spread(2,24);
    }else if(variant==1){
        spread(1,21);spread(0,21);spread(2,21);
    }else if(variant==2){
        spread(2,18);spread(3,18);spread(4,18);
    }else{
        for(auto b:current){
            Rect a=align(b);
            for(int p:{a.x+Min,a.u-Min-Gap,a.x+Max,a.u-Max-Gap})
                consider(p,17);
        }
    }
    // Complete the candidate menu by bisecting the widest uncovered gap.
    Menu all=result;
    all.push_back(l-1);all.push_back(r+1);
    std::sort(all.begin(),all.end());
    while(int(result.size())<budget){
        size_t j=1;
        for(size_t i=2;i<all.size();++i)
            if(all[i]-all[i-1]>all[j]-all[j-1])j=i;
        if(all[j]-all[j-1]<2)break;
        int point=(all[j]+all[j-1])/2;
        result.push_back(point);
        all.insert(all.begin()+j,point);
    }
    return result;
}

std::set<Ids> patches(const Group& pool, Recipe recipe){
    int n=int(pool.size());
    std::vector<std::vector<int>> adj(n);
    std::set<Ids> result;
    for(int i=0;i<n;++i)for(int j=0;j<i;++j)
        if(distance2(pool[i],pool[j])<=recipe.near*recipe.near){
            adj[i].push_back(j);adj[j].push_back(i);
        }
    for(int i=0;i<n;++i){
        Ids ids{i};
        Rect room=pool[i];
        while(int(ids.size())<recipe.count){
            int next=-1;
            std::tuple<Area,int,int> minimum;
            for(int j:ids)for(int k:adj[j]){
                if(std::find(ids.begin(),ids.end(),k)!=ids.end())continue;
                Rect a=envelope(room,pool[k]);
                Area cost=a.area();
                if(recipe.variant==1)cost=Area(distance2(pool[k],pool[i]));
                if(recipe.variant==2)cost+=Area(2*Max)*a.height();
                if(recipe.variant==3)cost+=Area(2*Max)*a.width();
                auto key=std::make_tuple(cost,distance2(pool[k],pool[j]),k);
                if(next<0||key<minimum){minimum=key;next=k;}
            }
            if(next<0)break;
            room=envelope(room,pool[next]);
            ids.push_back(next);
        }
        if(ids.size()>=2){
            std::sort(ids.begin(),ids.end());
            result.insert(ids);
        }
    }
    return result;
}

Group refine(Rect room,const Group& blocked, Group boxes,bool flip){
    int idle=0;
    for(int i=0;i<8 && idle<2;++i){
        Tile tile{room,blocked,boxes};
        auto out=faces::solve(tile,flip);
        if(total(out)>total(boxes)){boxes=std::move(out);idle=0;}
        else ++idle;
        flip=!flip;
    }
    return boxes;
}

void search(Tile& tile,Recipe q){
    std::sort(tile.fill.begin(),tile.fill.end());
    auto windows=patches(tile.fill,q);
    int n=int(tile.fill.size()),tested=0,moves=0;
    std::vector<bool> stale(n);
    size_t nodes=0;
    auto initial=total(tile.fill);
    Area gain=0;
    std::cerr<<"Patches "<<windows.size()<<" from "<<n<<std::endl;
    for(const auto& ids:windows){
        if(std::any_of(ids.begin(),ids.end(),[&](int k){return stale[k];}))continue;
        Rect bounds=tile.fill[ids[0]];
        Group old,obstacles;
        for(int k:ids){
            old.push_back(tile.fill[k]);
            bounds=envelope(bounds,tile.fill[k]);
        }
        Rect room=window(bounds,q.pad,tile.room);
        for(int i=0;i<int(tile.fill.size());++i){
            if(i<n && (stale[i]||std::binary_search(ids.begin(),ids.end(),i)))continue;
            if(intersects(tile.fill[i],room))obstacles.push_back(tile.fill[i]);
        }
        for(auto b:tile.wires)if(intersects(b,room))obstacles.push_back(b);
        Group space=free_rectangles(room,obstacles);
        std::sort(space.begin(),space.end(),[](Rect a,Rect b){
            return a.area()!=b.area()?a.area()>b.area():a<b;
        });
        auto x=proposed(room,old,space,false,q.cap,q.variant);
        auto y=proposed(room,old,space,true,q.cap,q.variant);
        Layout dp(room,space,x,y);
        Group after=dp.solve();
        ++tested;nodes+=dp.states();
        Area cost=total(old);
        if(!after.empty() && total(after)*10>=cost*9){
            auto a=refine(room,obstacles,after,false);
            auto b=refine(room,obstacles,after,true);
            after=total(b)>total(a)?std::move(b):std::move(a);
        }
        Area diff=total(after)-cost;
        if(diff>0){
            std::sort(after.begin(),after.end());
            std::cout<<"move 0 "<<ids.size()<<" "<<after.size()<<" "<<diff*25<<"\n";
            write_group(old);write_group(after);
            for(int k:ids)stale[k]=true;
            tile.fill.insert(tile.fill.end(),after.begin(),after.end());
            gain+=diff;++moves;
        }
        if(tested%100==0)std::cerr<<"Tried "<<tested<<" moves "<<moves<<" gain "<<gain*25<<std::endl;
    }
    Group out;
    for(int i=0;i<int(tile.fill.size());++i)if(i>=n||!stale[i])out.push_back(tile.fill[i]);
    std::sort(out.begin(),out.end());
    check(total(out)==initial+gain,"sweep accounting");
    std::cerr<<"Done "<<tested<<" moves "<<moves<<" gain "<<gain*25<<" states "<<nodes<<std::endl;
    std::cout<<"round 0 "<<q.near*Pitch<<" "<<q.pad*Pitch<<" "<<q.count<<" "<<q.variant
             <<" "<<windows.size()<<" "<<tested<<" "<<moves<<" "<<out.size()<<" "<<total(out)*25<<"\n";
    std::cout<<"final "<<out.size()<<" "<<total(out)*25<<"\n";
    write_group(out);
}
} // namespace packing::mesh

int main(int argc,char** argv)try{
    using namespace packing;
    check(argc==6,"patch size, reach, margin, menu size, order");
    mesh::Recipe r{std::stoi(argv[1]),std::stoi(argv[2]),std::stoi(argv[3]),
                   std::stoi(argv[4]),std::stoi(argv[5])};
    check(r.count>=2 && r.count<=15 && r.near>=Gap && r.near<=600 &&
          r.pad>=0 && r.pad<=700 && r.cap>=1 && r.cap<=42 &&
          r.variant>=0 && r.variant<=3,"mesh parameters");
    auto t=read_tile(std::cin);
    std::string extra;
    check(!(std::cin>>extra),"extra input");
    mesh::search(t,r);
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 2;}
