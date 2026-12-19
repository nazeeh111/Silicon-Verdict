// Compute intervals on sparse signed quadratic forms with no scoring labels.
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <vector>

namespace {
constexpr int Words=65536, Planes=11;
using I=std::int64_t;
using Bounds=std::array<I,2*Planes>;
using Signals=std::array<std::uint8_t,Words/8>;
struct Pin { Signals first,second; };
struct Pair {
  unsigned i,j;
  Bounds terms;
};
[[noreturn]] void fail(){ std::fputs("Invalid paired block\n",stderr); std::exit(2); }
template<class T> T take(){
  T t;
  if(std::fread(&t,sizeof t,1,stdin)!=1) fail();
  return t;
}
int value(const Signals &s,int t){ return (s[t/8]>>(t%8))&1; }
}
int main(){
  std::uint16_t endian=1;
  if (*reinterpret_cast<unsigned char*>(&endian)!=1) fail();
  auto pins=take<std::uint32_t>();
  auto count=take<std::uint32_t>();
  if (!pins || pins>8192 || count>pins*(pins+1)/2) fail();
  std::vector<Pin> source(pins);
  for(auto &p:source){ p.first=take<Signals>(); p.second=take<Signals>(); }
  std::vector<Pair> terms;
  std::array<I,Planes> budget={};
  I last=-1;
  const I cap=std::numeric_limits<I>::max();
  for(unsigned m=0;m<count;m++){
    const unsigned i=take<std::uint16_t>(),j=take<std::uint16_t>();
    if(i>j || j>=pins || I(i*pins+j)<=last) fail();
    last=i*pins+j;
    const auto t=take<Bounds>();
    for (int c=0;c<Planes;c++){
      I lo=t[2*c],hi=t[2*c+1];
      if (lo>hi || lo< -cap) fail();
      I cost=std::max(hi,-lo);
      if(cost>cap-budget[c]) fail();
      budget[c]+=cost;
    }
    terms.push_back({i,j,t});
  }
  if (std::getc(stdin)!=EOF || std::ferror(stdin)) fail();
  std::vector<int> x(pins);
  for(int t=0;t<Words;t++){
    for(unsigned k=0;k<pins;k++) x[k]=value(source[k].second,t)-value(source[k].first,t);
    Bounds total={};
    for(const auto &p:terms) {
      const int sign=x[p.i]*x[p.j];
      if(sign>0) {
        for(int c=0;c<2*Planes;c++) total[c]+=p.terms[c];
      } else if(sign<0) {
        for(int c=0;c<2*Planes;c++) total[c]-=p.terms[c^1];
      }
    }
    if(std::fwrite(total.data(),sizeof(I),total.size(),stdout)!=total.size()) fail();
  }
  return std::fflush(stdout)==0 ? 0:2;
}
