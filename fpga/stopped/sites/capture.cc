// Drive a digital instrumented image. Record bytes in numerical address order,
// then the two echo bytes. All stimuli are prefixed by a separate state load.
#include "Vsv_stopped.h"
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>

static constexpr unsigned count = 65536;
static constexpr unsigned width = 10;
static constexpr unsigned tests = 43; // no intervention, 41 shared outputs, isolated output
int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    Vsv_stopped top;
    top.BTN_N = 1;
    top.RX = 1;
    top.CLK = 0;
    top.BURST = 0;
    top.preset = 0;
    top.site = 0;
    top.operand = 0;
    top.prior = 0;
    top.eval();
    std::array<uint8_t, width> bytes{};
    for (unsigned f = 0; f < tests; ++f) {
        std::string file = "responses-" + std::to_string(f) + ".bin";
        FILE* out = std::fopen(file.c_str(), "wbx");
        if (out == nullptr) return 3;
        for (unsigned i = 0; i < count; ++i) {
            // Load every observed state and controller input without a fault.
            top.BURST = 0;
            top.CLK = 0;
            top.site = 0;
            top.preset = 1;
            top.operand = i & 255;
            top.prior = i >> 8;
            top.eval();
            top.BURST = 1;
            top.CLK = 1;
            top.eval();
            if (top.data_word != uint64_t(i >> 8) * UINT64_C(0x0101010101010101) ||
                top.direct_byte != (i >> 8) || top.inverse_byte != (i >> 8)) return 4;
            // Change one primitive output for one capture. CLK stays low.
            top.BURST = 0;
            top.CLK = 0;
            top.preset = 0;
            top.site = f;
            top.eval();
            top.BURST = 1;
            top.eval();
            for (unsigned k = 0; k < 8; ++k)
                bytes[k] = static_cast<uint8_t>(top.data_word >> (8*k));
            bytes[8] = top.direct_byte;
            bytes[9] = top.inverse_byte;
            if (f == 0) {
                unsigned correct = (21*(i & 255) + 25*(i >> 8)) & 255;
                for (unsigned k = 0; k < 8; ++k) if (bytes[k] != correct) return 5;
                if (bytes[8] != (i & 255) || bytes[9] != (255 - (i & 255))) return 6;
            }
            if (std::fwrite(bytes.data(), 1, width, out) != width) return 7;
        }
        if (std::fclose(out)) return 8;
        std::printf("COMPLETE %u %u\n", f, width * count);
        std::fflush(stdout);
    }
    top.final();
    return 0;
}
