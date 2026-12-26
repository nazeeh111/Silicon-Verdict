// SPDX-License-Identifier: Apache-2.0
// Text interface for the separate exhaustive small-domain reader.
#define SMALL_ORACLE
#include "row.hpp"

using namespace packing;
using namespace packing::edge;

int main() try {
    int width,n,k;
    while (std::cin>>width>>n>>k) {
        check(width>=1 && width<=128 && n>=0 && n<40 && k>=0 && k<16,"small case");
        Group fixed(n);
        for (auto& r:fixed) std::cin>>r.x>>r.y>>r.u>>r.v;
        std::vector<Menu> menus;
        for (int i=0;i<k;++i) {
            int a,b,count;
            std::cin>>a>>b>>count;
            check(count>=1 && count<=40,"small menu");
            Menu part{a,b,{{}}};
            for (int j=0;j<count;++j) {
                int y,v;
                std::cin>>y>>v;
                part.options.push_back({a,y,b,v});
            }
            menus.push_back(part);
        }
        check(std::cin.good(),"truncated row");
        auto solution=Row(width,fixed,menus).solve({},1);
        std::cout<<solution.score<<" "<<solution.fill.size();
        for (Rect r:solution.fill) std::cout<<" "<<r.x<<" "<<r.y<<" "<<r.u<<" "<<r.v;
        std::cout<<"\n";
    }
    return 0;
} catch (const std::exception& e) {std::cerr<<e.what()<<"\n";return 2;}
