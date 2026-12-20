// Enumerate a necessary condition for three one-edge captures. No HDL tools.
#include <array>
#include <cstdint>
#include <iostream>
#include <stdexcept>

int main(){
    std::array<std::array<int,6>,256> changes{};
    for(int b=0;b<256;++b){
        int a=-1;
        for(int x=0;x<256;++x){
            if(((21*x+25*b)&255)==(b^255)){
                if(a!=-1)throw std::logic_error("two operands");
                a=x;
            }
        }
        if(a<0)throw std::logic_error("missing operand");
        int shift_left=(((b<<1)&255)|(1-(b>>7)));
        int shift_right=((b>>1)|((1-(b&1))<<7));
        changes[b]={a^b,a,shift_left^b,shift_right^b,255,(255-a)^b};
    }
    std::array<uint64_t,9> histogram{},viable{};
    for(int i=0;i<256;++i){
        for(int j=i;j<256;++j){
            for(int k=j;k<256;++k){
                unsigned reserved=0;
                unsigned seen=0,twice=0;
                bool triple=false;
                for(int bit=0;bit<8;++bit){
                    auto code=[&](int x,int y,int z){
                        return 1u << (((x>>bit)&1) + 2*((y>>bit)&1) + 4*((z>>bit)&1));
                    };
                    for(int m=0;m<6;++m){
                        reserved|=code(changes[i][m],changes[j][m],changes[k][m]);
                    }
                    unsigned val=code(i,j,k);
                    if(twice&val)triple=true;
                    twice|=seen&val;
                    seen|=val;
                }
                int used=0;
                for(unsigned v=reserved;v;v>>=1)used+=v&1;
                ++histogram[used];
                if(!triple){
                    ++viable[used];
                    if(used<=4 && viable[used]<=3){
                        std::cout<<"example "<<i<<" "<<j<<" "<<k<<" "<<reserved<<"\n";
                    }
                }
            }
        }
    }
    for(int n=0;n<=8;++n)
        std::cout<<n<<" "<<histogram[n]<<" "<<viable[n]<<"\n";
}
