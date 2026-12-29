# Six fixed-input macros after routing

[Frozen source and forecasts](https://github.com/nazeeh111/Silicon-Verdict/tree/1b1aaf870c92e76d649e983bea86c32f37c25acc/asic/carrytile/encoded/layout) · [Study plan](plan.md) · [Machine-readable forecast](forecast.json) · [Public run identities and digests](artifacts.json) · [Original file selections](records/) · [Interface paper](../../../../paper/retention/)

All six Tiny Tapeout **single-macro** jobs completed on their first attempt. The jobs produced layouts, extracted parasitics and simulation records. There is no fabricated circuit, measured frequency or fabrication approval. These are six alternatives for a one-tile boundary. They share a top name and cannot be substituted for an assembled shuttle.

**[Explore the six placements](https://nazeeh111.github.io/Silicon-Verdict/orders/)** · **[Read the prospective results](decisions.md)** The calibrated rule improved gap error against matched transfer, while pooling all four controls did better. Every numerical forecast chose the same whole design. The earlier 21-position mask gave 74.83% simultaneous visibility on the new zero-width target tables at typical. [Download all 1,188 scored classes](analysis/classes.csv).

**[Inspect the 27a process results](process-results.md).** The separate deck found density markers on all six issued layouts. Four of six detached fill candidates cleared those checks. The two remaining Metal2 failures and all 18 extracted networks are preserved.

**[Trace the timing differences](accounting.md).** Delay-cell contributions are large enough to change the sign of three of the six mean gaps in a sensitivity calculation. **[Both revised fill candidates](boundary.md)** cleared the separate process checks with reduced edge clearances. Their new extractions do not qualify the original timing estimates for use after fill.

## Geometry and timing checks

At the same requested initial placement density of 82%, the eight-bit designs ended with **more signal wire than the full-width designs in both orders**. The standard-cell area ordering was the opposite. The Direct-first full-width design required 83% as its minimum starting density. The placer raised its request. These numbers describe one run per cell of the experiment. They do not isolate the effect of an XOR gate.

| First adder | Low bits | Standard cells | Cell area (µm²) | Wire (µm) | Initial → last reported density | Setup (ns) | Hold (ns) | Build |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Direct | 0 | 1826 | 25933.2 | 61228 | 82 → 82.38% | 34.701 | 0.1303 | [52393330512](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52393330512) |
| Direct | 8 | 1904 | 26490.2 | 68022 | 82 → 84.44% | 34.812 | 0.1342 | [52393803250](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52393803250) |
| Direct | 32 | 1892 | 26753.3 | 63828 | 83 → 83.33% | 34.570 | 0.1249 | [52394052713](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52394052713) |
| Neural | 0 | 1815 | 25896.9 | 62366 | 82 → 82.22% | 34.692 | 0.1244 | [52393749457](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52393749457) |
| Neural | 8 | 1881 | 26259.8 | 68782 | 82 → 89.24% | 34.548 | 0.1215 | [52393923700](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52393923700) |
| Neural | 32 | 1894 | 26885.8 | 65787 | 82 → 83.30% | 34.874 | 0.1300 | [52394157130](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52394157130) |

The area and wire columns use the final LibreLane standard-cell and routing metrics. Density is the OpenROAD placement target from the log. It is different from metal coverage, final instance utilization and the fixed 202.08 × 154.98 µm boundary. The two timing columns are the build's worst setup and hold slacks at a 125 ns clock constraint. Neither ranks the arithmetic paths. The [timing reader](capture.py) asks separately for both transition directions, all control settings, the reference taps and unrestricted paths with 250 ps of clock uncertainty.

## Evidence and limits

* The ten prechecks include KLayout DRC, pin labels, boundary checks and zero-area geometry. The archived reports contain no DRC markers under those checks. Netgen reported a unique macro match with black-box standard cells. All six metrics files report zero routing DRC, antenna, power-grid, maximum fanout, capacitance, slew and filtered unannotated-net violations. The archived flow reports include DRT-0349 and PDN-1051 warnings on every layout and GPL-0302 on the Direct-first full-width layout. Retain these warnings when reviewing a build. No claim about integrated DRC, device-level LVS or final power delivery follows.
* Each routed test checked 2,906 trials, 227,896 byte comparisons and 18 guards. The [independent simulation run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52399741401) also checked these vectors on RTL and pre-route gates, and rejected a width substitution in each case. The static proof compares all 142 next-state bits and 24 outputs with a separate integer carry recurrence. It checks ten counterexamples to deliberately changed claims per circuit.
* In the eight-bit maps the placer retained the names of the decoded wires for 48 upper state bits. Those bits do not pass through a complement. The [name check](wires.py) requires all 48 corresponding register drivers, rejects collisions and proves one-to-one substitution on every gate terminal. It operates in memory for the Boolean reader. The original Verilog, GDS, DEF, clock constraints and parasitics stay byte-exact for layout work and timing.
* The archive matches the [job revision](https://github.com/nazeeh111/Silicon-Verdict/commit/e6c1069bb6f2680db10296b8e1aed13950b11c5b). The intervening commit updated paper and replay packaging. The forecasts, staged hardware, gate checker and workflow are identical to the public freeze. No alternate seed or arm was selected.

## Rebuild one review folder

From the root with Python 3.12 or later, run the following without network access. Replace the mode with a key from [projects.json](projects.json) for a different design. The output path must be new.

```sh
python3 -B -m asic.carrytile.encoded.layout.forecast
python3 -B -m asic.carrytile.encoded.layout.stage
python3 -B -m asic.carrytile.encoded.layout.inventory
python3 -B -m asic.carrytile.encoded.layout.delivery
python3 -B -m unittest -v asic.carrytile.encoded.layout.test_delivery
python3 -B -m asic.carrytile.encoded.layout.export carrytile-f8 --out build/f8-review
(cd build/f8-review && shasum -a 256 -c SHA256SUMS)
```

The folder includes the exact original contents of `tt_submission/`, including GDS, OASIS, LEF, nominal SPEF, gate netlist and process metadata. Also included are the staged source, checker, final DEF, power-aware netlist, SPICE file, SDC, SDF at three corners, LVS and precheck reports and a checksum inventory. The export does not reproduce the surrounding workflow ZIP, which also carried unrelated site pages. The 33 retained members per run comprise 32 exact selected files and a short extract of the placement log. The six compressed packets total 7,349,928 bytes.

For full Boolean verification, prepare the [exact standard-cell library](../README.md#reproduce), then run `python3 -B -m asic.carrytile.encoded.layout.delivery --prove`. To repeat the simulation of all six staged projects with the pinned toolchain, run `python3 -B -m asic.carrytile.encoded.layout.exercise`. Each independent layout rebuild must retain its own inputs and reports. A match to the arithmetic outputs cannot identify a physical layout.

**HOLD.** Preserve each issued original. Integrated carrier, pad and rail transfer, final fill, refreshed extraction, hard limits, explicit approval and a separate device prediction freeze remain necessary before physical scoring. See the [continuation plan](../../../../docs/continuation.md).
