# How much of the path from the clock pin can we check?

The two-pulse experiment drives an ideal voltage ramp at a macro clock terminal. The availability of that stimulus through the pads, selection logic and shared wiring is unknown. The existing screen and wide-pulse estimates are disclosed. The first close-pulse simulations are running. The TT27a carrier location, mux implementation, chip traces and integration timing are unknown. No board has been designated.

## Proxy

Use the public [TT0004 final release](https://github.com/TinyTapeout/tinytapeout-ihp-0p4-foundry-submission/tree/66fb0eb377f4e565a6f7b275ad748bc21783f57a/release/v.1.0.0), produced from [this source](https://github.com/TinyTapeout/tinytapeout-ihp-0p4/tree/e5834cb4dccc7cd4eee6e99d8a19492347f565a7). Verify the top netlists, final OASIS, PDK and multiplexer revisions. This was a 3.6 × 5 mm SG13CMOS5L design. The process name matches but the PDK snapshot is older. The similarly named [26a](https://github.com/TinyTapeout/tinytapeout-ihp-26a-foundry-submission/blob/62bee3844998ab1ab91b00478cb2413126e1a802/doc/Specification.md) and [26b](https://github.com/TinyTapeout/tinytapeout-ihp-26b-foundry-submission/blob/7051f47c67e9f31c6e9412aa0c93537aace6b71d/doc/Specification.md) releases identify SG13G2. Do not substitute those carriers.

Confirm the physical clock input against the [test harness](https://github.com/TinyTapeout/tinytapeout-ihp-0p4/blob/e5834cb4dccc7cd4eee6e99d8a19492347f565a7/verilog/dv/mux/test_mux_tb.v). It labels pad 49 as clock. The controller feeds a pair of spines. The multiplexer gates the selected input. Inventory the actual hierarchy and available pin labels. Check how far the digital connection can be followed through the released geometry. Account for forks and inactive loads. Report omissions such as missing parasitics, floating nodes, gate timing models, pulse distortion and inaccessible boundaries.

The goal is an independent feasibility diagnostic. A number from this carrier cannot authorize a waveform, compute a capacity for the March 2027 run, approve a new design or replace timing analysis on an actual integrated release.
