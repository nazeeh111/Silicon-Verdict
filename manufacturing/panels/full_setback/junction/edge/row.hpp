// SPDX-License-Identifier: Apache-2.0
// On a strip with y=0 at the permitted perimeter, place an arbitrary number
// of edge rectangles. A neighboring span has a finite menu of alternatives,
// including deletion. Their x projections must be separated by Gap.
#pragma once

#include "../../space.hpp"

namespace packing::edge {

struct Menu {
    int a, b;
    Group options;
};

inline int ceiling(const Rect& box, int left, int right) {
    if (box.width() == 0) return Max;   // Absent.
    int dx = std::max({0, left-box.u, box.x-right});
    if (dx >= Gap) return Max;
    int dy = clearance[dx];
    if (box.v + dy <= 0) return Max;
    return std::min(Max, box.y - dy);
}

// Store the exact height limit of each unit interval at the edge. The
// closest point to the whole footprint occurs in at least one such interval,
// including its endpoints. A negative entry also forbids a minimum height.
inline std::vector<int> profile(int w, const Group& fixed) {
    std::vector<int> h(w, Max);
    for (Rect box : fixed) {
        if (box.y >= Max+Gap || box.v <= -Gap) continue;
        int first = std::max(0, box.x-Gap);
        int last = std::min(w, box.u+Gap);
        for (int i = first; i < last; ++i)
            h[i] = std::min(h[i], ceiling(box, i, i+1));
    }
    return h;
}

struct State {
    Area value = -1;
    int left = -1;      // -1 means no rectangle was added at this step.
    int prior = -1;     // Option on the previous frontier.
    int height = 0;     // All newly completed menus take their best compatible value.
};

struct Front {
    int seen = 0;
    int active = -1;
    std::vector<State> dp;
};

struct Result {
    Group fill;
    Area score = 0;
    long long intervals = 0;
};

// Fully crossed menus share the same cap function for every pair of
// frontier states. For a given width, cache the best earlier breakpoint.
// If there is a tie use the original menu order, trying the cap first.
struct Band {
    std::array<Area,Max+1> extra{};
    std::array<int,Max+1> below{};
    std::vector<int> index;
    int count=0;

    void prepare(const std::vector<Menu>& menus,int first,int end) {
        std::vector<std::pair<int,int>> events;
        for (int j=first;j<end;++j) {
            const auto& items=menus[j].options;
            for (int h=Min;h<=Max;++h) {
                Area top=0;
                for (Rect r:items) if (r.y>=h+Gap) top=std::max(top,r.area());
                extra[h]+=top;
            }
            for (Rect r:items) {
                int h=r.y-Gap;
                if (h>=Min && h<Max) events.emplace_back(h,int(events.size()));
            }
        }
        std::sort(events.begin(),events.end());
        count=int(events.size());
        int n=0;
        for (int h=Min;h<=Max;++h) {
            while (n<count && events[n].first<h) ++n;
            below[h]=n;
        }
        index.resize((Max-Min+1)*count);
        for (int w=Min;w<=Max;++w) {
            int best=-1;
            Area score=-1;
            for (int k=0;k<count;++k) {
                int h=events[k].first;
                Area value=Area(w)*h+extra[h];
                if (value>score || (value==score && events[k].second<events[best].second)) {
                    best=k;
                    score=value;
                }
                index[(w-Min)*count+k]=events[best].first;
            }
        }
    }

    int optimize(int w,int cap) const {
        int n=below[cap];
        if (!n) return cap;
        int alternate=index[(w-Min)*count+n-1];
        if (extra[alternate]-extra[cap] > Area(w)*(cap-alternate)) return alternate;
        return cap;
    }
};

class Row {
    int width;
    const std::vector<Menu>& menus;
    const std::vector<int> limits;
    std::vector<Front> prefix;
    const Group absent = {{}};
    Result result;
    // A fully crossed menu occupies its entire along-edge span. A base
    // rectangle can cross at most floor((Max+Gap)/(Min+Gap)) such menus.
    static constexpr int K=(Max+Gap)/(Min+Gap);
    std::vector<Band> bands;

    const Group& options(int id) const {
        return id<0 ? absent : menus[id].options;
    }

    int preceding(int left) const {return std::max(0,left-Gap);}

    // A span that starts and ends strictly inside this transition lies
    // entirely over the new rectangle. Its clearance depends on height alone.
    Rect best(int i, int h) const {
        Rect answer{};
        for (Rect r : menus[i].options)
            if (r.y >= h+Gap && r.area()>answer.area()) answer=r;
        return answer;
    }
    const Band& lookup(int first,int last) const {
        check(last>=first && last-first<=K,"interior menu count");
        return bands[last==first ? 0 : K*first+(last-first)];
    }

    void skip(int r) {
        auto& from=prefix[r-1];
        auto& to=prefix[r];
        const auto& choices=options(to.active);
        for (int i=0; i<int(from.dp.size()); ++i)
            for (int j=0; j<int(to.dp.size()); ++j) {
                if (from.active==to.active && i!=j) continue;
                Area score=from.dp[i].value;
                if (from.seen<to.seen) score+=choices[j].area();
                if (score>to.dp[j].value) to.dp[j]={score,-1,i,0};
            }
    }

