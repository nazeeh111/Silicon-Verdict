// Extend the actual cycle by tight alternating paths and verify connectivity.
// Build with c++ -std=c++17 -O2 extend.cc -o extend
// Usage: ./extend PATH-TO-cycle.bin EMPTY-OUTPUT-DIRECTORY
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using V=std::vector<int>;
using std::string;
constexpr int N=65536, H=256;
void need(bool ok, const char* why) { if(!ok)throw std::runtime_error(why); }

struct Triple {
    int low,high,f;
    explicit Triple(int i) {
        const int a=i%H,b=i/H,p=(a*b)^53257;
        low=p%H;high=p/H;f=(37*a+45*b)%H;
    }
    int gain(int j) const {return (j%H==low)+(j/H==high)+(j/H==f);}
};

struct Prices {
    V x=V(N),y=V(N);
    int base() const {
        return std::accumulate(x.begin(),x.end(),0)+std::accumulate(y.begin(),y.end(),0);
    }
};

struct Flow {
    // Only w can have several outgoing or incoming edges. Its adjacency
    // is recovered from the other endpoints. There are no loops here.
    V to=V(N,-1), from=V(N,-1);
    int w;
    explicit Flow(int key):w(key){}
    void arc(int i,int j){
        need(i!=j,"illegal loop");
        if(i!=w)to[i]=j;
        if(j!=w)from[j]=i;
    }
    int mark(V& visited) const {
        std::fill(visited.begin(),visited.end(),0);
        visited[w]=1;
        int left=N-1;
        for(int j=0;j<N;j++) if(from[j]==w){
            for(int i=j;i!=w;i=to[i]) {
                need(!visited[i],"duplicate path node");
                visited[i]=1;
                left--;
            }
        }
        return left;
    }
    void add(const V& path) {
        int previous=w;
        for(int i:path){
            need(i!=w && to[i]!=w,"path passes hub");
            arc(previous,to[i]);
            previous=i;
        }
        arc(previous,w);
    }
};

struct Search {
    int w;
    std::vector<Triple> cells;
    Prices c;
    Flow route;
    std::array<V,2*H*2+1> bins;
    V queue,left,right,live;
    std::ofstream proof,changes;
    int solutions=0;

    Search(int word,const string& original,const string& root):
        w(word),route(w),left(N),right(N),live(N),
        proof(root+"/word-"+std::to_string(w)+".bin",std::ios::binary),
        changes(root+"/word-"+std::to_string(w)+".txt") {
        std::ifstream in(original,std::ios::binary);
        queue.reserve(N);
        for(int i=0;i<N;i++) {
            cells.emplace_back(i);
            int a=in.get(),b=in.get(),d=in.get();
            need(a>=0&&b>=0&&d>=0,"truncated base tour");
            route.arc(i,a+H*b);
            c.x[i]=1+d%4; c.y[i]=d/4;
        }
        need(in.get()==-1 && !route.mark(live),"bad base");
        need(c.base()==97869 && cells[w].gain(w)==0,"unsupported comparison");
    }

    bool tight(int i,int j) const {
        return i!=j && cells[i].gain(j)==c.x[i]+c.y[j];
    }
    void start_price(){
        for(auto& b:bins)b.clear();
        for(int i=0;i<N;i++){
            int a=c.x[i],b=c.y[i];
            need(a>=0&&a<=3&&b>=0&&b<=3,"out-of-range price");
            proof.put(static_cast<char>(a+4*b));
            if(b<=1){
                bins[2*H*b+i%H].push_back(i);
                bins[2*H*b+H+i/H].push_back(i);
                if(b==0)bins.back().push_back(i);
            }
        }
        std::cerr<<"word "<<w<<" at "<<solutions<<" saving "<<c.base()
                 <<" + "<<c.x[w]+c.y[w]<<" k\n";
    }

