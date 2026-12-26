// Independent enclosure without maximal rectangles. Sweep every possible
// lower-left corner of a minimum island and group legal vertical runs.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <map>
#include <stdexcept>
#include <tuple>
#include <vector>

namespace {
using Sum=std::int64_t;
#ifdef SMALL_ORACLE
constexpr int Side=3,Cap=7,D=5;
#else
constexpr int Side=200,Cap=1000,D=84;
#endif
struct Box {
    int x,y,r,t;
    Box rotate() const {return {y,x,t,r};}
};
using Boxes=std::vector<Box>;
void insist(bool ok) {if(!ok)throw std::runtime_error("inconsistent rectangle evidence");}

// Lower and upper inclusive bounds on legal y origins at x.
struct Run {int x,a,b;};
using Zone=std::vector<Run>;
struct Event {int a,b,value;};

struct Components {
    std::vector<int> parent;
    Zone all;
    int leader(int i) {
        if(parent[i]<0)return i;
        return parent[i]=leader(parent[i]);
    }
    void connect(int x,int y){
        x=leader(x);y=leader(y);
        if(x==y)return;
        if(parent[x]>parent[y])std::swap(x,y);
        parent[x]+=parent[y];parent[y]=x;
    }

    // At each *physical* integer y (including both edges), only the
    // rightmost prior column matters. Whenever two older runs could both
    // touch the new one at this y, they already touched each other.
    void visit(Run r,std::vector<int>& frontier) {
        int id=all.size();
        parent.push_back(-1);all.push_back(r);
        int top=r.b+Side;
        int prior=-1;
        for(int y=r.a-D+1;y<top+D;y++){
            int i=frontier[y];
            if(i>=0 && i!=prior) {
                int dx=std::max(0,r.x-all[i].x-Side);
                // Compare the full runs, even if the first y is far.
                int dy=std::max({0,all[i].a-top,r.a-all[i].b-Side});
                if(dx<D&&dy<D&&dx*dx+dy*dy<D*D)connect(i,id);
            }
            prior=i;
            if(y>=r.a && y<=top)frontier[y]=id;
        }
    }
};

std::vector<Zone> sweep(int width,int height,const Boxes& wires){
    int X=width-D-Side,Y=height-D-Side;
    if(X<D||Y<D)return {};
    std::vector<std::vector<Event>> update(X+2);
    // Generate a central band, then the two exact exterior columns at
    // each horizontal distance. Equality with the rule is permissible.
    for(Box w:wires){
        auto add=[&](int left,int right,int reach){
            left=std::max(D,left);right=std::min(X,right);
            int lo=std::max(D,w.y-Side-reach),hi=std::min(Y,w.t+reach);
            if(left<=right&&lo<=hi) {
                update[left].push_back({lo,hi+1,1});
                update[right+1].push_back({lo,hi+1,-1});
            }
        };
        add(w.x-Side,w.r,D-1);
        int rem=D-1;
        for(int d=1;d<D;d++){
            while(d*d+rem*rem>=D*D)--rem;
            int l=w.x-Side-d,r=w.r+d;
            add(l,l,rem);
            add(r,r,rem);
        }
    }
    std::vector<int> delta(Y+2),frontier(height+1,-1);
    Components groups;
    for(int x=D;x<=X;x++) {
        for(auto a:update[x]) {delta[a.a]+=a.value;delta[a.b]-=a.value;}
        int active=0,base=D;
        for(int y=D;y<=Y;y++){
            active+=delta[y];
            if(active) {
                if(base<y)groups.visit({x,base,y-1},frontier);
                base=y+1;
            }
        }
        if(base<=Y)groups.visit({x,base,Y},frontier);
    }
    std::map<int,Zone> indexed;
    for(int i=0;i<int(groups.all.size());i++)
        indexed[groups.leader(i)].push_back(groups.all[i]);
    std::vector<Zone> result;
    for(auto& entry:indexed)result.push_back(std::move(entry.second));
    return result;
}
using Interval=std::pair<int,int>;
using Runs=std::vector<Interval>;
struct Answer {Box box; int single; Sum bound; int count=0; Sum area=0;};
Sum capacity(int length) {
    int best=0;
    for(int count=1;count*Side+(count-1)*D<=length;count++)
        best=std::max(best,std::min(count*Cap,length-(count-1)*D));
    return best;
}
Runs common(const Runs& a,const Runs& b) {
    Runs both;
    for(auto [i,j]:a)for(auto [k,l]:b)
        if(i<=l&&k<=j)both.push_back({std::max(i,k),std::min(j,l)});
    return both;
}

// Optimize an ordered sequence in the relaxation. The index is the
// inclusive last x of the origin run (physical right edge minus Side).
// Track every possible exact last height. The array is prefix-maximized
// just before that right edge becomes eligible for use.
Sum sequence(const std::vector<Runs>& cols) {
    int n=int(cols.size());
    std::vector<std::vector<Sum>> last(n,std::vector<Sum>(Cap+1));
    std::vector<Sum> any(n);
    std::array<int,D> delta{};
    for(int i=0;i<D;++i)while(delta[i]*delta[i]+i*i<D*D)++delta[i];
    for(int j=0;j<n;++j) {
        int q=j-Side;
        if(q>=0) {
            auto& p=last[q];
            for(int k=1;k<=Cap;++k)p[k]=std::max(p[k],p[k-1]);
            any[q]=std::max(p[Cap],q>0?any[q-1]:0);
        }
        if(cols[j].empty())continue;
        Sum prior=q>=D?any[q-D]:0;
        std::vector<Sum> gain;
        for(int i=std::max(0,q-D+1);i<=q;i++){
            if(cols[i].empty()||last[i][Cap]<=prior)continue;
            // Origin highs omit one minimum island height.
            int limit=Side-delta[q-i]+std::max(
                cols[i].back().second-cols[j].front().first,
                cols[j].back().second-cols[i].front().first);
            for(int h=Side;h<=std::min(Cap,limit-Side);++h) {
                auto v=last[i][std::min(Cap,limit-h)];
                if(v<=prior)break;
                if(int(gain.size())<=h)gain.resize(h+1,prior);
                gain[h]=std::max(gain[h],v);
            }
        }
        Runs allowed=cols[j];
        for(int end=j;end<n&&end-j+Side<=Cap;end++){
            if(end>j)allowed=common(allowed,cols[end]);
            if(allowed.empty())break;
            int height=0;
            for(auto [a,b]:allowed)height=std::max(height,b-a+Side);
            int w=end-j+Side;
            auto& dst=last[end];
            for(int h=Side;h<=std::min(height,Cap);++h)
                dst[h]=std::max(dst[h],Sum(w)*h+(h<int(gain.size())?gain[h]:prior));
        }
    }
    Sum upper=0;
    for(auto& row:last)upper=std::max(upper,*std::max_element(row.begin(),row.end()));
    return upper;
}

Answer analyze(const Zone& zone){
    int x=zone.front().x,y=zone.front().a,r=zone.back().x+Side,t=y+Side;
    std::vector<Runs> cols(r-x-Side+1);
    for(auto z:zone) {
        cols[z.x-x].push_back({z.a,z.b});
        y=std::min(y,z.a);t=std::max(t,z.b+Side);
    }
    // Integrate capacity over physical columns of the square union.
    std::map<int,int> counts;
    auto change=[&](int i,int d){
        if(i>=0&&i<int(cols.size()))for(auto [lo,hi]:cols[i]){
            if(!(counts[lo]+=d))counts.erase(lo);
            if(!(counts[hi+Side]-=d))counts.erase(hi+Side);
        }
    };
    bool single=true;
    Sum limit=0;
    for(int k=0;k<r-x;++k){
        change(k,1);change(k-Side,-1);
        if(counts.empty())continue;
        if(counts.rbegin()->first-counts.begin()->first>=2*Side+D)single=false;
        int level=0,base=0;
        for(auto [pos,value]:counts){
            if(!level)base=pos;
            level+=value;
            if(!level)limit+=capacity(pos-base);
        }
        insist(level==0);
    }
    return {{x,y,r,t},int(single),single?sequence(cols):limit};
}
using Key=std::array<int,4>;
Key to_key(Box b) {return {b.x,b.y,b.r,b.t};}
using Ways=std::map<Key,Answer>;
Ways measure(int w,int h,const Boxes& wires,const Boxes& fill,bool flip) {
    // Use the origin of a legal incumbent's lower left square to assign
    // it to a zone. The caller also checks every full rectangle.
    std::vector<int> labels(fill.size());
    Ways data;
    for(const auto& z:sweep(w,h,wires)){
        auto a=analyze(z);
        for(size_t i=0;i<fill.size();++i) {
            auto b=fill[i];
            if(b.x<a.box.x||b.r>a.box.r||b.y<a.box.y||b.t>a.box.t)continue;
            auto first=std::lower_bound(z.begin(),z.end(),b.x,
                [](Run r,int x){return r.x<x;});
            for(auto p=first;p!=z.end()&&p->x==b.x;++p)
                if(p->a<=b.y&&b.y<=p->b) {
                    ++labels[i];++a.count;
                    a.area+=Sum(b.r-b.x)*(b.t-b.y);
                }
        }
        if(flip)a.box=a.box.rotate();
        insist(data.emplace(to_key(a.box),a).second);
    }
    for(int n:labels)insist(n==1);
    return data;
}
int step() {
    int x=-1;
    std::cin>>x;
    insist(x>=0&&x<=300000&&x%5==0);
    return x/5;
}
void audit(){
    int w=step(),h=step();
    int n=0,k=0;
    std::cin>>n>>k;
    insist(n>=0&&k>=0&&n<=300000&&k<=300000);
    Boxes wires,fill;
    for(int i=0;i<n+k;++i){
        Box b{step(),step(),step(),step()};
        insist(b.x<b.r&&b.r<=w&&b.y<b.t&&b.t<=h);
        (i<n?wires:fill).push_back(b);
    }
    auto direct=measure(w,h,wires,fill,false);
    for(auto& wire:wires)wire=wire.rotate();
    for(auto& item:fill)item=item.rotate();
    auto cross=measure(h,w,wires,fill,true);
    insist(direct.size()==cross.size());
    for(const auto& [key,a]:direct) {
        auto b=cross.at(key);
        std::cout<<"limit";
        for(auto v:key)std::cout<<" "<<v;
        insist(a.count==b.count&&a.area==b.area&&a.area<=std::min(a.bound,b.bound));
        std::cout<<" "<<a.count<<" "<<a.area;
        std::cout<<" "<<a.single<<" "<<a.bound<<" "<<b.single<<" "<<b.bound<<"\n";
    }
    std::cout<<"end "<<direct.size()<<"\n";
}
}
int main(){while(std::cin>>std::ws&&!std::cin.eof())audit();}
