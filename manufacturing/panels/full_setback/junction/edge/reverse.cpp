// SPDX-License-Identifier: Apache-2.0
// Independent right-to-left calculation for perimeter islands. It does
// not include the forward solver or any of its geometry headers.
#include <algorithm>
#include <array>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using Score=long long;
using Box=std::array<int,4>; // left, bottom, right, top
using Boxes=std::vector<Box>;
void insist(bool b,const char* what) {
    if(!b)throw std::runtime_error(what);
}
#ifdef SMALL_ORACLE
constexpr int m=3,M=7,g=5;
#else
constexpr int m=200,M=1000,g=84;
#endif
int need(int d) {
    if(d>=g)return 0;
    if(d<=0)return g;
    static const auto separation=[](){
        std::array<int,g> a{};
        for(int i=0;i<g;i++)while(a[i]*a[i]+i*i<g*g)++a[i];
        return a;
    }();
    return separation[d];
}
struct Option {
    int y;
    Score value;
};
struct Span {
    int left=0,right=0;
    std::vector<Option> menu;
    void finish() {
        std::sort(menu.begin(),menu.end(),[](Option a,Option b){return a.y<b.y;});
        menu.push_back({M+g,0});  // always possible to remove the neighbor
    }
};
using List=std::vector<Span>;

// A curve stores the best score available at each permitted height as
// disjoint constant segments. A segment's last admissible height is y.
using Curve=std::vector<Option>;
Curve envelope(const Span& s,int separation,const std::vector<Score>* suffix=nullptr) {
    Curve c;
    for(int i=int(s.menu.size())-1;i>=0;--i) {
        int y=std::min(M,s.menu[i].y-separation);
        if(y<m) break;
        Score v=suffix?(*suffix)[i]:s.menu[i].value;
        if(!c.empty() && c.back().value>=v)continue;
        if(!c.empty() && c.back().y==y)c.pop_back();
        c.push_back({y,v});
    }
    std::reverse(c.begin(),c.end());
    insist(!c.empty() && c.back().y==M,"missing removal");
    return c;
}
Curve combine(const Curve& a,const Curve& b) {
    Curve c;
    size_t i=0,j=0;
    while(i<a.size() && j<b.size()) {
        int k=std::min(a[i].y,b[j].y);
        c.push_back({k,a[i].value+b[j].value});
        if(k==a[i].y)++i;
        if(k==b[j].y)++j;
    }
    return c;
}

struct State {
    int active=-1,ended=0;
    std::vector<Score> dp;
    std::vector<Curve> incoming;
};

