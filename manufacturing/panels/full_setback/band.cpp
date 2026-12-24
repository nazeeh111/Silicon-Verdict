#include "band.hpp"

int main(int argc,char** argv)try{
    using namespace packing;
    check(argc==5,"direction depth step span");
    int dir=std::stoi(argv[1]),depth=std::stoi(argv[2]),step=std::stoi(argv[3]),span=std::stoi(argv[4]);
    check(dir>=0 && dir<=3 && step>=1 && step<=Max && depth>=0 && depth<=4*Max
          && span>=Min && span<=4*Max,"bad strip menu");
    Tile t=read_tile(std::cin);
    std::string extra;
    check(!(std::cin>>extra),"trailing input");
    int w=t.room.u+Gap,h=t.room.v+Gap;
    auto turn=[&](Rect r){return orient(r,dir,w,h);};
    Rect room=turn(t.room);
    Group rest,selected,fixed;
    int top=room.y;
    for(auto b:t.fill){
        Rect r=turn(b);
        if(r.y<=room.y+depth){selected.push_back(r);top=std::max(r.v,top);}
        else {rest.push_back(b);fixed.push_back(r);}
    }
    for(auto b:t.wires)fixed.push_back(turn(b));
    room.v=std::min(room.v,top+Max/5);
    auto free=free_rectangles(room,fixed);
    std::cerr<<"menu "<<dir<<" "<<depth*Pitch<<" "<<step*Pitch<<" "<<span*Pitch<<" templates "<<free.size()<<std::endl;
    auto chosen=lane(room,free,selected,step,span);
    std::cerr<<"selected "<<selected.size()<<" "<<total(selected)*25<<" solution "<<chosen.size()
      <<" "<<total(chosen)*25<<" delta "<<(total(chosen)-total(selected))*25<<"\n";
    for(auto r:chosen)rest.push_back(orient(r,dir,w,h,true));
    std::sort(rest.begin(),rest.end());
    std::cout<<"final "<<rest.size()<<" "<<total(rest)*25<<"\n";
    write_group(rest);
} catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 2;}
