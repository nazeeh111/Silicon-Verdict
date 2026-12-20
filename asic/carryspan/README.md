# Four tested 32-bit circuits in two tiles

**Routed model study. No fabricated samples.** The smaller blocks put every reported arithmetic maximum within the modeled calibration range. Separating the two branches gave every bypass path a stable-input witness for every operand pair. The stronger prediction for bit 31 failed in six cases. Skip 8 ranked first throughout the timing models, including six conditions in which its selected bit-31 path failed the registered input test.

[Registered study](plan.md) · [Input hashes](registered.json) · [Interface](interface.md) · [Read the paired data](records/cases.csv) · [All decisions and contrasts](records/comparison.json) · [Independent verification](independent.py)

[Signed schedules and held-out test](signed.md) · [Side-input analysis](side-results.md) · [FPGA demo and images](../../fpga/carryspan/)

## What changed

The [original study](../carryline/) used eight 32-bit results in a 2×2 block. It included two instances each of the inferred Direct program, the small Trace-RTL pilot's Neural program, the conventional Skip 8 design and the earlier Codex-assisted Stagger construction. The originally exchanged placement had a fanout violation. A stricter limit still left one overloaded buffer after diode insertion. The [registered placement repair](../carryline/repair.md) changed the original target density from 72% to 64%, keeping the prior electrical constraints. Both repair layouts passed their macro electrical checks.

The smaller experiment uses one lane per program in each of two opposite assignments. It gives up same-block copies, separates the arithmetic and bypass branches with explicit AND gates and extends the reference line from 125 to 140 stages. Each block has 206 state bits and retains all 128 result bits. The four candidate arithmetic programs come from the same [prior set](../carryline/registered.json). Differences between the two instruments cannot establish the effect of one change in isolation.

| Measure | Repaired eight-lane pair | Four-lane pair |
|---|---:|---:|
| Total tiles across two macros | 8 | 4 |
| Academic estimate with three shared kits | €1,585 | €1,265 |
| Worst periods bracketed with more than 50 ps at both edges | 6 / 48 | **48 / 48** |
| Increasing static tap series | 12 / 12 | 12 / 12 |
| Bypass paths supported for every operand pair | 438 / 3,072 | **1,536 / 1,536** |
| Arithmetic bit-31 paths supported for every A under the sign rule | 96 / 96 | 42 / 48 |
| Bit-31 paths with that support for both modes at identical inputs | 72 / 96 | 42 / 48 |
| All lanes at bit 31 under one common paired input | 0 / 12 | 6 / 12 |

The [price observations](../../characterization/access-and-cost.md) assume common kits, eligibility and space for two separate macros. No reservation or purchase is implied. The full block deck reported four minimum metal-density violations on each original. The [device audit](../carryline/devices/index.json) includes positive hierarchical LVS, transistor-width and flip-flop-data negative controls, and the complete DRC inventory. There is no released manufacturing choice.

## Selection cost

The primary score is the largest required period over all bits, signs and copies at a given corner. The values below include the intentional delay, launch path, setup, clock distribution and the flow's uncertainty. Numbers are in ns. The percentage is the additional modeled period from choosing Neural over the minimum.

| Four-lane assignment | Corner | Direct | Neural | Skip 8 | Stagger | Neural excess |
|---|---|---:|---:|---:|---:|---:|
| Primary | Fast | 34.205073 | 34.450658 | **33.841048** | 34.365641 | 1.80% |
| Primary | Typical | 50.866085 | 51.236995 | **50.368314** | 51.112849 | 1.72% |
| Primary | Slow | 81.149061 | 81.855831 | **80.349104** | 81.534147 | 1.88% |
| Reversed | Fast | 34.254924 | 34.545963 | **33.673075** | 34.032674 | 2.59% |
| Reversed | Typical | 50.937630 | 51.368645 | **50.076935** | 50.603255 | 2.58% |
| Reversed | Slow | 81.238213 | 81.898740 | **79.928647** | 80.735291 | 2.46% |

