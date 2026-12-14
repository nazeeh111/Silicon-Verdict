# An isolated winner can lose inside the chip

All six programs and their predictions were public before the first integrated placement. Moving into the test macro reversed the winner of two of the three selected pairings **in both assignments**. Swapping which method occupies the outer lanes changed margins and preserved the overall signs. The six rows reuse three chosen tasks. They cannot estimate a population rate.

[Selection](plan.md) · [Programs](records/panel.json) · [Isolated forecast](records/isolated.json) · [All 54 comparisons](records/changes.csv) · [Margins and control checks](records/comparison.json) · [FPGA replay](../../fpga/matched.md)

## Which period is smaller?

The quantities below are **first minus second in picoseconds**. A negative entry favors the first. The isolated estimate takes the slower of two opposite placements per implementation. The two integrated columns use the slowest of the eight feedback endpoints and then the slower of the two copies. Each estimate uses the typical cell library and nominal extracted wiring under a fixed capture command. The two environments have different clock trees, register interfaces and uncertainty. The experiment compares their order.

| Function mod 256 | First vs second | Isolated | Base | Exchange |
|---|---|---:|---:|---:|
| 39A + 45Q | Learned vs Analytic | +171.818 | −486.544 | −325.753 |
| 37A + 45Q | Learned vs Signed | −310.852 | +194.739 | +292.486 |
| 53A + 59Q | Digits vs Signed | +80.030 | +373.921 | +155.204 |

For 39A + 45Q, selecting Analytic from the isolated fixture costs 486.544 ps in the base assignment. But comparing just lanes 2 and 3 puts Analytic ahead by 0.268 ps. In the other copy it trails by 517.591 ps. The assignment comparison takes the slower instance of each method separately. Picking a favorable copy can tell a different story.

Only **Signed on 37A + 45Q** wins every local comparison across all six placement and library combinations at a 25 ps per-method radius. Its smallest local gap is 64.975 ps and the nearest reference ceiling is 733.916 ps away. The deliberately favored learned proposal thus loses even under the declared sensitivity test. The first task was selected by hash, the second to favor the learned proposal and the third by forecast disagreement.

## What could a lab exercise?

The [base](records/base/paths.csv) and [exchanged](records/exchange/paths.csv) tables each have 288 paths, covering twelve lanes, eight outputs and three libraries. Requiring just the specified path directions gives 102 and 93 reachable rows. Requiring equal settled values on other input pins gives 74 and 51. Requiring a stable side cone and a single launched bit gives 53 and 36. **None of the 36 limiting rows in either assignment passes that last rule.** A modeled order is insufficient to predict an observable failure. The log includes both the exact eligibility test and the independently checked gate replies. No fabricated circuit or programmed board has been measured.

## What was built?

Each 1×2 SG13CMOS5L block uses 124 state bits. The controller has an input echo, two XOR references, an edge monitor and stopped readback. The design uses no on-path comparator. Each implementation occupies two of the four lanes in its group. The base position is first, second, second, first. Exchange interchanges the labels within that quartet. Placement and buffering can change throughout a new route.

| Build | Standard cells | Setup / hold slack at 20 ns | MOS devices including multiplicity | Full block markers |
|---|---:|---:|---:|---:|
| [Base](records/launch/base-report.json) | 2,536 | 8.184 / 0.152 ns | [23,534](silicon-checks/base/deep.json) | [4](silicon-checks/base/drc.json) |
| [Exchange](records/launch/exchange-report.json) | 2,498 | 8.252 / 0.131 ns | [23,580](silicon-checks/exchange/deep.json) | [4](silicon-checks/exchange/drc.json) |

The [repeat build](records/launch/base-comparison.json) matches the original GDS after date normalization. The comparison checks OASIS, LEF, DEF, Verilog, parasitics and timing reports separately. Each project passed 260 gate trials with 12,480 bus checks, plus 37 guards, and the recorded shuttle precheck. The separate analysis proved the mapped and routed next-state relation from arbitrary state and exercised 65,536 input pairs per assignment with 3,145,920 checks including four additional overrides.

