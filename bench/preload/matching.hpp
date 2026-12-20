#pragma once
// Shared finite bipartite matching and cycle operations.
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

}
