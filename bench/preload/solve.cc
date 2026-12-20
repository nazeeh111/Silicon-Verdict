// Search a tight cyclic preload order. The published checker uses no C++.
// Usage: c++ -std=c++17 -O2 solve.cc -o solve && ./solve > proof.bin
#include "matching.hpp"

namespace {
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
