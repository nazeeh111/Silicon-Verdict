#include "axis.hpp"
#include <string>

int main(int argc,char** argv)try{
    using namespace packing;
    check(argc==2,"expected x or y");
    std::string mode(argv[1]);
    check(mode=="x" || mode=="y","invalid axis");
    while(std::cin>>std::ws && std::cin.peek()!=EOF){
        auto t=read_tile(std::cin);
        Group v=faces::solve(t,mode=="y");
        std::cout<<"final "<<v.size()<<" "<<total(v)*Pitch*Pitch<<"\n";
        // Keep the input order so the independent checker can identify each island.
        write_group(v);
    }
    return 0;
}catch(const std::exception& e){
    std::cerr<<e.what()<<"\n";
    return 2;
}
