// Simultaneous movement of every face along one axis.
// For fixed projections on the other axis and fixed orders, all constraints
// have the form x[u]-x[v] <= c. An improving unit move is a maximum-weight
// closed set in the graph of tight constraints. The reference vertex lets
// the same cut move the complement in the negative direction.
#pragma once
#include "space.hpp"
#include <queue>

namespace packing {
namespace faces {
struct Flow {
    struct Edge {int to, rev; Area cap;};
    std::vector<std::vector<Edge>> adj;
    std::vector<int> level, next;
    int start, end;
    explicit Flow(int n):adj(n+2),level(n+2),next(n+2),start(n),end(n+1){}
    void add(int a,int b,Area capacity){
        int i=int(adj[a].size()), j=int(adj[b].size());
        adj[a].push_back({b,j,capacity});
        adj[b].push_back({a,i,0});
    }
    bool layers(){
        std::fill(level.begin(),level.end(),-1);
        std::fill(next.begin(),next.end(),0);
        std::queue<int> q;
        level[start]=0;
        q.push(start);
        while(!q.empty()){
            int v=q.front();q.pop();
            for(auto e:adj[v])if(e.cap>0 && level[e.to]<0){
                level[e.to]=level[v]+1;
                q.push(e.to);
            }
        }
        return level[end]>=0;
    }
    Area augment(int v,Area capacity){
        if(v==end)return capacity;
        for(int& i=next[v];i<int(adj[v].size());++i){
            auto& e=adj[v][i];
            if(e.cap==0 || level[e.to]!=level[v]+1)continue;
            Area a=augment(e.to,std::min(capacity,e.cap));
            if(a>0){
                e.cap-=a;
                adj[e.to][e.rev].cap+=a;
                return a;
            }
        }
        return 0;
    }
    Area solve(Area maximum){
        Area value=0;
        while(layers()){
            while(Area d=augment(start,maximum))value+=d;
        }
        return value;
    }
};

struct Rule {int u,v,limit;};
struct Model {
    std::vector<int> x={0};
    std::vector<Area> weight={0};
    std::vector<Rule> rules;
    void enforce(int u,int v,int c){
        check(x[u]-x[v]<=c,"infeasible origin");
        rules.push_back({u,v,c});
    }
    Area objective()const{
        Area y=0;
        for(size_t i=0;i<x.size();++i)y+=x[i]*weight[i];
        return y;
    }
    // One residual cut also supplies the optimality certificate at termination.
    bool move(){
        int n=int(x.size());
        Flow flow(n);
        Area sum=0;
        for(int i=0;i<n;++i)if(weight[i]>0){
            flow.add(flow.start,i,weight[i]);
            sum+=weight[i];
        }else if(weight[i]<0)flow.add(i,flow.end,-weight[i]);
        for(auto r:rules){
            int d=x[r.u]-x[r.v];
            check(d<=r.limit,"rule violated");
            if(d==r.limit)flow.add(r.u,r.v,1+sum);
        }
        Area gain=sum-flow.solve(sum);
        if(!gain)return false;
        auto picked=[&](int i){return int(flow.level[i]>=0);};
        int reach=INT32_MAX;
        for(auto r:rules)if(picked(r.u)>picked(r.v))
            reach=std::min(reach,r.limit-x[r.u]+x[r.v]);
        check(reach>0 && reach<INT32_MAX,"unbounded or infeasible cut");
        Area before=objective();
        for(int i=1;i<n;++i)x[i]+=reach*(picked(i)-picked(0));
        check(objective()==before+reach*gain,"bad improvement");
        return true;
    }
};
inline int distance(Rect a,Rect b){
    int d=std::max({a.y-b.v,b.y-a.v,0});
    return d<Gap?clearance[d]:0;
}

inline Model build(Rect room,const Group& fill,const Group& wires){
    Model p;
    std::vector<int> lo,hi;
    for(auto r:fill){
        check(r.width()>=Min && r.width()<=Max && r.height()>=Min &&
              r.height()<=Max && r.y>=room.y && r.v<=room.v,"dimension");
        int a=room.x,b=room.u;
        for(auto w:wires){
            int d=distance(r,w);
            if(!d)continue;
            if(w.u<=r.x)a=std::max(a,w.u+d);
            else b=std::min(b,w.x-d);
        }
        lo.push_back(a);hi.push_back(b);
        int left=int(p.x.size()),right=left+1;
        p.x.push_back(r.x);p.x.push_back(r.u);
        p.weight.push_back(-r.height());p.weight.push_back(r.height());
        p.enforce(0,left,-a);p.enforce(right,0,b);
        p.enforce(left,right,-Min);p.enforce(right,left,Max);
    }
    for(int i=0;i<int(fill.size());++i)for(int j=0;j<i;++j){
        int d=distance(fill[i],fill[j]);
        if(!d)continue;
        int a=fill[i].x<fill[j].x?i:j,b=i+j-a;
        if(hi[a]+d>lo[b])p.enforce(2*a+2,2*b+1,-d);
    }
    return p;
}
inline Group solve(const Tile& t,bool flip){
    Group v=t.fill;
    auto swap=[](Group& g){for(auto& r:g)r=r.transpose();};
    if(flip)swap(v);
    Model model;
    if(flip){
        Group wires=t.wires;
        swap(wires);
        model=build(t.room.transpose(),v,wires);
    }else model=build(t.room,v,t.wires);
    while(model.move()){}
    for(size_t i=0;i<v.size();++i){
        v[i].x=model.x[2*i+1];v[i].u=model.x[2*i+2];
    }
    if(flip)swap(v);
    check(total(v)==model.objective() && total(v)>=total(t.fill),"objective");
    return v;
}
} // namespace faces
} // namespace packing