**Both originals remain on hold.** The initial device jobs [for base](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49389125871) and [for exchange](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49389142153) used a footprint check that assumed a one-tile design for these labels. The [corrected validator](../../manufacturing/devices/drc.py) recognizes the two-tile assignments. The identical unmodified rule deck and the deeper device checks were run again. The powered netlist matches the extracted circuit hierarchically and both deliberate schematic faults fail on each. The full block deck flags minimum global coverage for M2, M3, M4 and TopMetal1. These stand-alone results leave the integrated die and any proposed fill unresolved.

## Reproduce

The first two checks use only local files. The remaining commands pull the pinned public evidence histories. Use a full-history checkout with Python 3.12 or later.

```sh
python3 -m asic.deployment.recount
python3 -m unittest asic.deployment.test_recount -v
python3 -m asic.deployment.delivery base --fetch --compare
python3 -m asic.deployment.audit --fetch --devices
python3 -m asic.product.cost base --fetch
python3 -m asic.product.cost exchange --fetch
```

The [second calculation](recount.py) reads the 576 endpoint rows directly and independently recomputes all 54 decisions, their costs and the sensitivity conditions. The [timing study](../product/timing.md) asks a separate question about estimates on a known path.

### Independent rebuild of the exchanged assignment

The [repeat exchange build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49401992410) extends the planned base repeat to the second assignment. In [both](records/launch/base-comparison.json) [comparisons](records/launch/exchange-comparison.json), 80 of 96 files are byte-identical. The GDS comparison excludes only date records, 43 on the base and 44 on the exchange. The OASIS files and post-route timing reports match directly in each pair. These are repeated executions under the same toolchain.

The [separate fill reconstructions](../../manufacturing/panels/) give zero standalone markers with hierarchical device agreement on each diagnostic copy. The 23,534 and 23,580 device references both reject the two known schematic faults. The original TT streams still have four density markers each. Keep all copies on hold for integration review.

## Does an executable path show the predicted ordering?

The [stimulus protocol](shared.md) finds a single change of the stored byte that reaches the specified bit through a stable path in both copies of both programs on **both** layouts. Of 18,608 changing input–output requests, 4,265 meet that condition. The [public selection](records/shared.json) chose three targets on the worst predicted separation or control headroom and kept eight deterministic reference draws per filter. Every conservative predicted margin was below 50 ps.

All [648 conditional timing checks](records/conditional/rows.csv) returned the requested ordered wires, pins and polarities. Each comparison has 24 lane periods and 12 local differences. A uniform order means that all differences have the same strict sign. Clearance requires the predicted orientation and headroom over the controller to **both** exceed 50 ps for every copy, assignment and library.

| Selection | Requests | Uniform order | Same as prediction | Both margins positive | Both above 50 ps | Also cleared the earlier interval screen |
|---|---:|---:|---:|---:|---:|---:|
| SHA-256 draw | 24 | 15 | 15 | 5 | 4 | 0 |
| Selected | 3 | 3 | 3 | 3 | 2 | 0 |

The [full report](records/conditional/summary.json) retains every nonuniform ordering. The 27 distinct requests represent 26 classes and 600 distinct pairs of layout and timing script. In particular, the digit target (89, 29) and `digits-draw4` (89, 157) both exercise bit 4 through class 16. Their equal timing results do not provide independent confirmations. Across the 27, the control limit sets the smaller margin in 19 cases.

| Target | Predicted winner | Interval score, ps | Conditional lead, ps | Control headroom, ps |
|---|---|---:|---:|---:|
| 39A + 45Q | Analytic | −315.540 | 169.592 | 28.070 |
| 37A + 45Q | Learned | −483.000 | 105.969 | 62.315 |
| 53A + 59Q | Digits | −46.540 | 128.761 | 148.008 |

These estimates assume the selected stable pins. Failure thresholds remain unmeasured. For 37A + 45Q the target favors Learned while the unconditional worst endpoint favors Signed in both assignments. Testing one path cannot recover the worst endpoint ranking. No entry meets the joint criterion for comparative hardware scoring.

```sh
python3 -m asic.deployment.conditional
python3 -m asic.census.pilot
python3 -m asic.deployment.conditional --fetch
```

The [recount](../census/pilot.py) independently checks script hashes, controls, repeated calls and signs in the CSV. The last command retrieves the [original job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49399891574) evidence and replays every raw timing response. The [follow-up](../census/plan.md) reserves different input conditions for prediction tests.
