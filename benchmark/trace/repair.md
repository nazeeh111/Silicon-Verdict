# When the buffer allowance changed

The [five excluded runs](development.md) contain 56 FPGA cases and 112 attempted ASIC orientations. An additional recheck in [repair.py](repair.py) binds the raw indices and program hashes for every attempted route, including those with no result. The comparison checks every recorded field of a successful observation, including the routed Verilog and date-normalized SPEF hashes. Runtimes and messages are excluded. The full transfer reader independently recalculates the accepted observations from the fresh reports.

| Task | Earlier archive | Paired successful ASIC results | RSZ-0060 failures |
|---|---|---:|---:|
| add-16 | [50524560409](https://github.com/nazeeh111/Silicon-Verdict/tree/85e58cfcc4d12818585950b7bdb95cc248e547ad) | 20 | 0 |
| add-40 | [50525091288](https://github.com/nazeeh111/Silicon-Verdict/tree/3935ec65699bb1be338ae1f17bb41203d7e01c04) | 22 | 0 |
| add-72 | [50524592134](https://github.com/nazeeh111/Silicon-Verdict/tree/8bd2cdebcbe2379ce78a13923e98674c6671754c) | 4 | 20 |
| cin-32 | [50524573838](https://github.com/nazeeh111/Silicon-Verdict/tree/f882cfee32e8ba9dec2aebd9262f93d2c81737a3) | 22 | 0 |
| cin-64 | [50525077826](https://github.com/nazeeh111/Silicon-Verdict/tree/0e11ce1a4ec757956e267b1d3ca4b44a0536ca80) | 6 | 18 |

All 74 previously completed ASIC results and all 56 FPGA records agreed exactly after changing the cap. The 38 interrupted cases completed. Completion means reports were produced. Eligibility still depends on separate checks of timing, electrical limits, routing, antennas and extraction. A successful retry cannot turn a missing first result into an observation of the original setup.
