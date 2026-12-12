# What could fail first on SV1?

[Inspect the paths](https://nazeeh111.github.io/Silicon-Verdict/paths/) · [Frozen timing inputs](results/forecast.json) · [Directed vectors](results/transitions.json) · [All reported corners](results/routed.json)

**Manufacturing hold.** Nothing here authorizes submission, spending or a device test. The timing numbers describe software models of the first Tiny Tapeout build. The prediction uses the original clock counter and two-edge interface. A different monitor, hardening result, macro or clocking mode requires its own forecast.

## Reproduce with the evidence trees

The manifest of each engineering run pins every retained file. These are public data-only branches. [The input implementation](https://github.com/nazeeh111/Silicon-Verdict/tree/2c162310f78ade9ed62de24ebaae37e77a7d4113), [second build](https://github.com/nazeeh111/Silicon-Verdict/tree/68c0542adbcc5a450328fe9f2be20adf796886a1) and [raw timing paths](https://github.com/nazeeh111/Silicon-Verdict/tree/7e8b9225d36240f16f33d6a6e1e8824fbff07caf) can be inspected without running anything. Clone this project and use Python 3.12 or later with KLayout 0.30.14 and the [pinned EDA tools](../scripts/ci-toolchain.sh).

```sh
python3 characterization/receipts.py --fetch
python3 characterization/library.py --fetch
python3 characterization/shuttle.py
python3 characterization/stream_audit.py
python3 characterization/state_proof.py
python3 characterization/shuttle_sim.py --exhaustive
python3 characterization/transitions.py
python3 characterization/check_vectors.py
python3 characterization/forecast.py
python3 characterization/portability.py
python3 characterization/test_routed.py
python3 characterization/atlas.py --check
```

These commands use the exact archived solver inputs and report any changes. They do not need the original remote job to retain its temporary artifacts. To compute fresh static paths, follow [the timing workflow](../.github/workflows/timing.yml) using [OpenSTA](https://github.com/The-OpenROAD-Project/OpenSTA/tree/e58fa374ef29a4abe9ac9f4f297631fa100abf5b) and [CUDD](https://github.com/cuddorg/cudd/tree/f54f533303640afd5dbe47a05ebeabb3066f2a25). The Linux build compiles pinned sources and uses one process per corner. Run `python3 characterization/opensta.py --layout shuttle --sta build/timing-tools/bin/sta` for just the shuttle run. See [the successful independent timing and gate run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48939392864) and [a separate clean replay of the witnesses](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48941881075). All are project-operated checks.

## Scope of the engineering evidence

* The [original official workflow](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48936182704) used LibreLane 3.1.0rc1 and [IHP SG13CMOS5L](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/e73adb4045731ddec21634146d536380057f6a26). Its die rectangle is 202.08 × 313.74 µm. Routing reports 131,002 µm of wire. Magic DRC and Netgen LVS report zero errors. The separate Tiny Tapeout KLayout precheck succeeded. In-flow KLayout DRC and XOR were disabled. No claim of final integrated foundry signoff follows.
* The [readback](results/streams.json) compares labels, cell names, placement transforms and polygon XOR for each of 49 cells on 17 layers. All 833 cell-layer comparisons are empty differences. This verifies geometric interchange between the distributed GDS and OASIS files. Their common origin makes systematic errors possible.
* The [transition proof](results/state.json) cuts the 392 known D flip-flops into present state and next state. SAT checks every current state and every assignment of 19 inputs against a separate arithmetic, multiplexer and control specification, including all 24 output bits. It verifies that each ideal local clock agrees with the input clock and every asynchronous clear remains inactive. Inverted capture data, inverted clock and asserted clear each produce a counterexample. This establishes a Boolean one-step relation under the named state correspondence. The electrical behavior of a flip-flop is assumed. Zero-delay simulation of the uncut routed netlist with the PDK models additionally passed 65,556 trials and 3,605,580 byte checks.
* The critical path model uses nominal extracted SPEF for three Liberty corners with propagated clocks, 20 ns period, 250 ps uncertainty and the original early/late derates of 0.95 and 1.05. All 392 D endpoints have both max and min checks. The seven unannotated outputs are load-only CTS buffers `clkload0/X` through `clkload6/X` without output connections. No partially annotated driver was reported. Timing closure at the nominal period does not validate a much shorter burst, analog edge quality, pulse delivery to the die or its use outside characterized operating conditions.

## A common control can dominate

The predicted requirement for an endpoint is the clock period minus setup slack. Compare the slowest register path in each lane with the maximum over the counter, launch and control registers, echo and two XOR references. Input/output paths are reported separately because setup commands and readback use a slow interface. Always log physical clock delivery independently. The static screen checks the actual routing of each copy.

| Corner | Slowest control, ps | Minimum register hold slack, ps | Pulse slack at 20 ns, ps | Lanes at or below the control |
|---|---:|---:|---:|---|
| Fast | 1,835.472 | 86.111 | 9,898.574 | 10, 11, 13 |
| Typical | 2,645.939 | 270.710 | 9,838.655 | 10, 11, 13 |
| Slow | 4,083.727 | 604.621 | 9,737.736 | 10, 11, 13 |

The counter sets the limit at all three corners. For this particular GDS, the [reducer](../bench/reduce.py) censors lanes 10, 11 and 13 even if a forecast omits their flags. The [learner](../bench/study.py) rejects incomplete banks. This leaves **no eligible replicated FIR comparison** under the original screen. The arithmetic lanes still require valid hardware, margins, recorded waveforms and duplicate agreement. A changing result across placement copies cannot establish the causal effect of a source method.

The nominal forecast is frozen as engineering data at [8a29864](https://github.com/nazeeh111/Silicon-Verdict/commit/8a298645bab7bc3dedcae2fb7f520ed593e830e1). Critical logic depth includes inserted delay cells. Wire fraction uses the sum of net increments from launch Q to capture D divided by the total launch-clock-pin to capture-D delay, including clock-to-Q. Peak fanout counts receiving pins on the selected data path. Skew is capture minus launch clock arrival before reclaiming common path pessimism. The frozen file cannot pass the physical reader directly. When approved lab conditions and the same manufacturing artifact exist, prepare local plans using the 33 vectors in the published order and run

```sh
python3 characterization/forecast.py --plan APPROVED_PLAN.json --run-id UNIQUE_ID --out NEW_FORECAST.json
```

Repeat the plan flag for more conditions. Review and timestamp the new file before acquisition. The command produces a new file and never authorizes testing. Keep device-specific data local. Any other operating protocol is a new study.

## What the selected vectors cover

The [selection rule](transition-protocol.md) was [committed before vector selection](https://github.com/nazeeh111/Silicon-Verdict/commit/df3098865c9dca8babce2015281ed7058fa131e8) after static results were available. For each lane there are 65,536 starting words and 16 possible input-bit flips. Each observed output bit is counted individually. A three-valued propagation check requires a unique changing input along each gate and certifiably constant side inputs. The result counts logic transitions, without asserting hazard-free physical signals.

| Bank | Changed output bits | Traced along one path | Unresolved |
|---|---:|---:|---:|
| Add, six lanes | 11,016,192 | 10,429,440 | 586,752 |
| FIR, six lanes | 15,753,216 | 10,972,856 | 4,780,360 |

Taking per-lane maxima of both ends of the tabulated SDF delay range yields 96 path records including controls. The union reduces to **33 distinct vector pairs**. The [independent PDK simulation](results/witness-check.json) checks both settled logic states for 738 switching pin instances and 354 stable side pins, 1,056 bus bytes and 528 intermediate register bytes. Command 6 and broadcast stay asserted through both pulses. The testbench reads intermediate registers hierarchically and rejects a temporary address change even if the original address is restored before capture. It cannot exclude a brief glitch between those states. Conditional SDF arcs are enclosed together. The scores omit timing effects outside the tables and are not marginals or confidence intervals.

During the nominal pulse pair the counter changes from 6 to 7, so the increment logic should change its output from 7 to 8. Its typical single-transition score spans 1,667–1,881 ps. That is shorter than its static worst path. The directed calculation uses a different timing model and workload. Neither this score nor a correct modulo-256 readback waives the control veto.

## What changed when the tools or wiring changed?

The [Linux rebuild](https://github.com/nazeeh111/Silicon-Verdict/tree/06d1879aa100acea5907a02d7a57f8a81b90ac6f) agreed on every default-script timing row. Of the 336 fast-script rows, 330 changed. Across two scripts and eight tasks at typical pin load, 21 of 728 pairs reversed, four tied and ten reversed by over 1% on both hosts. None of the eight best choices changed. These are within-frame comparisons of two software builds. [Replaying the original circuits](replay_logic.py) proved all 112 again, reproduced the 672 original timing rows and preserved the geometry of both experimental placements in a [clean Linux build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48938235620).

Within each three-circuit block of the experimental placements, OpenSTA changed two of twelve typical orderings across the placement swap. The approximate RC evaluator disagreed with OpenSTA on one of twelve comparisons in each layout. Both experimental layouts have negative full-interface hold slack under the exploratory I/O assumptions. The swapped layout also has 18 slow-corner limit violations. Keep these studies outside the manufacturing gate. Five of twelve comparisons differed between the paired placement and the shuttle design, where the mapper, clock tree, hold fixing and constraints also change. None of these differences is an observation of process variation.
