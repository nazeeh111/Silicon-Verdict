// Exact optimization for the rectangles crossing one selected grid row.
// All geometry is in units of five nanometres. See plan.md for the limits.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <tuple>
#include <vector>

namespace {
using Cost = std::int64_t;
#ifdef MICRO_CHECK
constexpr int Side=3, Big=7, Gap=2, Pitch=5;
#else
constexpr int Side=200, Big=1000, Gap=84, Pitch=5;
#endif
constexpr int Reach=Big-Side+1;
struct Rect {int x=0,y=0,u=0,v=0;};
using Layout=std::vector<Rect>;
struct Span {int a,b;};
struct Event {int a,b,n;};
void require(bool condition){ if(!condition)throw std::runtime_error("invalid geometry"); }
Cost area(Rect r){ return Cost(r.u-r.x)*(r.v-r.y); }
Cost sum(const Layout &shapes){ Cost a=0;for(auto &r:shapes)a+=area(r);return a; }
void flip(Layout &shapes){ for(auto &r:shapes){std::swap(r.x,r.y);std::swap(r.u,r.v);} }
int value(){int x=-1;std::cin>>x;require(x>=0&&x<=800000);return x;}
int coord(){int n=value();require(n%Pitch==0);return n/Pitch;}
Rect read_box(int w,int h){int x=coord(),y=coord(),u=coord(),v=coord();require(u>x&&v>y&&u<=w&&v<=h);return {x,y,u,v};}

class Domain {
  int w,h,border;
  std::vector<std::vector<Span>> runs;
  std::array<int,Gap> clearance{};
public:
  Domain(int width,int height,int edge,const Layout& wires):w(width),h(height),border(edge),runs(width){
    // Forbidden origins are the union of rectangles with rounded corners.
    std::vector<std::vector<Event>> events(w+1);
    for(int dx=0,dy=Gap;dx<Gap;dx++){
      while(dy>0 && dx*dx+(dy-1)*(dy-1)>=Gap*Gap)--dy;
      clearance[dx]=dy;
    }
    int a=edge,z=w-Side-edge+1,b=edge,t=h-Side-edge+1;
    require(a<z&&b<t);
    for(auto box:wires){
      for(int dx=0;dx<Gap;dx++){
        if(dx+1<Gap&&clearance[dx+1]==clearance[dx])continue;
        int dy=clearance[dx]-1;
        int lo=std::max(a,box.x-Side-dx),hi=std::min(z,box.u+dx+1);
        int under=std::max(b,box.y-Side-dy),over=std::min(t,box.v+dy+1);
        if(lo<hi&&under<over){
          events[lo].push_back({under,over,1});
          events[hi].push_back({under,over,-1});
        }
      }
    }
    std::vector<int> delta(h+2);
    for(int i=a;i<z;){
      int next=i+1;while(next<z&&events[next].empty())next++;
      for(auto e:events[i]){delta[e.a]+=e.n;delta[e.b]-=e.n;}
      int active=0,first=-1;
      for(int j=b;j<=t;j++){
        active+=delta[j];
        if(!active&&j<t){if(first<0)first=j;}
        else if(first>=0){runs[i].push_back({first,j});first=-1;}
      }
      require(active==0);
      for(int q=i+1;q<next;q++)runs[q]=runs[i];
      i=next;
    }
  }

