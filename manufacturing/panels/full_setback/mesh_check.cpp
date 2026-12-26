#include "mesh.hpp"
using namespace packing;
int main()try{
    int count=0;
    std::cin>>count;
    for(int i=0;i<count;++i){
        Tile t=read_tile(std::cin);
        auto menu=[](){
            int n=-1;
            std::cin>>n;
            check(0<=n && n<=40,"bad cut count");
            mesh::Menu cuts(n);
            for(auto& x:cuts)std::cin>>x;
            check(bool(std::cin),"missing cut");
            return cuts;
        };
        auto x=menu(),y=menu();
        auto blocks=free_rectangles(t.room,t.wires);
        auto out=mesh::Layout(t.room,blocks,x,y).solve();
        std::cout<<out.size()<<" "<<total(out)<<"\n";
        write_group(out);
    }
    std::string extra;
    check(!(std::cin>>extra),"extra data");
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 2;}
