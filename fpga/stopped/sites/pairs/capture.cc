// Verification-only. Two logical interventions on a single enabled burst edge.
#include "Vsv_stopped.h"
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>

using Sample = std::array<uint8_t, 10>;
static constexpr unsigned count = 65536;

[[noreturn]] static void fail(unsigned left, unsigned right, unsigned i, const char *why) {
    std::fprintf(stderr, "FAILED %u %u input %u: %s\n", left, right, i, why);
    std::exit(3);
}

static Sample observe(Vsv_stopped &top, unsigned left, unsigned right, unsigned i) {
    const unsigned a = i & 255;
    const unsigned q = i >> 8;
    const auto word = uint64_t(q) * UINT64_C(0x0101010101010101);
    top.CLK = 0;
    top.BURST = 0;
    top.site = 0;
    top.second_site = 0;
    top.preset = 1;
    top.operand = a;
    top.prior = q;
    top.eval();
    top.BURST = 1;
    top.CLK = 1;
    top.eval();

    auto check_state = [&]() {
        if (top.data_word != word || top.direct_byte != q || top.inverse_byte != q)
            fail(left, right, i, "preload or held value");
    };
    check_state();
    top.CLK = 0;
    top.BURST = 0;
    top.preset = 0;
    top.site = left;
    top.second_site = right;
    top.eval();
    // The flags are already set but neither clock has a rising edge.
    check_state();
    top.BURST = 1;
    top.eval();

    Sample out{};
    for (unsigned k = 0; k != 8; ++k)
        out[k] = static_cast<uint8_t>(top.data_word >> (8 * k));
    out[8] = top.direct_byte;
    out[9] = top.inverse_byte;
    if (left == 0 || left == 42) {
        const uint8_t correct = (21 * a + 25 * q) & 255;
        for (unsigned k = 0; k != 8; ++k)
            if (out[k] != (correct ^ unsigned(left == 42 && k == 0)))
                fail(left, right, i, "control arithmetic");
        if (out[8] != a || out[9] != 255 - a)
            fail(left, right, i, "control echoes");
    }
    return out;
}

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    Vsv_stopped top;
    top.BTN_N = 1;
    top.RX = 1;
    top.CLK = 0;
    top.BURST = 0;
    top.site = 0;
    top.second_site = 0;
    top.preset = 0;
    top.operand = 0;
    top.prior = 0;
    top.eval();

    FILE *raw = std::fopen("samples.bin", "wbx");
    FILE *control = std::fopen("second-disabled.bin", "wbx");
    if (!raw || !control) return 4;
    std::array<Sample, count> buffer;
    unsigned seq = 0;
    auto run = [&](unsigned left, unsigned right) {
        for (unsigned i = 0; i != count; ++i)
            buffer[i] = observe(top, left, right, i);
        static_assert(sizeof(buffer) == 655360, "no padding");
        if (std::fwrite(buffer.data(), 1, sizeof(buffer), raw) != sizeof(buffer))
            fail(left, right, count, "output");
        std::printf("COMPLETE %u %u %u %zu\n", seq++, left, right, sizeof(buffer));
        std::fflush(stdout);
    };
    for (unsigned j = 0; j <= 42; ++j) run(j, 0);
    for (unsigned j = 1; j <= 40; ++j)
        for (unsigned k = j + 1; k <= 41; ++k)
            run(j, k);
    if (std::fclose(raw) || seq != 863) return 5;
    // Repeat (1,2), suppressing the second intervention. Keep it separate
    // so the independent reader can detect the defect against case 43.
    for (unsigned i = 0; i != count; ++i)
        buffer[i] = observe(top, 1, 0, i);
    if (std::fwrite(buffer.data(), 1, sizeof(buffer), control) != sizeof(buffer) ||
        std::fclose(control)) return 6;
    std::puts("CONTROL 1 2 SECOND DISABLED 655360");
    top.final();
    return 0;
}
