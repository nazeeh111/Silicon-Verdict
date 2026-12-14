// SPDX-License-Identifier: Apache-2.0
// Integer cycle samples at the six top-level pins. No access to DUT internals.
#include "Vsv_icebreaker.h"
#include <array>
#include <cstdint>
#include <iostream>
#include <string>

constexpr unsigned period = 18000;
constexpr unsigned cycles = 35000;

static unsigned tick(Vsv_icebreaker &top, unsigned rx) {
    top.CLK = 0;
    top.RX = rx;
    top.eval();
    top.CLK = 1;
    top.eval();
    return rx * 8 + top.TX * 4 + top.LEDR_N * 2 + top.LEDG_N;
}

int main(int argc, char **argv) {
    VerilatedContext context;
    context.commandArgs(argc, argv);
    context.threads(1);
    Vsv_icebreaker top(&context);
    std::string request;
    unsigned width,phase,serial=0;
    while (std::cin >> width >> phase >> request) {
        if (request.size()!=16 || width<1780000 || width>1976000 || phase>=period) return 2;
        std::array<unsigned,8> bytes;
        for(unsigned j=0; j<bytes.size(); ++j)
            bytes[j]=std::stoul(request.substr(2*j,2),nullptr,16);
        top.BTN_N = 0;
        for (int j=0;j<20;++j) tick(top,1);
        top.BTN_N = 1;
        unsigned previous=0;
        for (int j=0;j<23;++j) previous=tick(top,1);
        if (previous!=15) return 3;
        std::cout<<serial++<<" "<<width<<" "<<phase;
        for(unsigned i=0; i<cycles; ++i) {
            const unsigned slot=(i*period+phase)/width;
            const unsigned index=slot/10, bit=slot%10;
            unsigned rx=1;
            if (index<8) {
                if (bit==0) rx=0;
                else if (bit<9) rx=(bytes[index]>>(bit-1))&1;
            }
            const auto levels=tick(top,rx);
            if (levels!=previous) std::cout<<" "<<(16*i+levels);
            previous=levels;
        }
        std::cout<<"\n";
        if (previous!=14) return 4;
    }
    if (serial==0 || !std::cin.eof()) return 5;
    top.final();
    std::cout<<"END "<<serial<<"\n";
}
