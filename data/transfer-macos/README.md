# Cross-host SV2 replay

The public Linux test was already scored when this repeat was run. The [macOS commitment](https://github.com/nazeeh111/Silicon-Verdict/commit/15586b04c6ec26037e32554547c2c6c8771e385b) fixes the locally compiled iCE40 netlists and the same 168 predictions before running the router on this host. Each raw Yosys JSON digest differed across hosts. All recorded features other than those netlist hashes were identical. All methods, predicted ratios and choices were identical.

Run `python3 scripts/transfer_hosts.py` from the root. This recomputes the macOS scores and [pair comparison](contrast.json). Rerouting all 168 implementations at the three matched seeds on arm64 macOS changed 82 of 504 individual period estimates and 35 of 168 medians. Among the 504 within-task pairs, four tied on one or both hosts. **Fourteen of the remaining 500 switched order.** The fastest design changed on one task, FIR 19,31, from Prefix on Linux to Ripple on macOS. This is a descriptive cross-host contrast. It does not isolate the cause or constitute a second prospective test.

Mean regret for direct, refitted and guarded selection was respectively 5.02%, 4.15% and 4.68%. For both fitted selectors the task-resampled intervals for the difference from direct still include zero. Keep the Linux report primary.
