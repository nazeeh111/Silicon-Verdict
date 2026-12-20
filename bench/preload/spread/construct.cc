// Parametric per-word certificates. Source and target prices are exact integers.
// Generation can fail. Only separately verified tours and lower bounds give credit.
#include "../matching.hpp"
#include <array>
#include <fstream>
#include <string>

namespace {

struct Price {
    int value=0;
    List x=List(N), y=List(N);
    int slope=0;
    int side=0;
    int split=0;
};

struct Study {
    int w;
    vector<Cell> data;
    List a=List(N),b=List(N);
    std::array<Price,3> prices;
    List active;

    explicit Study(int word):w(word) {
        for(int i=0;i<N;i++)data.emplace_back(i,B);
        for(int i=0;i<N;i++) {
            a[i]=data[i].savings(w,B);
            b[i]=data[w].savings(i,B);
        }
        need(a[w]==0 && b[w]==0,"loop must save nothing");
    }

    Price candidate(int p,int split,int side) const {
        // Split the charge p of one added copy between its source and target.
        // Cover all other single matches on one side. Individual lower prices
        // cover incident w edges. The remainder has weights zero, one or two.
        Price c;
        c.slope=p; c.side=side; c.split=split;
        for(int i=0;i<N;i++){
            c.x[i]=(i==w ? split : std::max(side, a[i]-(p-split)));
            c.y[i]=(i==w ? p-split : std::max(1-side, b[i]-split));
        }
        Graph arcs(2*N);
        for(int i=0;i<N;i++) {
            if(i==w)continue;
            for(int j:data[i].high(B,i)) {
                if(j==w)continue;
                int d=data[i].savings(j,B)-c.x[i]-c.y[j];
                if(d<=0)continue;
                arcs[i].push_back(j);
                if(d==2) {
                    arcs[i].push_back(N+j);
                    arcs[i+N].push_back(j);
                }
            }
        }
        Matching<Graph> matching(arcs);
        int target=matching.solve();
        List right(2*N,0);
        for(int i=0;i<2*N;i++) {
            if(matching.layer[i]<0){ c.x[i%N]++;target--; }
            else for(int j:arcs[i])right[j]=1;
        }
        for(int j=0;j<2*N;j++) if(right[j]){
            c.y[j%N]++;
            target--;
        }
        need(!target && c.x[w]+c.y[w]==p,"incorrect matching charge");
        c.value=std::accumulate(c.x.begin(),c.x.end(),0)+std::accumulate(c.y.begin(),c.y.end(),0);
        return c;
    }

    void prices_for_word() {
        for(int p=0;p<=2;p++){
            auto& best=prices[p];
            best.value=1000000;
            std::cerr<<"slope "<<p<<"\t";
            for(int split=0;split<=p;split++) for(int side=1;side>=0;side--){
                Price trial=candidate(p,split,side);
                std::cerr<<trial.value<<" ";
                if(trial.value<best.value)best=std::move(trial);
            }
            std::cerr<<" => "<<best.value<<" ("<<best.split<<","<<best.side<<")\n";
        }
        for(int p=0;p<=2;p++) {
            bool use=false;
            for(int k=0;k<=N && !use;k++){
                int val=prices[p].value+p*k;
                use=true;
                for(int q=0;q<=2;q++)
                    if(prices[q].value+q*k<val)use=false;
            }
            if(use)active.push_back(p);
        }
        need(active.front()==0,"no plateau");
    }

    bool tight(int i,int j) const {
        if(i==j)return false;
        int s=data[i].savings(j,B);
        for(int p:active) {
            const auto& c=prices[p];
            if(std::max(s,a[i]+b[j]-p)!=c.x[i]+c.y[j])return false;
        }
        return true;
    }

    Sparse edges() const {
        Sparse g(N);
        for(int i=0;i<N;i++){
            auto& c=data[i];
            auto add=[&](int j){
                if(tight(i,j))g[i].push_back(static_cast<uint16_t>(j));
            };
            for(int k=0;k<B;k++){
                add(c.lo+B*k);
                if(k!=c.lo) {
                    add(k+B*c.hi);
                    if(c.hi!=c.f)add(k+B*c.f);
                }
            }
        }
        return g;
    }

    int connect(const Sparse& graph, Matching<Sparse>& m) const {
        Components groups;
        for(int i=0;i<N;i++)groups.join(i,m.to[i]);
        int last;
        do{
            last=groups.number;
            for(int i=0;i<N && groups.number>1;i++) {
                for(int k:graph[i]) {
                    int j=m.from[k];
                    if(groups.find(i)==groups.find(j) || !tight(j,m.to[i])) continue;
                    groups.join(i,j);
                    swap_edges(m,i,j);
                    break;
                }
            }
        }while(groups.number>1&&groups.number<last);
        return groups.number;
    }

    bool write(const std::string& root,const List& succ) const {
        std::array<int,7> gains{};
        int base=0;
        for(int i=0;i<N;i++){
            int j=succ[i];
            int s=data[i].savings(j,B);
            base+=s;
            gains[std::max(0,a[i]+b[j]-s)]++;
        }
        std::cerr<<"base "<<base<<" gains";
        for(int x:gains)std::cerr<<" "<<x;
        std::cerr<<"\n";
        int best=base;
        int gain=6;
        for(int k=0;k<=N;k++){
            int dual=3*N+6*k;
            for(auto& p:prices)dual=std::min(dual,p.value+k*p.slope);
            if(dual!=best) {
                std::cerr<<"unsettled at "<<k<<" "<<best<<" to "<<dual<<"\n";
                return false;
            }
            while(gain>0&&!gains[gain])gain--;
            if(gain>0){best+=gain;gains[gain]--;}
        }
        need(best==prices[0].value,"extrapolation");
        std::ofstream out(root+"/word-"+std::to_string(w)+".bin",std::ios::binary);
        for(int i=0;i<N;i++) {
            out.put(static_cast<char>(succ[i]&255));
            out.put(static_cast<char>(succ[i]>>8));
            for(const auto& p:prices)out.put(static_cast<char>(p.x[i]+4*p.y[i]));
        }
        out.close();
        need(out.good(),"could not write witness");
        return true;
    }

    bool solve(const std::string& root) {
        std::cerr<<"word "<<w<<"\n";
        prices_for_word();
        auto list=edges();
        for(int trial=0;trial<8;trial++) {
            if(trial)mix(list,53257u+trial);
            Matching<Sparse> m(list);
            const int n=m.solve();
            std::cerr<<"matched "<<n<<"\n";
            if(n!=N){
                int left=0,right=0;
                for (int i=0;i<N;i++) {
                    if(m.to[i]<0) {if(left++<14)std::cerr<<" L"<<i;}
                    if(m.from[i]<0){if(right++<14)std::cerr<<" R"<<i;}
                }
                std::cerr<<"\n";return false;
            }
            int parts=connect(list,m);
            std::cerr<<"components "<<parts<<"\n";
            if(parts==1)return write(root,m.to);
        }
        return false;
    }
};
}

int main(int argc, char** argv) {
    if(argc!=2) return 1;
    small();
    int count=0;
    for(int word:{4794,6558,23709,65357})count+=Study(word).solve(argv[1]);
    std::cerr<<"certified "<<count<<"/4\n";
    return count==4?0:2;
}
