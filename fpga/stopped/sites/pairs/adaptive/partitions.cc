// SPDX-License-Identifier: Apache-2.0
// Classify inputs by the full equality partition of both images together.
// The dictionary compares all eight bytes and the full list of class labels.
#include <array>
#include <cstdint>
#include <iostream>
#include <map>
#include <stdexcept>
#include <vector>

namespace {
using Byte = std::uint8_t;
using Label = std::uint16_t;
using Word = std::uint64_t;
using Tuple = std::array<Label, 8>;
constexpr unsigned count = 65536;

void expect(bool ok) {
    if (!ok) throw std::runtime_error("invalid arithmetic dictionary");
}
unsigned number() {
    const int a=std::cin.get(), b=std::cin.get();
    expect(a>=0 && b>=0);
    return unsigned(a+256*b);
}
void emit(unsigned n) {
    std::cout.put(char(n&255u));
    std::cout.put(char(n>>8));
}

void run() {
    const auto n=number(), c=number();
    expect(n==912 && c>0 && c<=4096);
    std::vector<Tuple> keys(n);
    for (auto& row:keys) for(auto& v:row) {
        v=Label(number());
        expect(v<c);
    }
    std::vector<std::vector<Byte>> values(c,std::vector<Byte>(count));
    for(auto& col:values) {
        std::cin.read(reinterpret_cast<char*>(col.data()),count);
        expect(std::cin.gcount()==count);
    }
    expect(std::cin.get()==std::char_traits<char>::eof());
    std::map<std::vector<Label>, unsigned> partitions;
    std::vector<Label> tags(n);
    // A small direct table with exact key comparison and linear probing.
    std::array<Word,4096> words{};
    std::array<Label,4096> first{};
    std::array<unsigned,4096> seen{};
    for (unsigned x=0;x<count;x++) {
        for(unsigned i=0;i<n;i++) {
            Word key=0;
            for(auto j:keys[i]) key=(key<<8)|values[j][x];
            unsigned slot=unsigned((key*0x9e3779b97f4a7c15ULL)>>52);
            while (seen[slot]==x+1 && words[slot]!=key) slot=(slot+1)&4095;
            if(seen[slot]!=x+1) {
                words[slot]=key;
                seen[slot]=x+1;
                first[slot]=Label(i);
            }
            tags[i]=first[slot];
        }
        const auto p=partitions.emplace(tags,x);
        emit(p.first->second);
    }
    expect(bool(std::cout));
}
}
int main() {
    std::ios::sync_with_stdio(false);
    try { run(); }
    catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
    return 0;
}
