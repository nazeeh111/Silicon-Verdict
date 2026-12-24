// Exhaustive two-output cost search. C++17 with GCC/Clang 128-bit integers.
// One state is the set of non-input columns available up to free inversion.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <string>
#include <unordered_map>
#include <vector>

using Mask = __uint128_t;
using U64 = std::uint64_t;
using Price = std::uint8_t;
using Images = std::array<Mask,48>;
struct Hash {
    size_t operator()(Mask s) const {
        U64 a=static_cast<U64>(s), b=static_cast<U64>(s>>64);
        U64 x=(a*0x9e3779b97f4a7c15ULL)^(b*0xb3d24e97765ed119ULL);
        x=(x^(x>>31))*0xbf58476d1ce4e5b9ULL;
        return static_cast<size_t>(x^(x>>28));
    }
};
using Layer=std::unordered_map<Mask,Price,Hash>;
constexpr Mask bit(int n) {return Mask(1)<<n;}
constexpr Mask initial=bit(15)|bit(51)|bit(85);
constexpr int norm(int x){return x<128?x:255-x;}
struct Label {int cost=256; int a=0,b=0; Mask nodes=0;};
std::array<Label,16384> best;
std::array<Images,128> moves;
int ids[128][128];
int transform[48][128];
int gates[128][128][5];
std::vector<int> keys;

int pop(Mask& m) {
    U64 low=static_cast<U64>(m);
    int k=low?__builtin_ctzll(low):64+__builtin_ctzll(static_cast<U64>(m>>64));
    m &= m-1;
    return k;
}
int support(int a) {
    int mask=0;
    for(int r=0;r<8;r++)
        for(int i=0;i<3;i++)
            if(((a>>r)^(a>>(r^(1<<i))))&1)mask|=1<<i;
    return mask;
}
void tables(){
    int count=0;
    std::array<int,3> p={0,1,2};
    do{
        for(int phase=0;phase<8;phase++,count++){
            for(int a=0;a<128;a++){
                int v=0;
                for(int r=0;r<8;r++){
                    int h=phase;
                    for(int j=0;j<3;j++) h^=((r>>j)&1)<<p[j];
                    v|=((a>>h)&1)<<r;
                }
                transform[count][a]=norm(v);
                moves[a][count]=bit(norm(v));
            }
        }
    }while(std::next_permutation(p.begin(),p.end()));
    for(int a=1;a<128;a++) for(int b=a+1;b<128;b++){
        for(int op=0;op<5;op++){
            int x=op&1?255-a:a, y=op&2?255-b:b;
            gates[a][b][op]=norm(op==4?(a^b):(x&y));
        }
        if((initial&(bit(a)|bit(b))) || (support(a)|support(b))!=7)continue;
        int key=16384;
        for(auto& row:transform) {
            int x=row[a],y=row[b];
            key=std::min(key,128*std::min(x,y)+std::max(x,y));
        }
        ids[a][b]=ids[b][a]=key;
        if(key==128*a+b)keys.push_back(key);
    }
}

Mask canonical(const Images& parent,int z) {
    Mask least=~Mask(0);
    for(int j=0;j<48;j++) least=std::min(least,parent[j]|moves[z][j]);
    return least;
}

// For a partial program, any future pair either contains one current
// column, or still needs two gates. Freeze these bounds for a whole layer.
struct Bounds {
    int any=0;
    int partner[128]={};
    explicit Bounds(int limit) {
        for(int a=1;a<128;a++)for(int b=1;b<128;b++){
            int key=ids[a][b];
            if(!key)continue;
            int cap=std::min(limit,best[key].cost-1);
            any=std::max(any,cap);
            partner[a]=std::max(partner[a],cap);
        }
    }
};

void extend(Mask state,int cost,const Bounds& bounds,int limit,Layer& next) {
    int xs[16],n=0;
    Mask active=state|initial;
    int pair_cap=0;
    for(Mask s=active;s;){
        int a=pop(s);
        xs[n++]=a;
        pair_cap=std::max(pair_cap,bounds.partner[a]);
    }
    if(cost+10>pair_cap && cost+20>bounds.any)return;
    Mask both=0,parity=0;
    for(int i=0;i<n;i++)for(int j=i+1;j<n;j++){
        int* row=gates[xs[i]][xs[j]];
        for(int k=0;k<4;k++)both|=bit(row[k]);
        parity|=bit(row[4]);
    }
    Images images{};
    for(Mask s=state;s;){
        const auto& v=moves[pop(s)];
        for(int j=0;j<48;j++) images[j]|=v[j];
    }
    for(Mask added=(both|parity)&~(active|1);added;){
        int z=pop(added);
        int price=cost+((both&bit(z))?10:17);
        if(price>limit)continue;
        Mask nodes=state|bit(z);
        for(Mask s=state;s;){
            int a=pop(s),key=ids[a][z];
            if(!key)continue;
            Label& r=best[key];
            int x=std::min(a,z),y=std::max(a,z);
            if(price<r.cost || (price==r.cost && (nodes<r.nodes ||
               (nodes==r.nodes && 128*x+y<128*r.a+r.b))))
                r={price,x,y,nodes};
        }
        if(price+20>bounds.any && price+10>std::max(pair_cap,bounds.partner[z]))continue;
        Mask token=canonical(images,z);
        auto [it,fresh]=next.emplace(token,Price(price));
        if(!fresh && price<it->second)it->second=Price(price);
    }
}

int main(int argc,char** argv) {
    const int limit=argc==2?std::stoi(argv[1]):96;
    if(limit<40 || limit>112)return 2;
    tables();
    Layer layer;
    layer[0]=0;
    int d=0;
    while(!layer.empty()){
        int left=0;
        for(int k:keys)left+=best[k].cost>limit;
        std::cerr<<"depth "<<d<<" states "<<layer.size()<<" open "<<left<<"\n";
        Bounds bounds(limit);
        Layer next;
        for(const auto& [state,cost]:layer)extend(state,cost,bounds,limit,next);
        layer.swap(next);
        d++;
    }
    int missing=0;
    for(int key:keys) {
        auto r=best[key];
        if(r.cost>limit){missing++;continue;}
        std::cout<<key/128<<' '<<key%128<<' '<<r.cost<<' '<<r.a<<' '<<r.b;
        while(r.nodes)std::cout<<' '<<pop(r.nodes);
        std::cout<<'\n';
    }
    std::cerr<<"total "<<keys.size()<<" missing "<<missing<<"\n";
    return missing?3:0;
}
