// Evaluate signed quadratic forms on specified byte pairs. The only floating
// operations are in the unrelated extraction that produced the input text.
// Each coefficient is supplied as an outward interval of width zero or one.
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <vector>
#include <utility>

namespace {
using Count = std::int64_t;
constexpr int forms = 6, words = 65536, packed = words/8;
using Totals = std::array<Count,forms>;
using Data = std::array<unsigned char,packed>;
struct State { Data before,after; };
struct Term { int j; Totals low; std::array<unsigned char,forms> width; };
[[noreturn]] void fail(const char *why) {
  std::fprintf(stderr,"Invalid input: %s\n",why);
  std::exit(2);
}
template <typename T> void read_data(T &value) {
  if (std::fread(&value,sizeof(T),1,stdin)!=1) fail("truncated stream");
}
template <typename T> T read() {
  T result;
  read_data(result);
  return result;
}
int bit(const Data &s,int word) { return (s[word/8]>>(word%8))&1; }
}

int main() {
  std::uint16_t endian=1;
  if (*reinterpret_cast<unsigned char*>(&endian)!=1) fail("little-endian host required");
  const auto n=read<std::uint32_t>(), cases=read<std::uint32_t>(), rows=read<std::uint32_t>();
  if (!n || n>2048 || !cases || cases>words || rows>n*(n+1)/2) fail("dimensions");
  std::vector<State> planes(n);
  for (auto &p:planes) {read_data(p.before);read_data(p.after);}
  std::vector<std::vector<Term>> by_start(n);
  std::array<std::uint64_t,forms> bound{};
  std::pair<int,int> last(-1,-1);
  for (unsigned i=0;i<rows;i++) {
    const int u=read<std::uint16_t>(), v=read<std::uint16_t>();
    const std::pair<int,int> key(u,v);
    if (u>v || v>=static_cast<int>(n) || key<=last) fail("edge order");
    last=key;
    Term term{};
    term.j=v;
    for (int k=0;k<forms;k++) {
      auto value=read<Count>();
      auto width=read<unsigned char>();
      if (value==std::numeric_limits<Count>::min() || width>1) fail("coefficient");
      const auto amount=static_cast<std::uint64_t>(value<0?-value:value)+width;
      const auto room=static_cast<std::uint64_t>(std::numeric_limits<Count>::max())-bound[k];
      if (amount>room) fail("possible overflow");
      bound[k]+=amount;
      term.low[k]=value;
      term.width[k]=width;
    }
    by_start[u].push_back(term);
  }
  std::vector<int> x(n);
  int previous=-1;
  for(unsigned m=0;m<cases;m++) {
    const int word=read<std::uint16_t>();
    if (word<=previous) fail("word order");
    previous=word;
    for(unsigned i=0;i<n;i++)
      x[i]=bit(planes[i].after,word)-bit(planes[i].before,word);
    Totals low{}, span{};
    for(unsigned i=0;i<n;i++) {
      if (!x[i]) continue;
      for (auto const &pair:by_start[i]) {
        const int sign=x[i]*x[pair.j];
        if(!sign)continue;
        for(int k=0;k<forms;k++) {
          const Count c=pair.low[k],w=pair.width[k];
          low[k]+=sign>0?c:-c-w;
          span[k]+=w;
        }
      }
    }
    for(int k=0;k<forms;k++)span[k]+=low[k];
    if (std::fwrite(low.data(),sizeof(Count),forms,stdout)!=forms ||
        std::fwrite(span.data(),sizeof(Count),forms,stdout)!=forms)
      fail("short write");
  }
  if (std::getc(stdin)!=EOF || std::ferror(stdin))fail("trailing data");
  if (std::fflush(stdout))fail("output flush");
}
