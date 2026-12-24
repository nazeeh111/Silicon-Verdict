#include "space.hpp"
using namespace packing;
int main() try{
    const auto t=read_tile(std::cin);
    Group obstacles=t.wires;
    obstacles.insert(obstacles.end(),t.fill.begin(),t.fill.end());
    Group free=free_rectangles(t.room,obstacles);
    std::cout<<free.size()<<"\n";
    write_group(free);
} catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 2;}
