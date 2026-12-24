#include "diagonal.hpp"
#include "band.hpp"
using namespace packing;

int main() try {
    int n=0;
    std::cin>>n;
    check(n>0 && n<=10000,"case count");
    while(n--){
        auto t=read_tile(std::cin);
        check(t.fill.empty(),"unregistered obstacle");
        auto boxes=free_rectangles(t.room,t.wires);
        auto a=shelves(boxes), b=both_orders(boxes), pair=pairs(boxes);
        auto sequence=lane(t.room,boxes,{},1,Max+Min);
        std::cout<<boxes.size()<<" "<<a.value<<" "<<b.value<<" "<<b.size<<" "<<pair.value<<" "<<pair.size<<" "<<sequence.size()<<" "<<total(sequence)<<"\n";
        write_group(boxes);
        write_group(b.boxes());
        write_group(pair.boxes());
        write_group(sequence);
    }
    std::string extra;
    check(!(std::cin>>extra),"trailing input");
} catch (const std::exception& e) {std::cerr<<e.what()<<"\n";return 2;}