// The state at x permits the next edge island to start at x or farther
// right. A neighbor may touch past and future only if left < x < right+g.
// Its area is paid on leaving the frontier. Never charge it twice.
Score suffix(int width,const Boxes& fixed,const List& items) {
    insist(width>0 && width<100000,"domain");
    std::vector<int> headroom(width,M);
    for(auto [a,y,b,v]:fixed) {
        if(y>=M+g || v<=-g)continue;
        // Cell x reaches x+1. Its gap is strictly less than g from x=a-g.
        for(int x=std::max(0,a-g);x<std::min(width,b+g);++x) {
            // The closest point belongs to one closed unit interval.
            int d=need(std::max(x-b,a-1-x));
            if(v+d>0 && d>0)headroom[x]=std::min(headroom[x],y-d);
        }
    }
    int previous=-g;
    std::vector<Curve> bonus;
    for(const Span& c:items) {
        insist(c.left>=previous+g && c.right<=width && c.right-c.left>=m,
          "overlapping neighboring projections");
        bonus.push_back(envelope(c,g));
        previous=c.right;
    }
    Span none;
    none.finish();
    auto owner=[&](int id)->const Span& {return id<0?none:items[id];};
    std::vector<State> dp(width+g+1);
    int next=int(items.size());
    for(int x=width+g;x>=0;--x) {
        State& a=dp[x];
        while(next && items[next-1].right+g>x)--next;
        a.ended=next;
        if(next<int(items.size()) && items[next].left<x)a.active=next;
        const auto& left=owner(a.active);
        if(x==width+g) a.dp={0};
        else if(a.active==dp[x+1].active) a.dp=dp[x+1].dp;
        else {
            const auto& after=dp[x+1].dp;
            auto high=*std::max_element(after.begin(),after.end());
            for(Option c:left.menu)a.dp.push_back(c.value+high);
        }
        int first=next+(a.active>=0);
        int cap=M;
        int oldgap=a.active<0 ? 0 : need(x-left.right);
        for(int u=x;u<std::min(width,x+M);) {
            cap=std::min(cap,headroom[u++]);
            if(cap<m)break;
            int w=u-x;
            if(w<m)continue;
            State& b=dp[u+g];
            if(a.active>=0 && a.active==b.active) {
                for(size_t i=0;i<a.dp.size();++i) {
                    int h=std::min(cap,left.menu[i].y-g);
                    if(h>=m)a.dp[i]=std::max(a.dp[i],b.dp[i]+Score(w)*h);
                }
                continue;
            }
            // The right state contains the score of the last partial
            // neighbor. Add only those completely between x and u.
            int n=b.ended-first;
            insist(n>=0 && n<int(b.incoming.size()),"wrong band");
            const auto& f=b.incoming[n];
            size_t k=0;
            Score top=-1;
            for(size_t i=0;i<left.menu.size();++i) {
                int h=std::min(cap,left.menu[i].y-oldgap);
                if(h<m)continue;
                // On each constant segment the best edge area is at its
                // right endpoint, or at the current cap for a partial one.
                while(f[k].y<h) {
                    top=std::max(top,f[k].value+Score(w)*f[k].y);
                    ++k;
                }
                Score add=std::max(top,f[k].value+Score(w)*h);
                a.dp[i]=std::max(a.dp[i],add+left.menu[i].value);
            }
        }
        // No future start can reach the state at x+g+M.
        if (x+g+M<=width+g) dp[x+g+M]=State{};
        if(x>=m+g) {
            int end=x-g;
            int away=a.active<0 ? 0 : need(left.left-end);
            a.incoming.push_back(envelope(left,away,&a.dp));
            for(int i=next-1;i>=0 && items[i].left>=end-M;--i)
                a.incoming.push_back(combine(a.incoming.back(),bonus[i]));
        }
    }
    insist(dp[0].active<0 && dp[0].dp.size()==1,"initial state");
    return dp[0].dp.front();
}
#ifdef SMALL_ORACLE
void example(int w,int n,int k) {
    insist(w>=1 && w<=128 && n>=0 && n<40 && k>=0 && k<16,"small domain");
    Boxes fixed(n);
    for(auto& r:fixed) for(int& v:r) std::cin>>v;
    List menus;
    for(int j=0;j<k;++j) {
        int count=0;
        Span r;
        std::cin>>r.left>>r.right>>count;
        insist(count>=1 && count<=40,"option count");
        while(count--) {
            int y=0,v=0;
            std::cin>>y>>v;
            insist(y>=0 && v-y>=m && v-y<=M,"dimensions");
            r.menu.push_back({y,(v-y)*(r.right-r.left)});
        }
        r.finish();
        menus.push_back(r);
    }
    insist(bool(std::cin),"missing fields");
    std::cout<<suffix(w,fixed,menus)<<"\n";
}
#else

// Read the archived minimum-grid coordinates without using the solver's
// normalization or option generation. Costs are integer grid squares.
int grid() {
    int x=-1;
    std::cin>>x;
    insist(x>=0 && x<=300000 && x%5==0,"coordinate");
    return x/5;
}
struct Drawing {
    int width=grid(),height=grid();
    Boxes wires,fill;
    Drawing() {
        int n=0,k=0;
        std::cin>>n>>k;
        insist(width==40416 && height==30996 && n==21573 && k==1109,"incorrect frame");
        for(int i=0;i<n+k;++i) {
            Box r;
            for(int& x:r)x=grid();
            insist(r[0]<r[2] && r[1]<r[3] && r[2]<=width && r[3]<=height,"box geometry");
            (i<n?wires:fill).push_back(r);
        }
        std::string extra;
        insist(!(std::cin>>extra),"extra box");
    }
};

