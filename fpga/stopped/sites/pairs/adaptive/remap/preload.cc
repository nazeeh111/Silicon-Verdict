// SPDX-License-Identifier: Apache-2.0
// Enumerate each unordered pair directly. No bit-plane or mask calculation.
// A complete input row is compared by sorting exact 256-word arrays.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <numeric>
#include <stdexcept>
#include <vector>

namespace {
using Byte = unsigned char;
using Word = std::uint64_t;
using Answers = std::array<Word,256>;
void require(bool ok) {
    if (!ok) throw std::runtime_error("constant preload record");
}
unsigned next() {
    const int hi = std::cin.get(), lo = std::cin.get();
    require(hi >= 0 && lo >= 0);
    return 256u * unsigned(hi) + unsigned(lo);
}

template <std::size_t K>
void compare(const std::vector<Answers>& data, const std::array<int,K>& inputs) {
    const int n = int(data.size());
    int best = int(K), pairs = 0;
    std::vector<int> unresolved(n);
    std::vector<std::array<Word,K>> entries(n);
    for (int j=0; j<n; ++j) {
        for (std::size_t k=0; k<K; ++k) entries[j][k]=data[j][inputs[k]];
        for (int i=0; i<j; ++i) {
            int d=0;
            for (std::size_t k=0; k<K; ++k)
                d += entries[i][k] != entries[j][k];
            best = std::min(best,d);
            if (!d) {
                ++pairs;
                unresolved[i]=unresolved[j]=1;
            }
        }
    }
    std::cout << ' ' << best << ' ' << pairs << ' '
              << std::accumulate(unresolved.begin(),unresolved.end(),0) << ' ' << (1-unresolved[0]);
}

void inspect() {
    const unsigned nc = next(), nr = next();
    require(200 <= nr && nr <= 600 && nc && nc < 4096);
    std::vector<std::vector<Byte>> cols(nc, std::vector<Byte>(65536));
    for (auto& col: cols) {
        std::cin.read(reinterpret_cast<char*>(col.data()),65536);
        require(std::cin.gcount()==65536);
    }
    std::vector<std::array<unsigned,8>> ids(nr);
    for (auto& v: ids) for(auto& item:v) {
        item=next();
        require(item<nc);
    }
    require(std::cin.get()==std::char_traits<char>::eof());
    std::vector<Answers> value(nr);
    for (unsigned q=0; q<256; ++q) {
        for (unsigned i=0; i<nr; ++i) {
            value[i].fill(0);
            for (unsigned k:ids[i]) {
                const Byte* p=cols[k].data()+256*q;
                for (unsigned a=0; a<256; ++a)
                    value[i][a]=(value[i][a]<<8)|p[a];
            }
        }
        std::cout << q;
        compare<5>(value,{17,31,61,77,122});
        compare<5>(value,{13,17,95,125,123});
        compare<8>(value,{17,26,53,61,77,94,109,127});
        compare<12>(value,{21,23,24,37,52,55,58,59,77,83,86,95});
        // Sort indices. The healthy function has index zero.
        std::vector<int> order(nr);
        std::iota(order.begin(),order.end(),0);
        std::sort(order.begin(),order.end(),[&](int a,int b){return value[a]<value[b];});
        int classes=0, pairs=0, pending=0, healthy=1;
        for (unsigned i=0; i<nr;) {
            unsigned j=i+1;
            while (j<nr && value[order[j]]==value[order[i]]) ++j;
            ++classes;
            int m=int(j-i);
            if (m>1) {
                pairs+=m*(m-1)/2;
                pending+=m;
                if (value[order[i]]==value[0]) healthy=0;
            }
            i=j;
        }
        std::cout << ' ' << classes << ' ' << pairs << ' ' << pending << ' ' << healthy << '\n';
    }
}
}

int main() {
    std::ios::sync_with_stdio(false);
    try { inspect(); }
    catch (const std::exception& e) { std::cerr << e.what() << '\n';return 1; }
    return 0;
}
