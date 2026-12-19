// Per-key bounds on the nominal signed difference and its box support.
// The last record for each key is its signed sum over the fixed workload.
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <vector>
namespace {
using I=std::int64_t;
using Wide=__int128;
constexpr int nwords=65536;
using Plane=std::array<std::uint8_t,nwords/8>;
using Bin=std::array<I,8>;
using Triple=std::array<I,6>;
struct Term {unsigned i,j; Triple bounds;};
struct Item {std::vector<Term> terms; Wide low=0,high=0;};
[[noreturn]] void fail(){std::fputs("invalid edge stream\n",stderr);std::exit(2);}
template<class T>T take(){T v;if(std::fread(&v,sizeof(T),1,stdin)!=1)fail();return v;}
template<class T>void emit(const T &v){if(std::fwrite(&v,sizeof(T),1,stdout)!=1)fail();}
int bit(const Plane&p,unsigned i){return (p[i/8]>>(i%8))&1;}
}
int main(){
  constexpr auto maximum=std::numeric_limits<I>::max();
  std::uint16_t first=1;
  if(*reinterpret_cast<unsigned char*>(&first)!=1)fail();
  unsigned pins=take<std::uint32_t>(), n=take<std::uint32_t>();
  if(!pins||pins>8192||!n||n>100000)fail();
  std::vector<std::array<Plane,2>> data(pins);
  for(auto &x:data){x[0]=take<Plane>();x[1]=take<Plane>();}
  std::vector<Item> items(n);
  std::array<Wide,3> norm={};
  unsigned entries=0;
  for(auto &item:items){
    unsigned m=take<std::uint32_t>();
    if(m>pins*(pins+1)/2 || m>4000000-entries)fail();
    entries+=m; item.terms.reserve(m);
    I last=-1;
    for(unsigned k=0;k<m;++k){
      unsigned i=take<std::uint16_t>(),j=take<std::uint16_t>();
      if(i>j||j>=pins||I(i*pins+j)<=last)fail();
      last=i*pins+j;
      auto v=take<Triple>();
      for(int f=0;f<3;++f){
        I l=v[2*f],h=v[2*f+1];
        if(l>h||Wide(h)-l>1)fail();
        norm[f]+=std::max(Wide(h),-Wide(l));
        if(norm[f]>maximum)fail();
      }
      item.terms.push_back({i,j,v});
    }
  }
  if(std::getc(stdin)!=EOF||std::ferror(stdin))fail();
  std::vector<int> x(pins);
  for(unsigned w=0;w<nwords;++w){
    for(unsigned j=0;j<pins;++j)x[j]=bit(data[j][1],w)-bit(data[j][0],w);
    Bin out={};
    for(auto &item:items){
      Triple a={};
      for(const auto &t:item.terms){
        int d=x[t.i]*x[t.j];if(!d)continue;
        for(int k=0;k<6;++k)a[k]+=d>0?t.bounds[k]:-t.bounds[k^1];
      }
      I l=a[0],h=a[1];
      out[0]+=l;out[1]+=h;item.low+=l;item.high+=h;
      out[2]+=std::max<I>({0,l,-h});out[3]+=std::max(-l,h);
      for(int k=2;k<6;++k){
        if((k&1)&&a[k]<0)fail();
        out[2+k]+=std::max<I>(0,a[k]);
      }
    }
    emit(out);
  }
  for(auto &item:items){emit(item.low);emit(item.high);}
}
