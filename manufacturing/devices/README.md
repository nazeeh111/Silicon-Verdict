# What agrees with the mask layout?

**Hold for integration.** All eleven original macros match the paired device schematics in hierarchical mode. KLayout rejects all 22 intentionally damaged schematics. The original SV1 flat port check fails. The [broader design-rule check](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49021761500) reports four minimum global density violations on SV1. These checks establish no operating speed or foundry approval. The separate four-tile `phase_four` fanout violation remains disqualifying.

## Verification boundary

The original Netgen comparison checks the top-level connections with the cells treated as black boxes. The [device experiment](protocol.md) uses KLayout 0.30.14 and the [unmodified IHP SG13CMOS5L deck](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.tech/klayout/tech/lvs). The schematic side comes from the powered routed Verilog and the foundry library. The layout side comes from the **original GDS bytes**. The gate graph, original GDS, netlist aliases and all non-supply terminals are tied to the public build records. Supply connections are checked against the powered netlist. Seven sinkless SV1 clock-buffer outputs are assigned distinct floating nets.

The [initial use of simulation-model X calls](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49018125822) produced no comparable schematic devices. Two subsequent collection failures concerned [report paths](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49018544762) and [database access](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49018704412). Neither a parser failure nor an empty comparison counts as detection. The final schematic uses the PDK's CDL primitives. The builder checks terminal order, model name, connectivity, width, length, multiplicity and finger count where present against the simulation library in **all 84 cell definitions**. This checks two views of the same library and cannot detect every common library error.

| Original | Nonempty cell instances | Device calls by placement | Hierarchical comparison | Mutations rejected |
|---|---:|---:|---|---:|
| [SV1](suite/sv1/) | 4,029 | 33,250 | match | 2 |
| [Counter](suite/counter_two/) | 4,104 | 33,208 | match | 2 |
| [Dual](suite/dual/) | 3,922 | 32,138 | match | 2 |
| [Toggle area](suite/toggle_area/) | 4,000 | 31,028 | match | 2 |
| [Toggle delay](suite/toggle_delay/) | 4,196 | 34,304 | match | 2 |
| [Competition rehearsal](suite/practice/) | 3,909 | 30,698 | match | 2 |
| [Plain](suite/plain/) | 4,034 | 30,562 | match | 2 |
| [Ring](suite/ring/) | 4,007 | 30,972 | match | 2 |
| [Phase two](suite/phase_two/) | 3,943 | 31,604 | match | 2 |
| [Phase four area](suite/phase_four_area/) | 9,203 | 42,092 | match | 2 |
| [Phase four excluded](suite/phase_four/) | 9,460 | 45,440 | match | 2 |

Each row has 45 matched macro pins. The [original SV1 check](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49018866436) and its [rerun in the full set](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49019576916) agree byte for byte. SV1 contains 5,147 placements including 1,118 cells with no internal devices. The hierarchical comparison matches 290 device pairs once per distinct cell definition. Weighting each definition by its placements gives 16,625 nMOS and 16,625 pMOS calls. The total across the eleven layouts is 375,296 calls including 28 antenna diodes. This is a workload count across related designs. Instances, definitions, simplified device pairs and independent samples have different meanings.

Two separate controls in each layout ground a flop D input and change the width of MN0 in the used a21oi_1 definition from 740 to 370 nm. The connectivity control fails at the macro. The device control fails in the modified gate. Each reference must match all reported circuit, subcircuit, device, net and pin pairs. Every comparison requires nonempty extraction and an explicit outcome with missing-port checks enabled.

## Why the original flat check failed

The [first flat job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49019582647) failed and the [controlled repeat](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49020099925) reproduced the [same result](flat/sv1/flat.json). The database lists a matching circuit and 16 nets with warnings. Its layout side has 3,818 pins and no expected top names, versus 45 on the schematic. The deck's final missing-port verdict is failure.

In a **diagnostic copy only**, [labels.py](labels.py) removes precisely 210 child layer 8/25 TEXT elements. The proof replays the byte spans of every retained record including all polygons and all 45 top labels. The [copy](flat/sv1/labels.json) has a different digest. It passes flat comparison with 32,788 simplified device pairs, 17,305 nets and 45 pins. Both fault controls fail. This isolates the effect of child text on the flat reader. It confers no waiver on the original. Only the diagnostic receipts are public here. The modified stream cannot enter a review package.

## Replay

From the repository root, the first two commands need no network, GDS viewer or PDK installation. The third also verifies public evidence branches and reconstructs every comparison schematic with the pinned CDL and SPICE library views.

```sh
python3 -m manufacturing.devices.audit
python3 -m unittest manufacturing.devices.test_devices -v
python3 -m manufacturing.devices.audit --fetch --rebuild
```

With the complete offline Git bundle and the two original PDK files already cached, use `--raw --rebuild` in place of `--fetch --rebuild`. To re-extract devices, run [devices.yml](../../.github/workflows/devices.yml) in a fresh Linux checkout with design `all` and mode `deep`. It compares each regenerated JSON file against its immutable receipt. Use another fresh checkout with `sv1` and `labels` to reproduce the flat diagnosis. Mode `flat` by itself is expected to fail on original SV1. The [design-rule protocol](drc-plan.md) is a separate test. Recheck fill, ports, extraction, timing, power and physical rules on the final integrated die.

The executable [audit](audit.py) pins the [first run](sv1/manifest.json), [eleven-layout set](suite/manifest.json) and [flat diagnosis](flat/manifest.json). The pin includes the run, original source revision, archive commit and SHA-256 of each inventory of files. The [KLayout LVS overview](https://www.klayout.de/doc/manual/lvs_overview.html) explains extraction and netlist comparison.