  Layout solve(const Layout &fixed,int line)const{
    std::vector<int> lo(w,std::max(border,line-Big+1));
    std::vector<int> hi(w,std::min(h-border-Side,line+Big-Side));
    // All fixed islands lie entirely below or above this row. For
    // each possible square column, clip the interval of origin heights.
    for(Rect r:fixed){
      require(r.v<=line||r.y>line);
      if(r.v+Gap<line-Big||r.y-Gap>line+Big)continue;
      for(int x=std::max(0,r.x-Side-Gap+1);x<std::min(w,r.u+Gap);x++){
        int dx=std::max({0,r.x-x-Side,x-r.u});
        if(r.v<=line)lo[x]=std::max(lo[x],r.v+clearance[dx]);
        else hi[x]=std::min(hi[x],r.y-Side-clearance[dx]);
      }
    }
    std::vector<Cost> dp(w+1);
    std::vector<Rect> which(w+1);
    std::vector<int> last(h,-2),length(h);
    std::vector<Span> stack(2*Big+2);
    std::array<int,Reach+1> heights{},bottom{};
    for(int x=0;x<w;x++){
      dp[x+1]=dp[x];
      if(lo[x]>line||hi[x]<line-Side+1||lo[x]>hi[x])continue;
      // At offset y store the number of consecutive free origins
      // ending in column x. Only a run that intersects the band
      // [line-Side+1,line] can belong to a crossing rectangle.
      int maxlen=0;
      for(auto run:runs[x]){
        int a=std::max(lo[x],run.a), b=std::min(hi[x]+1,run.b);
        if(a>=b||a>line||b<=line-Side+1)continue;
        int k=0;
        for(int j=a;j<=b;j++){
          int span=0,start=j;
          if(j<b){
            span=last[j]==x-1?std::min(length[j]+1,Reach):1;
            length[j]=span;last[j]=x;
          }
          while(k&&stack[k-1].b>span){
            Span s=stack[--k];start=s.a;
            if(s.a<=line&&j>line-Side+1){
              int height=std::min(j-s.a+Side-1,Big);
              if(height>heights[s.b]){
                heights[s.b]=height;bottom[s.b]=s.a;
                maxlen=std::max(maxlen,s.b);
              }
            }
          }
          if(span&&(!k||stack[k-1].b<span))stack[k++]={start,span};
        }
      }
      // Suffix maximum converts height records for maximal horizontal
      // runs into optimal heights for every possible smaller width.
      int y=0,v=0;
      for(int r=maxlen;r>=1;r--){
        if(heights[r]>v){v=heights[r];y=bottom[r];}
        heights[r]=0;
        int start=x-r+1;
        int previous=std::max(0,start-Gap-Side+1);
        Cost total=dp[previous]+Cost(r+Side-1)*v;
        if(total>dp[x+1]){
          dp[x+1]=total;
          which[x+1]={start,y,x+Side,y+v};
        }
      }
    }
    // Prefix k contains origins at columns [0,k). A predecessor
    // with its final origin at j ends at j+Side, hence the +1.
    Layout answer;
    for(int x=w;x>0;){
      if(dp[x]==dp[x-1]){--x;continue;}
      auto r=which[x];require(r.y<=line&&line<r.v);
      answer.push_back(r);x=std::max(0,r.x-Gap-Side+1);
    }
    require(sum(answer)==dp.back());
    return answer;
  }
  Cost change(Layout &all,int line)const{
    Layout fixed;
    Cost before=0;
    for(auto r:all){
      if(r.y<=line&&line<r.v)before+=area(r);
      else fixed.push_back(r);
    }
    Layout newset=solve(fixed,line);
    Cost after=sum(newset);
    if(after<before)throw std::runtime_error("regression");
    if(after>before){
      fixed.insert(fixed.end(),newset.begin(),newset.end());
      all.swap(fixed);
    }
    return after-before;
  }
  int run(Layout &all,int offset,bool reverse,int step)const{
    int count=0;for(int j=offset;j<h;j+=step)count+=change(all,reverse?h-1-j:j)>0;
    return count;
  }
};

void write(const Layout& all){
  for(auto r:all)std::cout<<r.x*Pitch<<" "<<r.y*Pitch<<" "<<r.u*Pitch<<" "<<r.v*Pitch<<"\n";
}
}
int main(int argc,char** argv)try{
  const int w=coord(),h=coord(),n=value(),k=value();
  Cost original;std::cin>>original;
  Layout wires,placed;
  for(int i=0;i<n;i++)wires.push_back(read_box(w,h));
  for(int i=0;i<k;i++)placed.push_back(read_box(w,h));
  std::string extra; require(!(std::cin>>extra));
  const int edge=(argc==3&&std::string(argv[1])=="edge")?std::stoi(argv[2]):Gap;
  require(edge>0&&edge<=Gap);
  Domain horizontal(w,h,edge,wires);
  if(argc>1&&std::string(argv[1])=="row"){
    require(argc==3);horizontal.change(placed,std::stoi(argv[2]));write(placed);return 0;
  }
  flip(wires);
  Domain vertical(h,w,edge,wires);
  constexpr int cycles=4;
  for(int p=0;p<cycles;p++){
    for(int dir=0;dir<2;dir++){
      if(dir)flip(placed);
      int count=(dir?vertical:horizontal).run(placed,(Side/2+p*47)%Side,(p+dir)%2,Side);
      if(dir)flip(placed);
      std::cerr<<p<<" "<<dir<<" "<<count<<" "<<placed.size()<<" "<<sum(placed)*Pitch*Pitch<<" "<<original+sum(placed)*Pitch*Pitch<<"\n";
    }
  }
  write(placed);
}
catch(const std::exception &ex){std::cerr<<ex.what()<<"\n";return 2;}
