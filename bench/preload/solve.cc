// Search a tight cyclic preload order. The published checker uses no C++.
// Usage: c++ -std=c++17 -O2 solve.cc -o solve && ./solve > proof.bin
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <numeric>
#include <stdexcept>
#include <utility>
#include <vector>

namespace {
using std::vector;
using std::pair;
using List = vector<int>;
using Graph = vector<List>;
using Sparse = vector<vector<uint16_t>>;
void need(bool ok, const char* why) {
    if (!ok) throw std::runtime_error(why);
}

struct Cell {
    int lo, hi, f;
    Cell(int i, int n) {
        const int a = i % n, b = i / n;
        const int p = (a*b ^ 53257) % (n*n);
        lo = p % n;
        hi = p / n;
        f = (37*a + 45*b) % n;
    }
    int savings(int j, int n) const {
        return (j%n == lo) + (j/n == hi) + (j/n == f);
    }
    List high(int n, int i) const {
        List out;
        if (hi == f) {
            for (int a=0; a<n; ++a) out.push_back(a+n*f);
        } else {
            out.push_back(lo+n*hi);
            out.push_back(lo+n*f);
        }
        out.erase(std::remove(out.begin(),out.end(),i),out.end());
        return out;
    }
};

void small() {
    for (int n : {2,4,8,16,32}) {
        for (int i=0; i<n*n; ++i) {
            Cell c(i,n);
            List edges = c.high(n,i), expected;
            std::sort(edges.begin(),edges.end());
            for (int j=0; j<n*n; ++j)
                if (i!=j && c.savings(j,n)>=2) expected.push_back(j);
            need(edges == expected,"incomplete high edge list");
        }
    }
}

template <class G> struct Matching {
    const G& graph;
    int n;
    List to, from, layer, cursor, queue;
    explicit Matching(const G& g) : graph(g), n(static_cast<int>(g.size())),
        to(n,-1), from(n,-1), layer(n), cursor(n) { queue.reserve(n); }

    bool visit(int i, int limit) {
        while (cursor[i] < static_cast<int>(graph[i].size())) {
            const int j = graph[i][cursor[i]++];
            const int p = from[j];
            if ((p<0 && layer[i]+1 == limit) ||
                (p>=0 && layer[p]==layer[i]+1 && layer[p]<limit && visit(p,limit))) {
                to[i]=j;
                from[j]=i;
                return true;
            }
        }
        layer[i]=n+1;
        return false;
    }

    int solve() {
        int total=0;
        for (;;) {
            queue.clear();
            std::fill(cursor.begin(),cursor.end(),0);
            std::fill(layer.begin(),layer.end(),-1);
            for (int i=0; i<n; ++i) if(to[i]<0) {
                layer[i]=0;
                queue.push_back(i);
            }
            int limit=n+1;
            for (size_t k=0; k<queue.size(); ++k) {
                const int i=queue[k];
                if (layer[i]>=limit) break;
                for (int j: graph[i]) {
                    const int p=from[j];
                    if (p<0) limit=layer[i]+1;
                    else if (layer[p]<0) {
                        layer[p]=layer[i]+1;
                        queue.push_back(p);
                    }
                }
            }
            // With no augmenting path the marked left vertices are exactly
            // those reachable from unmatched left vertices by alternation.
            if (limit>n) return total;
            int added=0;
            for (int i=0; i<n; ++i)
                if (to[i]<0 && layer[i]==0 && visit(i,limit)) ++added;
            need(added>0,"lost augmenting path");
            total+=added;
        }
    }
};

constexpr int B=256;
constexpr int N=B*B;
struct Cover {
    List x=List(N,0), y=List(N,0);
    int size;
    Cover() {
        Graph two(2*N);
        for (int i=0;i<N;i++) {
            const Cell c(i,B);
            for (int j: c.high(B,i)) {
                two[i].push_back(j);
                if (c.savings(j,B)==3) {
                    two[i].push_back(N+j);
                    two[N+i].push_back(j);
                }
            }
        }
        Matching<Graph> matching(two);
        size=matching.solve();
        List right(2*N,0);
        for (int i=0;i<2*N;i++) {
            if (matching.layer[i]<0) ++x[i%N];
            else for(int j:two[i]) right[j]=1;
        }
        for (int j=0;j<2*N;j++) y[j%N]+=right[j];
        need(std::accumulate(x.begin(),x.end(),0)+
             std::accumulate(y.begin(),y.end(),0)==size,"dual cardinality");
        for (int i=0;i<N;i++) {
            const Cell c(i,B);
            for (int j:c.high(B,i))
                need(x[i]+y[j]>=c.savings(j,B)-1,"invalid prices");
        }
        std::cerr<<"excess bound "<<size<<" write floor "<<2*N-size<<"\n";
    }
    Sparse tight() const {
        // For price zero store only the tight single matches. Product-low,
        // product-high and filter sets have no duplicate single matches.
        Sparse edges(N);
        for(int i=0;i<N;i++) {
            const Cell c(i,B);
            auto& v=edges[i];
            for(int j:c.high(B,i)) if (c.savings(j,B)==1+x[i]+y[j])
                v.push_back(static_cast<uint16_t>(j));
            if(x[i]) continue;
            auto add=[&](int j) {
                if(i!=j && y[j]==0 && c.savings(j,B)==1)
                    v.push_back(static_cast<uint16_t>(j));
            };
            for(int k=0;k<B;k++){
                add(c.lo+B*k);
                add(k+B*c.hi);
                if(c.f!=c.hi) add(k+B*c.f);
            }
        }
        return edges;
    }
};

struct Components {
    List parent;
    int number;
    Components():parent(N,-1),number(N) {}
    int find(int i) {
        if(parent[i]<0)return i;
        return parent[i]=find(parent[i]);
    }
    bool join(int i,int j) {
        i=find(i); j=find(j);
        if(i==j)return false;
        if(parent[i]>parent[j])std::swap(i,j);
        parent[i]+=parent[j];parent[j]=i;
        --number;
        return true;
    }
};

void mix(Sparse& edges, uint32_t seed) {
    // Deterministic Fisher-Yates order for tie breaking only.
    for(auto& row:edges) {
        for (size_t i=row.size(); i>1; --i) {
            seed ^= seed<<13;
            seed ^= seed>>17;
            seed ^= seed<<5;
            std::swap(row[i-1],row[seed%i]);
        }
    }
}

void swap_edges(Matching<Sparse>& m,int i,int j) {
    std::swap(m.to[i],m.to[j]);
    m.from[m.to[i]]=i;
    m.from[m.to[j]]=j;
}

// Join two components when exchanging their outgoing arcs keeps both tight.
int fuse(const Cover& c, const Sparse& edges, Matching<Sparse>& m) {
    Components groups;
    for (int i=0;i<N;i++) groups.join(i,m.to[i]);
    const int initial=groups.number;
    int last;
    do {
        last=groups.number;
        for (int i=0;i<N && groups.number>1;i++) {
            for (int v:edges[i]) {
                const int j=m.from[v];
                if (groups.find(i)==groups.find(j)) continue;
                if (Cell(j,B).savings(m.to[i],B)!=1+c.x[j]+c.y[m.to[i]])continue;
                groups.join(i,j);
                swap_edges(m,i,j);
                break;
            }
        }
    } while (groups.number>1 && groups.number<last);
    std::cerr<<"cycles "<<initial<<" -> "<<groups.number<<"\n";
    return groups.number;
}

void emit(const Cover& c,const List& next) {
    List seen(N,0);
    int at=0,writes=0;
    for (int n=0;n<N;n++) {
        need(!seen[at],"proper subcycle");
        seen[at]=1;
        writes+=3-Cell(at,B).savings(next[at],B);
        at=next[at];
    }
    need(at==0 && writes==2*N-c.size,"not tight");
    for(int i=0;i<N;i++){
        std::putchar(next[i]&255);
        std::putchar(next[i]>>8);
        std::putchar(c.x[i]+4*c.y[i]);
    }
    need(std::fflush(stdout)==0 && !std::ferror(stdout),"output failure");
    std::cerr<<"closing writes included, data broadcasts "<<writes<<"\n";
}

int run(){
    small();
    const Cover certificate;
    auto edges=certificate.tight();
    for(int trial=0;trial<16;trial++) {
        if(trial)mix(edges, 53257u+trial);
        Matching<Sparse> m(edges);
        const int filled=m.solve();
        std::cerr<<"trial "<<trial<<" tight matches "<<filled<<"/"<<N<<"\n";
        if(filled!=N)break;
        if(fuse(certificate,edges,m)==1){
            emit(certificate,m.to);
            return 0;
        }
    }
    std::cerr<<"unclosed bound\n";
    return 2;
}
}
int main() {
    try{return run();}
    catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