The conventional Skip 8 choice won at both typical assignments. Neural needed more time at every corner. At typical, the excess was 868.681 ps and 1,291.710 ps. Direct led Stagger by 246.764 ps in the primary and trailed by 334.375 ps in the reverse. That reversal survives opposing changes of 25 ps per score at each of the three corners. The repaired large pair also reversed Neural versus Stagger. The corner views share one layout per assignment. Estimating between-die variation would require independent samples. The sensitivity radius is a perturbation specified in advance.

## Where a ranking loses support

A carry reaches bit 31 only if the low 31 columns propagate. For a given A, changing the output in the same direction as the carry selects Q = A XOR 7FFFFFFF. The opposite sign selects Q = A XOR FFFFFFFF. A diagram enumerates the logical support over all 2⁶⁴ A,Q assignments without drawing random inputs. For every selected endpoint, the [path checker](path.py) requires the right transitions and stable side inputs at every traversed gate. It projects the same assignment onto the bypass network. This is a conservative Boolean screen. It cannot prove waveform behavior.

In the smaller primary block the selected Skip 8 path fails that side-input requirement at bit 31 under **both signs at all three corners**. For example, all 2³² expected inputs have matching pin directions for the falling-carry typical path, yet no assignment passes the stronger screen. In that case, each of those assignments changes side input A1 at gate `_2359_` along the selected B1 arc. Issuing a second broadcast cannot repair empty support. Private Q values can separate sign conflicts but cannot repair it either. The nominal winner therefore cannot yet be scored as a measured winner.

In the reversed block every bit-31 case passes. All four lanes can use the same operand pair. For each sign and corner, 2³² pairs satisfy both arithmetic and bypass at the selected high bit. Across all result positions, 36 of the 1,536 arithmetic cases lack a stable-input witness. Preserve them in the denominator. The 32 ordinary inputs, 36 complements and 36 top-bit variants remain separate descriptive panels.

The shortest adjacent static reference step is 497.600 ps and the smallest gap to an end of the reference range is 2.543252 ns. All 180 adjacent delay-file intervals are positive both before and after cancellation of shared timing variables. This checks ordering within the model. No conversion from a measured tap vector to time is justified yet.

## Recheck

The isolated reader needs only the Python standard library and joins 4,608 paired observations to the endpoint reports. The other commands verify the input freeze, polarity and support masks, costs, comparison hashes and negative controls.

```sh
python3 -IB asic/carryspan/independent.py
python3 -B -m asic.carryspan.stage
python3 -B -m asic.carryspan.score
python3 -B -m unittest -v asic.carryspan.test_results
```

To verify all published timing and logic inputs, use a fresh directory for each output and the [pinned dependencies](../../README.md#reproduce). The raw replay fetches data from publicly addressed Git objects. No instrument or board is needed.

```sh
python3 -B -m asic.carryspan.delivery --fetch --extract build/smaller-review
python3 -B -m asic.carryline.repaired space --fetch
python3 -B -m asic.carryspan.assay span --fetch --out build/replayed-paths
python3 -B -m asic.carryspan.assay space --fetch --out build/replayed-paths
python3 -B -m asic.carryspan.score --fetch --local build/replayed-paths
```

The [Linux tests](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50595065073) exercised the source model, library cells, mapped and routed gates for each smaller layout, with 544 trials, 24,480 byte comparisons and 12 controls per test. The [proof](proof.py) embeds the smaller controller in four positions of the preceding command specification. Each 225-variable relation includes 206 current registers and 19 external input bits. Deliberately grounding the arithmetic gate and six other incorrect cases must yield counterexamples.

[Smaller timing reports](https://github.com/nazeeh111/Silicon-Verdict/tree/fdbeef67d0320468e2ec7ecf2c412108cf7269ee/audit/carryline-reports) · [Repair timing reports](https://github.com/nazeeh111/Silicon-Verdict/tree/3d551bee856c2055dc9495f4b846fe50bc215e84/audit/carryline-reports) · [Linux path replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50595048927) · [Upstream license](../../benchmark/trace/upstream/LICENSE)

The Mac and Linux replays produced byte-identical path files for all twelve views. An independent laboratory has yet to replicate the work. Keep board traces, packaged-chip results and simulated timing in separate evidence classes.
