// Directional track experiment for the pinned 1x2 template. No foundry waiver.
// C++17, integer nm projected on 480 x 420 nm tracks. A* with negotiated costs.
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <queue>
#include <set>
#include <stdexcept>
#include <string>
#include <tuple>
#include <utility>
#include <vector>
using namespace std;

constexpr int X=422,Y=748,plane=X*Y,N=3*plane;
constexpr int INF=1<<29;
int loc(int x,int y,int l) { return x+X*y+(l-2)*plane; }
int layer(int v) {return v/plane+2;}
int xx(int v) {return v%X;}
int yy(int v) {return (v%plane)/X;}
int step(int v) {return layer(v)==3?1:X;}
int metric(int a,int b) {
    int dx=abs(xx(a)-xx(b)),dy=abs(yy(a)-yy(b));
    return 8*dx+7*dy+abs(layer(a)-layer(b))*34;
}
struct Net{
    int id;
    vector<int> pins,nodes;
    vector<pair<int,int>> edges;
    bool bad=true;
};
struct Visit{
    int bound,cost,v;
    bool operator<(const Visit& b) const{
        if(bound!=b.bound)return bound>b.bound;
        if(cost!=b.cost)return cost<b.cost;
        return v>b.v;
    }
};
vector<int> mask(N), used(N), distanceTo(N,INF), prevV(N), hist(N);
vector<int> work;
vector<uint8_t> tree(N);
vector<Net> nets;
int penalty=12;
void reservePin(int v,int id) {
    if(mask.at(v)==0 || mask[v]==id)mask[v]=id;
    else mask[v]=-1;
}
void occupancy(Net& n,int diff){
    for(int v:n.nodes)used[v]+=diff;
}
bool conflict(int v){int d=step(v);return used[v] || used[v-d] || used[v+d];}

void route(Net& n){
    occupancy(n,-1);
    const int first=n.pins[0];
    n.edges.clear();n.nodes={first};tree[first]=1;
    vector<int> pending(n.pins.begin()+1,n.pins.end());
    while(!pending.empty()){
        int distance=INF,point=-1,target=-1;
        for(int v:pending) {
            for(int u:n.nodes){
                int k=metric(u,v);
                if(k<distance){distance=k;point=v;target=u;}
            }
        }
        pending.erase(find(pending.begin(),pending.end(),point));
        if(tree[point])continue;
        priority_queue<Visit> q;
        work.clear();
        work.push_back(point);distanceTo[point]=0;
        q.push({distance,0,point});
        int sink=-1;
        while(!q.empty()){
            auto [bound,cost,v]=q.top();q.pop();
            if(cost!=distanceTo[v])continue;
            if(tree[v]){sink=v;break;}
            int d=step(v);
            for(int u:array<int,4>{v+d,v-d,v+plane,v-plane}){
                if(u<0 || u>=N)continue;
                if(!tree[u] && mask[u]!=0 && mask[u]!=n.id)continue;
                int extra=abs(v-u)==plane?34:((d==1)?8:7);
                if(!tree[u])extra+=hist[u]+(conflict(u)?penalty:0);
                int nd=cost+extra;
                if(nd>=distanceTo[u])continue;
                if(distanceTo[u]==INF)work.push_back(u);
                distanceTo[u]=nd;prevV[u]=v;
                int h=tree[u]?0:metric(u,target);
                q.push({nd+h+h/3,nd,u});
            }
        }
        for(int v:work)distanceTo[v]=INF;
        if(sink<0){
            cerr<<"unreachable net "<<n.id<<" terminal "<<xx(point)<<" "<<yy(point)<<" "<<layer(point)<<endl;
            throw runtime_error("track search exhausted");
        }
        // The tree already contains sink. Add just the new branch.
        for(int v=sink;v!=point;){
            int u=prevV[v];
            n.edges.emplace_back(v,u);
            n.nodes.push_back(u);tree[u]=1;v=u;
        }
    }
    for(int v:n.nodes)tree[v]=0;
    occupancy(n,1);
}
int main(int argc,char **argv){
    ios::sync_with_stdio(false);
    int blocks,total;
    if(!(cin>>blocks>>total) || blocks<0 || total<=0)return 2;
    for(int l=2;l<=4;l++)for(int x=0;x<X;x++)for(int y=0;y<Y;y++)
        if(x==0||y==0||x==X-1||y==Y-1)mask[loc(x,y,l)]=-1;
    auto readNode=[](){
        int x,y,l;
        if(!(cin>>x>>y>>l)||x<=0||y<=0||x>=X-1||y>=Y-1||l<2||l>4)
            throw runtime_error("invalid track");
        return loc(x,y,l);
    };
    for(int i=0;i<blocks;i++)mask[readNode()]=-1;
    set<int> ids;
    for(int i=0;i<total;i++){
        int id,np;
        if(!(cin>>id>>np)||np<2||id<=0||!ids.insert(id).second)return 2;
        Net n;n.id=id;
        for(int j=0;j<np;j++){
            int v=readNode();
            n.pins.push_back(v);
            for(int k=-1;k<=1;k++)reservePin(v+k*step(v),id);
        }
        nets.push_back(n);
    }
    for(auto &n:nets)for(int v:n.pins)if(mask[v]!=n.id){
        cerr<<"pin collision "<<n.id<<" at "<<xx(v)<<" "<<yy(v)<<" "<<layer(v)<<endl;return 3;
    }
    stable_sort(nets.begin(),nets.end(),[](const Net&a,const Net&b){return a.pins.size()>b.pins.size();});
    int limit=argc==2?stoi(argv[1]):100;
    for(int round=0;round<limit;round++){
        for(auto &n:nets)if(n.bad)route(n);
        int collisions=0,dirty=0;
        for(auto &n:nets){
            occupancy(n,-1);n.bad=false;
            for(int v:n.nodes)if(conflict(v)){
                n.bad=true;collisions++;
                int d=step(v);
                hist[v]+=22;hist[v-d]+=6;hist[v+d]+=6;
            }
            occupancy(n,1);
            dirty+=n.bad;
        }
        cerr<<"round "<<round<<" conflicting nets "<<dirty<<" vertices "<<collisions<<endl;
        if(!dirty){
            for(auto &n:nets){
                cout<<n.id<<' '<<n.edges.size()<<'\n';
                for(auto [a,b]:n.edges)cout<<a<<' '<<b<<'\n';
            }
            return 0;
        }
        penalty=min(1100,penalty+20);
        reverse(nets.begin(),nets.end());
    }
    return 4;
}