Score area(const Box& b) {return Score(b[2]-b[0])*(b[3]-b[1]);}
void study(const Drawing& d,int side,int policy,int pitch) {
    insist(side>=0 && side<4 && policy>=0 && policy<=4 && pitch>=0,"plan");
    int X=side%2 ? d.height:d.width,Y=side%2 ? d.width:d.height;
    auto turn=[=](Box r) {
        int a=r[side%2],b=r[1-side%2],c=r[2+side%2],e=r[3-side%2];
        return Box{a-g,(side<2?b:Y-e)-g,c-g,(side<2?e:Y-b)-g};
    };
    Boxes keep,candidates,mob;
    for(Box b:d.wires)keep.push_back(turn(b));
    Score prior=0,frozen=0;
    int bases=0;
    for(Box b:d.fill) {
        auto r=turn(b);
        prior+=area(r);
        if(!r[1]) ++bases;
        else if(policy && r[1]<M+g)candidates.push_back(r);
        else {keep.push_back(r);frozen+=area(r);}
    }
    std::sort(candidates.begin(),candidates.end());
    if(policy==4)std::reverse(candidates.begin(),candidates.end());
    if(policy==1 || policy==2)
        std::stable_sort(candidates.begin(),candidates.end(),[=](Box a,Box b){
            return policy==1 ? a[1]<b[1]:a[1]>b[1];
        });
    for(Box b:candidates) {
        if(std::any_of(mob.begin(),mob.end(),[&](Box a){
            return std::max(a[0]-b[2],b[0]-a[2])<g;
        })) {
            keep.push_back(b); frozen+=area(b);
        } else mob.push_back(b);
    }
    std::sort(mob.begin(),mob.end());
    List exact,relaxed;
    int sites=0,choices=0;
    Score rounding=0;
    for(auto [a,y,b,v]:mob) {
        int low=1,top=Y-2*g;
        for(auto [x,l,u,h]:keep) {
            int sep=need(std::max(x-b,a-u));
            if(!sep)continue;
            if(l>=v)top=std::min(top,l-sep);
            else low=std::max(low,h+sep);
        }
        insist(low<=y && v<=top && m<=v-y && v-y<=M,"bad initial rectangle");
        const int from=std::max(low,v-M),to=std::min(top-m,M+g);
        Span points,cover;
        cover.left=points.left=a;
        cover.right=points.right=b;
        int start=from;
        Score loss=0;
        // Group every possible lower face into a bin ending on a tested
        // face. Its largest reward and greatest clearance may differ.
        for(int s=from;s<=to;++s) {
            if(s!=from && s!=y && s!=v-m && s!=top-M && s!=to &&
               (!pitch || (s-from)%pitch)) continue;
            Score best=Score(b-a)*std::min(M,top-s);
            Score spared=Score(b-a)*std::min(M,top-start);
            points.menu.push_back({s,best});
            cover.menu.push_back({s,spared});
            loss=std::max(loss,spared-best);
            start=s+1;
        }
        insist(start==to+1 && (!pitch || loss<=Score(pitch-1)*(b-a)),"uncovered bucket");
        points.finish();cover.finish();
        exact.push_back(points);relaxed.push_back(cover);
        sites+=b-a;choices+=int(points.menu.size());
        rounding+=loss;
    }
    auto best=frozen+suffix(X-2*g,keep,exact);
    auto upper=mob.empty()?best:frozen+suffix(X-2*g,keep,relaxed);
    insist(prior<=best && best<=upper && upper-best<=rounding,"inconsistent bounds");
    std::cout<<"bracket "<<side<<" "<<policy<<" "<<pitch<<" "<<bases<<" "<<mob.size()
        <<" "<<sites*5<<" "<<choices<<" "<<prior*25<<" "<<best*25<<" "
        <<upper*25<<" "<<rounding*25<<std::endl;
}
#endif
} // namespace

int main(int argc,char** argv) try {
#ifdef SMALL_ORACLE
    (void)argv;
    insist(argc==1,"no arguments");
    int w,k,n;
    while(std::cin>>w>>n>>k)example(w,n,k);
#else
    insist(argc>=4 && (argc-1)%3==0,"supply side, selector and pitch");
    const Drawing chip;
    for (int i=1;i<argc;i+=3)
        study(chip,std::stoi(argv[i]),std::stoi(argv[i+1]),std::stoi(argv[i+2]));
#endif
    return 0;
} catch(const std::exception& e) {std::cerr<<e.what()<<"\n";return 1;}
