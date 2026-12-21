// SPDX-License-Identifier: Apache-2.0
// Independent symbol-count proof for both 32,768-entry orders.
// Every bit refers to one tested address, never a bit of the observed word.
#include <array>
#include <cstdint>
#include <iostream>
#include <map>
#include <stdexcept>
#include <utility>
#include <vector>
using namespace std;
using Bits=uint64_t;
using Segment=array<unsigned char,64>;
using Code=array<unsigned,8>;
using Orders=array<Segment,3>;
using Trace=vector<unsigned char>;
using Column=vector<Bits>;

static void need(bool ok) {if(!ok) throw runtime_error("schedule disagreement");}
static void bytes(unsigned char* buf, unsigned n) {
    cin.read(reinterpret_cast<char*>(buf),n);
    need(cin.gcount()==n);
}
static unsigned header(){
    unsigned char x[2];
    bytes(x,2);
    return x[0]+256u*x[1];
}
static unsigned count(Bits word){return __builtin_popcountll(word);}
static Bits low(unsigned n){return n==64?~Bits(0):(Bits(1)<<n)-1;}
static bool early(Bits value, unsigned policy,bool baseline) {
    if(baseline && !(value&low(3+policy))) return false;
    if(!(value&low(6-policy))) return false;
    for(unsigned k=2;k<=16;++k)
        if(count(value&low(4*k))<k) return false;
    return true;
}

static void inspect(const Orders& seq,unsigned expected) {
    unsigned n=header(), types=header();
    need(n==expected && types>0 && types<4096);
    vector<Code> code(n);
    for(auto& row:code) for(auto& x:row){x=header();need(x<types);}
    vector<Trace> samples(types,Trace(65536));
    for(auto& v:samples) bytes(v.data(),65536);

    // Each pair of byte functions has a 64-bit difference mask in each
    // block. Cache these masks before forming any eight-byte differences.
    map<pair<unsigned,unsigned>,Column> memo;
    auto difference=[&](unsigned a,unsigned b) -> const Column& {
        if(b<a) swap(a,b);
        auto key=make_pair(a,b);
        auto it=memo.find(key);
        if(it!=memo.end()) return it->second;
        Column row(513);
        const auto& x=samples[a];const auto& y=samples[b];
        // Rows 0,1 independently cover the two orders on block zero.
        // Rows 2..512 follow the common order on blocks 1..511.
        for(unsigned slot=0;slot<513;++slot){
            const auto& order=seq[slot<2?slot:2];
            const unsigned base=slot<2?0:(slot-1)*128;
            Bits flags=0;
            for(unsigned i=0;i<64;++i){
                const unsigned addr=base+order[i];
                flags|=Bits(x[addr]!=y[addr])<<i;
            }
            row[slot]=flags;
        }
        return memo.emplace(key,std::move(row)).first->second;
    };

    unsigned total=0;
    for(unsigned u=0;u<n;++u) for(unsigned v=u+1;v<n;++v){
        array<Bits,513> x{};
        for(unsigned k=0;k<8;++k) {
            unsigned a=code[u][k], b=code[v][k];
            if(a==b) continue;
            const auto& z=difference(a,b);
            for(unsigned j=0;j<513;++j) x[j]|=z[j];
        }
        need(early(x[0],0,!u) && early(x[1],1,!u));
        need(count(x[1])==count(x[0]));
        unsigned accumulated=count(x[0]);
        // Check every group of four, even the first group of each new
        // block where a schedule with no spare distance is vulnerable.
        for(unsigned slot=2;slot<513;++slot){
            const Bits changed=x[slot];
            unsigned target=(slot-1)*16;
            need(accumulated>=target);
            unsigned spare=accumulated-target;
            if(spare<16) {
                for(unsigned k=spare+1;k<=16;++k)
                    need(count(changed&low(4*k))+spare>=k);
            }
            // The full block must itself provide sixteen differing words.
            need(count(changed)>=16);
            accumulated+=count(changed);
        }
        need(accumulated>=8192);
        ++total;
    }
    cout<<n<<" classes, "<<total<<" pairs, 512 disjoint blocks per policy.\n";
}

int main(){
    try{
        ios::sync_with_stdio(false);
        Orders seq;
        for(auto& block:seq){
            bytes(block.data(),64);
            array<bool,128> seen{};
            for(unsigned x:block){need(x<128 && !seen[x]);seen[x]=true;}
        }
        inspect(seq,486);inspect(seq,426);
        need(cin.peek()==EOF && cin.eof() && !cin.bad());
        return 0;
    }catch(const exception& e){cerr<<e.what()<<'\n';return 1;}
}
