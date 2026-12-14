# Comparing full-width multipliers

[Experiment plan](plan.md) · [Public inputs](inputs.json) · [Source lock](records/source.json) · [Local screen](records/macos/logic.json)

Can a circuit chosen from the same arithmetic look faster at one tool stage and slower at the next? The task is the full unsigned product of two live bytes, with sixteen output bits. The 22 registered labels include 17 architectures built by [ArithsGen](https://www.fit.vut.cz/research/result/c176991/.en), two Yosys strategies for the [LogikBench operator](https://github.com/zeroasiccorp/logikbench/tree/58539b81d9c622a6b55a4cabde5d6b1288b9fe1e) and three proposals from the GPT-6 development session. The outside authors supplied general public artifacts. No participation or endorsement is implied.

The session proposals use an arrival-ordered compressor schedule, a separate reduction of adjacent row groups, and a parallel prefix network following the arrival-ordered reduction. These are combinations of established methods. Each uses the same tool budget as a single baseline. The comparison of the best results from different source families has unequal search budgets.

## Pre-placement check on macOS

The [source commitment](https://github.com/nazeeh111/Silicon-Verdict/commit/a4aedf94245ed5a182e7aad2b45897faff1657a3) precedes the product runs. Icarus checked 65,536 operand pairs per label, with an additional swapped instance. In each case the generic gates and registered iCE40 LUT network independently reproduce the Python multiplication table on all pairs. Each design produced three register-to-register timing reports. These 66 FPGA routes are estimated delays. The PCF exercises abstract package pins, **never a board bitstream**. A separate shortened 7-bit input control was rejected in development.

The **18** distinct generic signatures and **18** ordered FPGA logic signatures have different collisions. After generic synthesis, the carry-save, Dadda, Wallace and CSA-Wallace reductions each give the same signature for their two ripple variants. On FPGA the carry-skip and ripple forms collide in carry-save and Dadda. All three collide in Wallace. The signature recursively hashes an ordered description of the gates feeding each result bit. This test ignores wire names, cell sharing, placement and delay. Different signatures also can implement identical arithmetic.

| Same ordered FPGA outputs | Median routed periods in ps |
|---|---:|
| Carry-save with carry skip and ripple | 35,118 and 35,077 |
| Dadda with carry skip and ripple | 39,633 and 39,633 |
| Wallace with carry skip, propagate/generate ripple and ripple | 39,990, 40,559 and 40,559 |

A matching logic signature is insufficient to assert a matching period. Keep all labels and indicate the collisions. Design choices for the registered study use the separate clean Linux tool run. Do not select between machines on the basis of performance.

## Reproduce

From the project root use Python 3.12 or later. The first two commands work offline. The third fetches only the pinned Verilog files to `build/product/upstream`, checks the original blob digests and recreates all 21 source texts. The final command checks both the full HDL hashes and the commands underlying the numerical replay.

```sh
python3 -m unittest benchmark.product.test_truth benchmark.product.test_ranking
python3 -m benchmark.product.replica
python3 -m benchmark.product.issue --fetch
python3 -m benchmark.product.replica --sources
```

The [local archive](records/macos/) stores each generic and FPGA netlist, test inputs, finite product summary, tool messages and three path reports. Replaying it recomputes the full truth tables, simultaneous unit-tick response, critical path sums, period conversions and timing medians. The [path record](records/macos/paths.json) binds original and portable digests. The public copies shorten the absolute CAD installation prefix. This changes byte hashes even for unchanged logic. Files discovered in a new download are interpreted as text, never executed as external jobs.

For live acquisition on a supported Linux x86-64 environment, run `bash scripts/ci-toolchain.sh` as in the [pinned workflow](../../.github/workflows/reproduce.yml) and use its tool path. Execute `bash benchmark/product/run.sh screen` in a clean checkout. The route phase needs the subsequent public prediction lock in another clean checkout. The [generator](sources.py) supports `--export NEW_FOLDER` to inspect each source. Keep the [upstream attribution and terms](upstream.md) with the comparison.

## After routing

All 22 labels completed two opposite placements and three timing views per placement. The [model table](records/measurements-model.csv) is in femtoseconds for ASIC timing and picoseconds for FPGA timing. The target is the worse typical setup period of the two ASIC placements. It includes the register overhead and [100 ps of setup uncertainty](timing.py). The table describes one multiply operation in isolated fixtures. The [integrated predictions](../../asic/product/records/integrated-forecast.json) were separately committed before building the six-word chip.

| Strict reversals | Hash sample | Disagreement sample | All pairs |
|---|---:|---:|---:|
| Last simulated transition vs target | 2 / 13 | 12 / 16 | 40 / 208 |
| FPGA period vs target | 2 / 16 | 12 / 16 | 31 / 222 |
| Ideal ASIC period vs target | 0 / 16 | 4 / 16 | 12 / 228 |
| Left vs right typical placement | 1 / 16 | 3 / 16 | 10 / 229 |
| Worse fast vs worse slow period | 0 / 16 | 1 / 16 | 5 / 229 |

The first 16 pairs were selected by hash. A second, disjoint group of 16 favored disagreements among predictors before placement. Some designs occur in many pairs. Ties at either stage leave the strict denominator. For the ideal forecast, the complete table contains 216 preserved orders, 12 reversals, one forecast tie and two double ties. [Every sign and margin](records/outcome.json) is available, including the two placement orientations.

Across the six combinations of orientation and cell corner, 210 of 231 pairs preserve a strict sign and 194 also clear 50 ps in every view. The latter test allows 25 ps of adverse error on each method. It describes a tolerance, without assigning any probability to it.

For all 22 labels, last simulated transition and median FPGA period both chose Booth at 4,027.253 ps. Ideal ASIC timing chose Prefix, which had the smallest target at 3,112.404 ps. The gap is 914.849 ps or 29.39% of the smallest modeled period. In the three-way subset chosen for the chip the first two predictors instead chose Direct, 327.427 ps above Prefix. In that same subset, the published CSA-Wallace design led Direct by 46.787 ps at ideal mapping and trailed Direct by 35.093 ps after routing. These signs concern estimates. They do not predict how often measured parts will reverse order.

## Does the router agree with itself?

The [input crossover](hosts.md) and [Linux repeat](followup.md) exchanged the FPGA input files while retaining the three seeds and the named release. All 22 pairs matched in wiring and ordered logic cones. Both input sets reproduced each host's earlier periods at all 66 seeds, **132 matches on each host**. Across hosts, 25 of 66 individual periods and 11 of 22 medians matched. The largest absolute difference was 1,005 ps. Four of 223 strict comparisons reversed, all among Wallace variants. This experiment localizes the difference to the host and executable comparison. It cannot isolate architecture, operating system or build flags. Neither executable result replaces the original frozen predictor.

[Host comparison](records/host-order.json) · [Archived timing paths](records/linux-cross/) · [Ordered-pair control and path activation](../../asic/product/README.md)

```sh
python3 -m benchmark.product.evidence
python3 -m benchmark.product.hosts
python3 -m asic.product.forecast
python3 -m benchmark.product.evidence --fetch
python3 -m benchmark.product.hosts --fetch
```