    void extend(int l,int r,int h) {
        ++result.intervals;
        auto& from=prefix[preceding(l)];
        auto& to=prefix[r];
        const Group& old=options(from.active);
        const Group& now=options(to.active);
        bool shared=(from.active>=0 && from.active==to.active);
        int end=to.seen-(to.active>=0);
        const auto& middle=lookup(from.seen,shared ? from.seen : end);
        int w=r-l;
        for (int i=0; i<int(old.size()); ++i) {
            int v=std::min(h,ceiling(old[i],l,r));
            if (v<Min) continue;
            Area score=from.dp[i].value;
            if (shared) {
                if (score+Area(r-l)*v>to.dp[i].value)
                    to.dp[i]={score+Area(r-l)*v,l,i,v};
                continue;
            }
            for (int j=0; j<int(now.size()); ++j) {
                int cap=std::min(v,ceiling(now[j],l,r));
                if (cap<Min) continue;
                Area head=score+now[j].area();
                auto& target=to.dp[j];
                if (head+Area(w)*cap+middle.extra[Min]<=target.value) continue;
                int y=middle.optimize(w,cap);
                Area value=head+Area(w)*y+middle.extra[y];
                if (value>target.value) target={value,l,i,y};
            }
        }
    }

    void trace(int r,int j) {
        for (;;) {
            const auto& q=prefix[r];
            const auto& step=q.dp[j];
            int p=step.left<0 ? r-1 : preceding(step.left);
            int first=p<0 ? 0 : prefix[p].seen;
            int last=q.seen;
            if (q.active>=first) {
                Rect option=options(q.active)[j];
                if (option.width()) result.fill.push_back(option);
                --last;
            }
            if (step.left>=0) {
                result.fill.push_back({step.left,0,r,step.height});
                for (int k=first;k<last;++k) {
                    Rect option=best(k,step.height);
                    if (option.width()) result.fill.push_back(option);
                }
            } else check(first==last,"menu skipped");
            if (r==0) break;
            r=p;
            j=step.prior;
        }
        std::sort(result.fill.begin(),result.fill.end());
        check(total(result.fill)==result.score,"edge traceback");
    }
public:
    Row(int w, const Group& fixed, const std::vector<Menu>& input):
        width(w),menus(input),limits(profile(w,fixed)),prefix(w+1) {
        int last=-Gap;
        for (const Menu& item : menus) {
            check(item.a>=last+Gap && item.b<=w && item.b-item.a>=Min &&
                item.b-item.a<=Max && !item.options.empty(),"invalid neighbor span");
            check(item.options.front()==Rect{},"missing removal option");
            for (size_t j=1; j<item.options.size(); ++j) {
                Rect r=item.options[j];
                check(r.x==item.a && r.u==item.b && r.y>=0 &&
                    r.height()>=Min && r.height()<=Max,"invalid alternative");
                for (Rect v : fixed) check(!intersects(r,v),"alternative meets fixed metal");
            }
            last=item.b;
        }
    }

    Result solve(const Group& incumbent, int stride) {
        check(stride>=1 && bands.empty(),"invalid stride or repeated solve");
        bands.resize(1+K*menus.size());
        for(int i=0;i<int(menus.size());++i) {
            for(int n=1;n<=K && i+n<=int(menus.size());++n) {
                if(menus[i+n-1].b-menus[i].a>Max) break;
                bands[K*i+n].prepare(menus,i,i+n);
            }
        }
        // Always retain the old edge endpoints in a sparse search.
        std::vector<bool> starts(width+1), ends(width+1);
        for (int a=0; a<=width; a+=stride) starts[a]=ends[a]=true;
        ends[width]=true;
        for (auto r:incumbent) {
            starts.at(r.x)=true;
            ends.at(r.u)=true;
        }
        int first=0;
        for (int r=0; r<=width; ++r) {
            // An earlier rectangle can only constrain a menu with
            // a < r+Gap. A future one can only constrain b > r.
            while (first<int(menus.size()) && menus[first].a<r+Gap) ++first;
            auto& here=prefix[r];
            here.seen=first;
            if (first && menus[first-1].b>r) here.active=first-1;
            const Group& rows=options(here.active);
            here.dp.resize(rows.size());
            if (!r) {
                for (int i=0;i<int(rows.size());++i)
                    here.dp[i]={rows[i].area(),-1,-1,0};
                continue;
            }
            skip(r);
            if (!ends[r]) continue;
            int cap=Max;
            for (int l=r-1;l>=std::max(0,r-Max);--l) {
                cap=std::min(cap,limits[l]);
                if (cap<Min) break;
                if (r-l>=Min && starts[l]) extend(l,r,cap);
            }
        }
        auto& tail=prefix.back();
        check(tail.active<0 && tail.seen==int(menus.size()),"incomplete sweep");
        result.score=tail.dp.at(0).value;
        trace(width,0);
        return result;
    }
};
} // namespace packing::edge
