# How often can the clock tree change the ranking?

[Change the clock tree on one circuit](https://nazeeh111.github.io/Silicon-Verdict/sparse/#layout?task=p0m4&method=direct&series=first&corner=tt&side=both&audit=branch) · [Protocol](https://github.com/nazeeh111/Silicon-Verdict/blob/33109259187431429e06eaa989c14e4735bf88d5/benchmark/sparse/fanout/plan.md) · [Frozen choices](../records/predictions.json) · [Pair differences](records/paired.csv) · [Regrets by family](records/groups.csv) · [Raw replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51911746433)

**42 of 355 strictly ordered source pairs reversed** between clock configurations at the typical corner, taking the slower pin assignment per implementation. No reversal exceeded 50 ps on both configurations. No selection was retrained. These are static estimates on the same implementation tasks.

The [first experiment](../) failed the strict annotation check on every layout. Its conditional clock-load audit qualified 150 designs and left 66 failures. After inspecting that result we fixed one common [set of clock options](recipe.py) for all 216 designs. The tools repeated placement, routing, extraction and timing on both pin assignments. A changed clock tree can also change data routing and buffer insertion. This test cannot isolate clock latency or any one setting.

## What passed

| Products | Jobs | Strictly passing revised layouts | Root fanout | Largest fanout on the tree | Raw files |
|---:|---:|---:|---:|---:|---|
| 0 | 42 | 84 | 2 | 5 | [Run A](https://github.com/nazeeh111/Silicon-Verdict/tree/6ace7a84308f1c86abf72ac262a5ef48e5744e03/audit/sparse/records) |
| 1 | 50 | 100 | 2 | 6 | [Run B](https://github.com/nazeeh111/Silicon-Verdict/tree/c3e32e4699d38eacd2ceb7706da9fd3fccbf64e2/audit/sparse/records) |
| 2 | 58 | 116 | 2 | 7 | [Run C](https://github.com/nazeeh111/Silicon-Verdict/tree/a6e2bc264793651a146d4b865bf8d83ff0d0505e/audit/sparse/records) |
| 3 | 66 | 132 | 2 | 4 | [Run D](https://github.com/nazeeh111/Silicon-Verdict/tree/035cf5865013064f829060f56d9e6612e4e32557/audit/sparse/records) |

All 432 revised layouts passed the registered screens with three timing libraries. No balancing load was present. The [reader](audit.py) matches named ports in either order, reconstructs the clock paths from Verilog, checks the DEF and SPEF terminals and traces every register sink to the root. It also confirms the initial 132 three-product layouts still violate fanout with 16 loads at a limit of eight. Keep the two clock regimes separate. The checks here concern a register fixture, without a shuttle wrapper or physical validation.

## Paired changes

On 150 jobs qualified under both the conditional original audit and strict revised checks, the median absolute change in the slower typical period was **10.283 ps**. Two shifts exceeded 50 ps. [Each entry](records/shifts.csv) gives revised minus original in fs. The other 66 entries have no paired value. A negative difference means the revised estimate is shorter.

| Comparison of routed orders | Kept | Flipped | Tied | Unresolved |
|---|---:|---:|---:|---:|
| First inference, all label pairs | 427 | 62 | 39 | 224 |
| Its reference sample | 60 | 8 | 4 | 24 |
| Its stress sample | 44 | 4 | 0 | 23 |
| First inference, unique source pairs | 313 | 42 | 1 | 170 |
| Second inference, all label pairs | 428 | 63 | 37 | 224 |
| Second inference, unique source pairs | 323 | 46 | 1 | 144 |

Counts in each of the last two groups of source pairs collapse aliases within a task and drop self-comparisons. Label pairs retain model identity even for byte-identical sources. The reference and stress rows are subsets. Neither the rows nor the two runs are independent samples.

For `p0m4`, Direct minus Majority changed from −33.126 to +29.871 ps. This was the largest value of the smaller absolute gap among the 62 flips. Independent errors of ±25 ps per estimate can erase the sign on at least one side of every flip.

## Outcomes under the revised tree alone

All 32 decisions now have complete outcomes. Compare the [unchanged choices](records/decisions.csv) against the best routed period among all available labels for that same task. The first inference run gives the following results.

| Selector | Exact minima including ties | Mean loss | Maximum loss |
| --- | ---: | ---: | ---: |
| Best mapped control | 21 | 1.504% | 10.767% |
| Add Sparse | 21 | 1.493% | 10.767% |
| Add base network | 21 | 1.405% | 10.767% |
| Add shifted experts | 21 | 1.493% | 10.767% |
| Add compatibility rule | 24 | 0.384% | 3.988% |
| Best mapped period, all labels | 24 | 0.297% | 2.876% |
| Best unit settling, all labels | 7 | 3.754% | 11.376% |

Only the one-product family changes the control decision when Sparse is available. The choices save 25.158 ps on `p1m2` and cost 19.127 ps on `p1m4`. Both gaps lie inside the assumed 50 ps sensitivity band. Among all 752 label pairs, 120 reverse from mapped to routed timing, 565 retain a strict order and 67 contain a tie. The reference sample has 16 reversals in 96 pairs and stress has 14 in 71. No reversal has both gaps above 50 ps.

With the second inference build, 114 pairs reverse. Sparse still changes the same two selections. Among [32 changed first solutions](records/changes.csv) with unchanged search cost, 31 changed mapped files and routed period, with absolute period changes up to 218.573 ps. Of ten shifts larger than 50 ps, eight belong to the compatibility heuristic, one to the base network and one to shifted experts. The largest of six changed Sparse programs shifted 35.091 ps. This comparison concerns two CPUs and two program sets. It cannot assign the cause to CPU type.

## Can the same source win everywhere?

The [separate agreement analysis](agreement.md) asks how much timing error could reconcile the rankings. At ±25 ps all 32 tasks admit a common winner among the available methods across six settings. Six tasks still have no common full order. Four frozen mapped choices fall outside the set of compatible winners.

## Reproduce

```sh
python3 -B -m unittest benchmark.sparse.fanout.test_score
python3 -B -m benchmark.sparse.fanout.audit
python3 -B -m benchmark.sparse.fanout.score
```

The [receipt index](records/index.json) binds the compressed files to four public runs. To verify every route against the original files add `--raw --fetch` to the audit command. Use `--original --fetch` to repeat the fanout check on the initially excluded group. The existing manual `process-sparse-replay` workflow runs the full raw checks on Linux, including the inference records, held-out truth table census, unmapped and mapped screens, negative controls and both clock regimes. No weights or physical equipment are needed for that replay.
