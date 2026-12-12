# Same experiment, two hosts

The [first Linux rerun](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48937604200) failed a byte comparison against the macOS routes. Its [15 original outputs](https://github.com/nazeeh111/Silicon-Verdict/tree/3fa24598ab17f6bb095eb36064d1e5e6e438da77) remain available, including the failure record. This directory contains the changed raw inputs and FPGA artifacts. Unchanged data are shared with the [pilot](../).

Run `python3 scripts/hosts.py` from the repository root. It reconstructs the Linux scores and checks all 15 hashes, including the unchanged parts of the design. To check the same hashes on a new Linux x86-64 build made by the pilot workflow, add `--build build`. The original macOS arm64 data remain the reference for SV1 and for fitting the SV2 model. Each board image has its own timing records and compiler fingerprint.

* Nine of 168 individual routing estimates differed and three of 56 medians moved. The median order of all 168 pairs was unchanged. These two denominators happen to have the same size.
* Direct versus Split on FIR 3,5 retained a 477 ps median difference. Split beat Direct at Linux seed 11 by 66 ps. It lost to Direct with every macOS seed. Select versus Split also lost stability. The full cross-host comparison is [machine readable](contrast.json).
* Both FPGA builds used 1,239 logic cells. Both reproduced the same 19 simulated UART replies. Their bitstreams differ. The nextpnr estimates were 43.34 MHz on macOS and 42.38 MHz on Linux with a 12 MHz constraint.
* The preliminary IHP synthesis records agree after excluding the compiler identifier and raw netlist hash. The [corner experiment](../../characterization/results/portability.json) separately tests remapping and parasitic sensitivity.

The hosts differ in architecture, binary builds and environment. These observations do not identify which difference caused a particular change. The Linux rerun happened after disclosure of the pilot outcomes. It is a reproducibility test.
