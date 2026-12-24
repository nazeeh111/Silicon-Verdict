// Joint placement with one vertical split followed by one horizontal
// split on either side. Transposition allows the other cut order.
#pragma once
#include "space.hpp"
namespace packing {

struct Pick {
    Area value=0;
    std::array<Rect,4> r{};
    int size=0;
    void take(const Pick& p,const Pick& q) {
        if(value>=p.value+q.value)return;
        value=p.value+q.value;
        size=p.size+q.size;
        check(size<=4,"too many pieces");
        std::copy_n(p.r.begin(),p.size,r.begin());
        std::copy_n(q.r.begin(),q.size,r.begin()+p.size);
    }
    void one(Rect b) {
        if(b.area()>value) {value=b.area();size=1;r[0]=b;}
    }
    Group boxes() const {return Group(r.begin(),r.begin()+size);}
};

// Every feasible box belongs to a maximal free template. With the templates
// and secondary cuts fixed, each width is constant or linear between the
// limits below. The best sum on a feasible interval occurs at a limit.
inline std::vector<int> cuts(const Group& free,bool y){
    std::vector<int> points;
    for(auto r:free){
        if(y)r=r.transpose();
        int width=std::min(Max,r.width());
        points.push_back(r.x+Min);
        points.push_back(r.x+width);
        points.push_back(r.u-Min-Gap);
        points.push_back(r.u-width-Gap);
    }
    std::sort(points.begin(),points.end());
    points.erase(std::unique(points.begin(),points.end()),points.end());
    return points;
}

// In a range of cuts the left (low) result can only gain area when
// the cut moves right (up), and the right (high) one can only lose.
// Their separate maxima therefore bound every cut in the range.
template<class Choice> class Split {
    const std::vector<int>& points;
    const Choice& best;
    Pick result;
    void visit(int i,int j,Area low,Area high) {
        if(i+1>=j||low+high<=result.value)return;
        int m=(i+j)/2;
        Pick a=best(points[m],false), b=best(points[m],true);
        result.take(a,b);
        visit(i,m,a.value,high);
        visit(m,j,low,b.value);
    }
public:
    Split(const std::vector<int>& coords,const Choice& f):points(coords),best(f){}
    Pick solve(){
        if(points.empty())return {};
        int last=int(points.size())-1;
        Pick a=best(points.back(),false);
        Pick b=best(points.front(),true);
        result=a.value>=b.value?a:b;
        // The extreme cuts can use the entire free set in one half.
        // Include both halves at the extremes, even in a gap of zero width.
        result.take(best(points.front(),false),b);
        result.take(a,best(points.back(),true));
        visit(0,last,a.value,b.value);
        return result;
    }
};

struct Stack {
    Group clipped;
    Pick operator()(int cut,bool top)const{
        Pick best;
        for(auto r:clipped) {
            const int n=top ? r.v-std::max(r.y,cut+Gap) : std::min(r.v,cut)-r.y;
            int h=std::min(n,Max);
            if(h>=Min && Area(h)*r.width()>best.value) {
                if(top) r.y=r.v-h;
                else r.v=r.y+h;
                best.one(r);
            }
        }
        return best;
    }
};
struct Halves {
    const Group& space;
    const std::vector<int>& ys;
    Pick operator()(int cut,bool right) const {
        Stack fixed;
        fixed.clipped.reserve(space.size());
        for(auto r:space) {
            int w=std::min(Max,right ? r.u-std::max(r.x,cut+Gap) : std::min(r.u,cut)-r.x);
            if(w<Min)continue;
            if(right)r.x=r.u-w;
            else r.u=r.x+w;
            fixed.clipped.push_back(r);
        }
        if(fixed.clipped.empty())return {};
        return Split<Stack>(ys,fixed).solve();
    }
};
inline Pick shelves(const Group& space){
    auto xx=cuts(space,false),yy=cuts(space,true);
    Halves pieces{space,yy};
    return Split<Halves>(xx,pieces).solve();
}
inline Pick both_orders(Group free){
    Pick a=shelves(free);
    for(auto &r:free)r=r.transpose();
    Pick b=shelves(free);
    if(a.value>=b.value)return a;
    for(int i=0;i<b.size;++i)b.r[i]=b.r[i].transpose();
    return b;
}
} // namespace packing