    bool path(V& result) {
        // Starting at the new outgoing slot for w, use tight forward
        // edges and reverse existing assigned edges of capacity one.
        std::fill(left.begin(),left.end(),-1);
        std::fill(right.begin(),right.end(),-1);
        std::array<int,4*H+1> used{};
        used.fill(-1);
        queue.clear();queue.push_back(w);left[w]=w;
        for(size_t it=0;it<queue.size();it++){
            int i=queue[it];
            if(tight(i,w)) {
                result.clear();
                for(int q=i;q!=w;q=left[q])result.push_back(q);
                std::reverse(result.begin(),result.end());
                return true;
            }
            auto visit=[&](int j) {
                if(i==j||j==w||right[j]>=0||!tight(i,j))return;
                right[j]=i;
                int v=route.from[j];
                need(v>=0,"unmatched target");
                if(left[v]<0) {left[v]=i;queue.push_back(v);}
            };
            auto group=[&](int id){
                // All targets here agree on their price and match at
                // least that many bytes with i. The only omitted member
                // after the first visit can be the forbidden diagonal.
                if(used[id]==-1) {
                    for(int j:bins[id])visit(j);
                    used[id]=i;
                } else if(used[id]>=0&&used[id]!=i) {
                    int saved=used[id];
                    used[id]=-2;
                    visit(saved);
                }
            };
            const auto& row=cells[i];
            if(row.high==row.f){
                for(int k=0;k<H;k++)visit(row.high*H+k);
            }else{
                visit(row.high*H+row.low);
                visit(row.f*H+row.low);
            }
            if(c.x[i]<=1){
                int offset=2*H*(1-c.x[i]);
                group(offset+row.low);
                group(offset+H+row.high);
                group(offset+H+row.f);
            }
            if(c.x[i]==0)group(4*H);
        }
        return false;
    }

    void next_price(){
        // Only after exhaustive reachability. No reached left vertex can
        // send a tight arc to an unreached target. For any nontight arc
        // integer slack absorbs a decrease by one.
        int old=c.base();
        need(left[w]>=0 && right[w]<0,"no separating cut");
        int shift=c.x[w]==0;
        for(int i=0;i<N;i++) {
            c.x[i]+=shift-(left[i]>=0);
            c.y[i]+=(right[i]>=0)-shift;
        }
        need(c.base()==old+solutions,"price discontinuity");
    }

    // Exchange heads on a detached cycle and a path through w. All
    // replaced and new arcs are tight, so the total cost is unchanged.
    bool join(std::vector<std::array<int,3>>& swaps) {
        int leftout=route.mark(live);
        while(leftout>0){
            bool found=false;
            for(int i=0;i<N&&!found;i++)if(!live[i]){
                int a=route.to[i];
                for(int b=0;b<N;b++){
                    if(!live[b]||b==w||!tight(i,b))continue;
                    int j=route.from[b];
                    if(!tight(j,a))continue;
                    route.arc(i,b);
                    route.arc(j,a);
                    swaps.push_back({i,j,b});
                    found=true;
                    break;
                }
                if(!found && tight(i,w)) {
                    for(int j=0;j<N;j++)if(route.to[j]==w && tight(j,a)){
                        route.arc(i,w);route.arc(j,a);
                        swaps.push_back({i,j,w});
                        found=true;
                        break;
                    }
                }
            }
            if(!found)return false;
            int next=route.mark(live);
            need(next<leftout,"exchange failed");
            leftout=next;
        }
        return true;
    }
    bool run(){
        start_price();
        V path_nodes;
        int count=0;
        while(c.x[w]+c.y[w]>0) {
            if(!path(path_nodes)){
                next_price();
                start_price();
                continue;
            }
            route.add(path_nodes);
            std::vector<std::array<int,3>> swaps;
            if(!join(swaps)){
                std::cerr<<"detached cycle at "<<solutions+1<<"\n";
                return false;
            }
            ++solutions;
            count+=static_cast<int>(swaps.size());
            changes<<path_nodes.size();
            for(int i:path_nodes)changes<<" "<<i;
            changes<<" "<<swaps.size();
            for(auto& item:swaps)
                for(int x:item)changes<<" "<<x;
            changes<<"\n";
            if(solutions%100==0)std::cerr<<solutions<<" "<<count<<" joins\n";
            need(solutions<N,"too many augmentations");
        }
        changes.close();proof.close();
        need(changes.good()&&proof.good(),"recording failure");
        std::cerr<<"plateau at "<<solutions<<" joins "<<count<<"\n";
        return true;
    }
};
}

int main(int argc,char** argv){
    if(argc!=3)return 1;
    int count=0;
    for(int word:{4794,6558,23709,65357})count+=Search(word,argv[1],argv[2]).run();
    return count==4?0:2;
}
