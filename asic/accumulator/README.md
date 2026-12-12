# Can the same choice survive a change in mapping?

[Explore placed cells](https://nazeeh111.github.io/Silicon-Verdict/tile/) · [All comparisons](outcomes.csv) · [Freeze](lock.json) · [Acquisition](../../bench/accumulator.md) · [FPGA](../../fpga/accumulator.md)

**One of 12** frozen decisions cleared the conditional timing screen after changing the area mapping. **Four of four** cleared after changing the clock buffer spacing alone. The separate delay-file model cleared **none** at the same ±25 ps setting. These are post-route model outcomes. There are no device observations, no estimate of a process reversal rate and no approval to manufacture.

## Why one tile?

Use each byte to hold the second operand B, then overwrite it with the result exactly once. Drive A from the eight external inputs. This keeps the twelve arithmetic lanes, echo and two XORs in a single 202.08 × 154.98 µm tile with 124 bits of state. The first two-tile design required 392. The [new controller](../../firmware/accumulator.py) verifies every B byte before firing, checks a saturating edge indicator and reads every result twice. Its clock is stopped between transactions.

The experiment evaluates the signed lead of one changing input before a capture edge. Lead includes the shared pin network, arithmetic, feedback mux, capture setup and clock path. It cannot stand in for a maximum operating frequency, critical path under arbitrary switching or single-lane rail energy. Those questions need other structures. See the [pin protocol](datasheet.md).

The six individual recipes and replicated lane positions match the [initial arithmetic sample](../../data/selection.json). Their integrated cones need not be disjoint. On AREA 0, 171 gates belong to multiple cones. Eighty depend only on controls, 74 only on A and 17 on both. The [structural check](paths.py) rejects any shared gate depending on a lane's stored state. Independent writes and all-state proofs check isolation. These are paired observations within a fixed design.

## What was known before timing?

1. The [plan](https://github.com/nazeeh111/Silicon-Verdict/commit/80be9d97f68ed1adfde18bd1f815bf2d8b014e67) carried over four literal trials from an earlier two-tile experiment. **None** retained its direction, common witness and margins in the one-tile reference. Moving the edge from an injection XOR to the actual input changes the interface. The logical operand transitions and result bits are the same.
2. The [first build and repeat](first.json) are ineligible. The root clock buffer drove 16 loads against a limit of 8. A [spacing change](clock.md) to 45 µm cleared the violation. The two corrected [builds](repeated-area.json) matched on 80 of 96 files byte for byte. The other 16 differences were metadata. This is a reproduction of a routed design, never a second die.
3. On the corrected [development layout](area/), enumerate every initial pair of bytes and flip bit zero of A. Inspect each of eight target bits and require a path through only one switching input at each gate in each of the four lanes. Evaluate the smallest input word of every joint directed path class. The 206 classes across all four decisions yielded 75 qualifying class representatives. The 1,932 distinct conditional STA reports matched all requested pin sequences. Select one case per decision using the [declared rule](plan.md). All four selected cases cleared. These choices are deliberately favorable to this layout.
4. The [public commitment](https://github.com/nazeeh111/Silicon-Verdict/commit/254275b5aeafc2951198c0b7a4536203575009b2) preceded the [DELAY 4 attempt](input/delay-failure.json). It failed placement at 105.512% utilization. This is a failed implementation and an unavailable timing outcome. It is outside the twelve comparisons in the next step.
5. The [extension](https://github.com/nazeeh111/Silicon-Verdict/commit/24cbe0950e2e3f2c1acbb5a50e0a147737f705ce) fixed the three remaining area mappings and a clock-only configuration intervention. Each retained the exact RTL, operands, target bits, comparison direction and footprint. All four resulted in distinct gate netlist hashes. Changing a synthesis or clock parameter can change many other physical features.

## Results at ±25 ps per path

Entries are the minimum of the signed pair gap and control clearance, in picoseconds, over both copies and all three cell libraries. Larger than 50 ps is required. A dash means that at least one copy lacked a single-switch certificate. A negative gap alone cannot distinguish a reversal, conflicting copies and an inadequate control. The [complete CSV](outcomes.csv) separates these outcomes.

| Mapping and clock target | Add / Skew | Add / Select | FIR / Select | FIR / Split | Cleared |
|---|---:|---:|---:|---:|---:|
| [AREA 0, 45 µm](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49024859870) · selected here | 199.345 | 269.212 | 327.212 | 234.996 | 4/4 |
| [AREA 1, 45 µm](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49028626244) | — | 223.526 | — | — | 1/4 |
| [AREA 2, 45 µm](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49028635001) | −568.568 | 3.020 | — | — | 0/4 |
| [AREA 3, 45 µm](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49028643665) | — | −396.034 | — | — | 0/4 |
| [AREA 0, 35 µm](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49028650048) · clock change | 133.242 | 232.089 | 305.217 | 227.876 | 4/4 |

Eight of twelve new mapping decisions lacked a joint witness. Among the four with exact paths, one passed, one had conflicting copies, one retained direction with a 3.020 ps minimum gap and one had the opposite sign in all six comparisons. The two FIR decisions share one input pair and observe different bits. The set has only three distinct stimuli. No binomial confidence interval is appropriate for these dependent trials.

The opposite signs occurred for Add versus Select on AREA 3. The stimulus is A changing from 62 to 63 with B held at 1, observing bit 6. Direct required 7.274 to 396.034 ps less lead than Select across the six modeled cases. The smallest gap is inside the 50 ps allowance, so even the opposite direction cannot be certified across all six. Choosing Select costs a modeled **396.034 ps** in the worst of those cases. With the assumed bounded errors, that worst loss lies between 346.034 and 446.034 ps. These limits have no empirical coverage claim.

For a forecast whose chosen implementation has lead p and alternative has lead q, the nominal excess lead is max(0, p−q). Across the panel within a test, let g be the smallest signed gap q−p. At path radius r the largest loss is bounded by max(0, −g−2r) and max(0, −g+2r). With no shared path there is no score or cost estimate. For a broad workload the maximum over this small frame is not an upper bound.

## Evidence and integration hold

Each of the five layouts has a 124-bit next-state proof with five deliberate mutations, a full RTL sweep of 65,536 operand pairs plus four individual preload cases, gate-level and uncut waveform checks, nominal SPEF and three conditional timing views. Across layouts, 2,136 STA queries matched exactly. The [replay](study.py) checks the clocks, output words, reset behavior, pin directions, stable side inputs and scores. The [placement decoder](placement.py) ties the drawn cells to the DEF coordinate system and the exact technology LEF. Run the [bus replay](../../bench/accumulator_demo.py) for a separate controller cross-check.

All five hierarchical KLayout comparisons matched, with two genuine schematic mismatches detected per layout. All five have four block DRC markers under the full rules at M2, M3, M4 and TopMetal1. See [the reports](silicon-checks/), [geometric study](../../manufacturing/density/) and [initial limits](../../manufacturing/devices/). A [previous IHP SG13CMOS5L carrier](https://github.com/TinyTapeout/tinytapeout-ihp-0p4-foundry-submission/blob/main/doc/Specification.md) used KLayout to check density and add fill. That precedent grants no clearance for this macro. Keep any trial fill separate and require an integration decision, final parasitics and requalification of affected forecasts.

**Reporting correction.** The [original analysis code](https://github.com/nazeeh111/Silicon-Verdict/commit/4ee71d0decd9ca2a9c2c30192e40ac023bba6861) correctly marked missing paths unavailable, but eight unavailable rows also included the development forecast's score and clearance. The [fix](https://github.com/nazeeh111/Silicon-Verdict/commit/966345a59ca3a97133fad458638752946167846f) removes both fields. The [first receipts](correction.json) remain available. The replay reconstructs their exact old hashes by restoring just those fields. The repeated implementation and timing records are unchanged.

## Reproduction

From the root with Python 3.12 or later, the first three commands use only checked-in evidence.

```sh
python3 -m asic.accumulator.panel --deep
python3 -m bench.accumulator_demo
python3 -m unittest asic.accumulator.test_accumulator bench.test_accumulator -v
python3 -m manufacturing.accumulator --out build/feedback-review
```

Use `python3 -m asic.accumulator.panel --fetch` to include the pinned implementation and original reporting branches from a shallow clone. Use `--raw` if the branches are already in a full Git bundle. After installing the pinned open toolchain and technology files, compare every constructed placement with `python3 -m asic.accumulator.placement --raw`. Each GDS and its staged source is recoverable from [the input records](input/) via `python3 -m asic.accumulator.evidence area --fetch --extract` or the corresponding policy name. Only the first clock-repaired macro has a repeated review package for this experiment.

Manual workflows are [layout](../../.github/workflows/accumulator.yaml), [timing and proofs](../../.github/workflows/accumulator-study.yml) and [hierarchical LVS and full DRC](../../.github/workflows/accumulator-devices.yml). Run timing with the comparison flag enabled for a reproducibility check. The forecasts and labels are public. Any new prospective test requires new unobserved outcomes and an independent timestamp before measurement.
