# Four routed macros from one-pin interventions

[Frozen sources and forecasts](https://github.com/nazeeh111/Silicon-Verdict/tree/8237c225f569829574acbfa7ed7f58bb2b344462/asic/carrytile/early) · [Netlists](maps/) · [First-build receipts](artifacts.json) · [Rebuild the package](export.py)

Both lane orders use the same arithmetic buffer at stage 112. The bypass changes from a direct connection at 112 to one at 108. The map changes exactly one gate input in each order. After routing the signal wire length changes by **+7,466 µm for Direct first** and **+2,289 µm for Neural first**. Those changes include a fresh implementation of the rest of the design.

| First adder | Bypass stage | Cells | Area (µm²) | Signal wire (µm) | Placement density | Setup (ns) | Hold (ns) | Public job |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| [Direct](records/carrytile-b112/delivery.json) | 112 | 1,891 | 25,485.1 | 59,188 | 82.00 → 82.39% | 35.137 | 0.1205 | [52498978118](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52498978118) |
| [Neural](records/carryfliptile-b112/delivery.json) | 112 | 1,881 | 26,287.0 | 67,034 | 82.00 → 86.33% | 34.585 | 0.1286 | [52498988651](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52498988651) |
| [Direct](records/carrytile-b108/delivery.json) | 108 | 1,904 | 26,506.6 | 66,654 | 82.00 → 83.58% | 34.289 | 0.1219 | [52498997529](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52498997529) |
| [Neural](records/carryfliptile-b108/delivery.json) | 108 | 1,889 | 26,345.1 | 69,323 | 82.00 → 87.41% | 34.116 | 0.1346 | [52499010030](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52499010030) |

Area and cell count are the final standard-cell metrics. Density is the initial and final reported placement target. Setup and hold are the worst macro slacks at a 125 ns clock. They include the reference instrumentation. Neither is the clearance predicted in the [study plan](plan.md).

## Evidence boundary

All four first jobs completed. Each isolated macro passed ten Tiny Tapeout prechecks. Netgen reported a unique comparison with black-box cells. The build receipts retain the warning codes DRT-0349, PDN-1051. The gate regressions ran 2,906 trials, 227,896 checks and 18 guards per layout. The independent logic check compares all 142 next-state bits and 24 output bits. A deliberate change by one delay stage passes a Boolean comparison and fails the connectivity test in every case.

The [clean Linux logic run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52498054679) regenerated the four standalone maps. The first Yosys comment line names a different compiler path on the two hosts. [The Linux receipt](linux.json) retains the full-file digests. Removing that one line for comparison leaves identical Verilog bytes. The original files remain intact.

The 132 selected files occupy 4,901,920 bytes in four compressed archives. These include the original GDS, OASIS, LEF, routed netlist, powered netlist, SPICE, nominal SPEF, corner SDF, clock constraints, process identities, placement data, prechecks and test results. The archive reader checks the exact membership and all lengths before building a review folder.

## Reproduce one package

Run these commands from the project root. Choose a fresh output directory. The export includes the original Tiny Tapeout submission members, sources, tests, evidence and a checksum file.

```sh
python3 -B -m asic.carrytile.early.hosts
python3 -B -m asic.carrytile.early.delivery --full
python3 -B -m asic.carrytile.early.export carrytile-b108 --out build/review-b108
(cd build/review-b108 && shasum -a 256 -c SHA256SUMS)
python3 -B -m unittest -v asic.carrytile.early.test_export
```

**HOLD.** All four are alternative, unfilled one-tile layouts. The interface, status and top name are shared. An operator needs independent layout identification. These files provide no integrated carrier check, calibrated pulse transfer, device data, spending permission or fabrication approval.
