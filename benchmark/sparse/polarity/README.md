# What happens when two timing corrections agree?

**Later test.** The [37 previously unplaced tasks](consensus/) now have independent layout scores and a full 64-task census. The initial 16 and the selective follow-up below retain their original forecasts.

The proposed rule did **no better than choosing by mapped period**. Agreement required two corrections to pick the same mapped circuit before switching. On 15 of 16 tasks they agreed with one another and kept the baseline. On the sixteenth they disagreed and the rule fell back to that same baseline. The [registered prediction](plan.md) required a strict reduction. It failed before any placement was needed to decide it.

All 16 tasks are complete. Routing all 320 layouts lets us ask how much the choices cost and compare the other rules. These are static timing estimates for isolated IHP SG13 CMOS5L blocks. There are no measurements of a board or fabricated chip in this test. **Manufacturing remains on hold.**

[Locked forecast](https://github.com/nazeeh111/Silicon-Verdict/tree/8bb7b374e8ffb570d7c4b1c0c9897329d9b5bb0c/benchmark/sparse/polarity) · [Expected choices](forecast.md) · [Task losses](records/tasks.csv) · [All six periods per source](records/timing.csv) · [All source pairs](records/pairs.csv) · [Totals](records/summary.json) · [Sensitivity witnesses](records/sensitivity.json) · [Separate test on the other 48 tasks](remaining/forecast.md)

## How expensive was a choice?

For each of eight coefficient magnitude pairs we sampled two four-tap filter functions without using timing or model disagreement. Each is related to a [training parent](../fir/) by complementing one six-bit sample. This tests transfer across a change of input polarity. It does not establish transfer to unrelated workloads. Twelve labels per task reduce to ten distinct source texts. The two existing language-model designs and compressor policies are reused. Labels sharing an implementation offer no independent evidence for a particular generator.

Each selector picks one implementation before placement. In each setting subtract the fastest routed period among all ten choices from the selected period. The largest of those six shortfalls is that selector's loss. Settings cross both pin assignments with typical, slow and fast cell corners. A hit means the selected implementation attains minimum worst-case loss, which can be positive. The six-control comparator picks the shortest mapped period within Direct, Balanced, Folded, Digits, CSA and Majority, and is scored against the same ten-candidate minimum as every other policy.

Ties follow the registered order. Direct precedes Balanced in all six ties for fastest mapped period. Alphabetical sorting would select Balanced, reduce the mapped total from 316.058 to 301.908 ps and increase the number of hits from 9 to 12. It would answer a different question. The supplementary sensitivity checks below keep the original ballots fixed.

All loss columns are in ps. A switch counts a change in source from the fastest mapped implementation. Here each change also altered the mapped bytes. The last column gives the largest added loss relative to mapped from making a switch. Counts compare tasks, without treating six settings as independent observations.

| Rule | Mean loss | Maximum loss | Hits | Loss >50 | Switches | Help / tie / hurt | Largest added loss |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fastest mapped | 19.754 | 93.878 | 9 | 3 | 0 | 0 / 16 / 0 | — |
| Agreement | 19.754 | 93.878 | 9 | 3 | 0 | 0 / 16 / 0 | — |
| Arithmetic fit | 19.754 | 93.878 | 9 | 3 | 0 | 0 / 16 / 0 | — |
| Filter fit | 22.913 | 93.878 | 8 | 4 | 1 | 0 / 15 / 1 | 50.557 |
| Pooled fit | 19.754 | 93.878 | 9 | 3 | 0 | 0 / 16 / 0 | — |
| Six conventional controls | 15.233 | 71.863 | 9 | 1 | 5 | 3 / 11 / 2 | 41.422 |
| Parent winner | 34.949 | 202.972 | 8 | 4 | 6 | 2 / 10 / 4 | 192.236 |
| Direct | 209.896 | 474.254 | 3 | 10 | 10 | 0 / 6 / 10 | 474.254 |
| Least area | 461.469 | 1028.994 | 1 | 15 | 13 | 0 / 3 / 13 | 1028.994 |
| Earliest settling tick | 145.487 | 527.603 | 4 | 9 | 12 | 2 / 4 / 10 | 527.603 |

Each `*_reduction_fs` in [the task table](records/tasks.csv) is mapped loss minus that rule's loss in femtoseconds. Every Agreement difference is exactly zero.

The conventional subset had the smallest sample mean. Its total advantage of 72.331 ps depends on the two tasks with magnitude pair (1, 5). Leaving them out changes the total to **−16.195 ps** on the remaining 14 tasks. For all eight leave-one-pair-out comparisons, see `rules.*.without_pair` in the totals. Each entry is the sum of mapped loss minus the comparator's loss in femtoseconds and the denominator. Agreement's result is zero in every deletion. The conventional subset's lead also disappears under allowed perturbations as small as 5 ps per source and setting. The parent winner changed six decisions with a total **increase** in loss of 243.131 ps.

### The switch that Agreement declined

For `p0v6` the coefficients are (1, −4, 4, 1). Mapped period favored Folded. The filter-only fit favored Weave. Both incurred their largest shortfall on the left at the slow corner, where CSA gave the fastest period.

| Source | Mapped typical (ps) | Routed slow left (ps) | Worst loss (ps) |
|---|---:|---:|---:|
| CSA | 1714.638 | 2860.821 | 78.005 |
| Folded | 1709.698 | 2880.096 | 19.275 |
| Weave | 1720.896 | 2930.653 | 69.832 |

Choosing Weave increased loss by **50.557 ps**. The sign survives perturbations up to 10 ps per source and setting. At a radius of 18.54575 ps the two can first tie under the deterministic error model. This is a property of these tabulated numbers. It supplies no probability of an error in manufactured hardware.

### Paired sensitivity

Allow each source and setting to vary independently within a common radius. For both decisions use the same perturbed table, including the minima. The ranges below give total savings in ps relative to mapped over all 16 tasks. Positive favors the comparator. The endpoints come from separate extremal tables. They are sharp per comparison and need not occur together.

| Radius (ps) | Agreement | Filter | Parent | Six controls |
|---:|---:|---:|---:|---:|
| 0 | 0 | −50.557 | −243.131 | 72.331 |
| 5 | 0 | −61.993 to −40.557 | −320.053 to −145.586 | −7.583 to 139.280 |
| 10 | 0 | −75.308 to −30.557 | −400.053 to −42.214 | −87.583 to 194.252 |
| 25 | 0 | −105.308 to 20.270 | −640.053 to 239.252 | −312.122 to 362.941 |

We expanded the sensitivity report after review to include every secondary rule. [The summary](records/summary.json) stores all nine comparisons in quarter-femtoseconds, including the controls. This addition does not change a choice or endpoint from the primary comparison.

[The independent calculation](verify_results.py) checks both extremal witnesses, the upper bounds, and the first possible tie on a quarter-femtosecond grid. This arithmetic precision is separate from the accuracy of any model or instrument.

## Ranking reversals

Compare mapped period with the larger routed typical period across both pin assignments. Reverse only strict orders. Count a tie in either stage separately. The preselected disagreements used unit-delay settling ticks versus the mapped order. The tick has no physical time unit. Both the directed and reference samples were fixed before routing.

| Sample | Pairs | Reversals | Ties | Reversals with both margins >50 ps |
|---|---:|---:|---:|---:|
| Hash-ordered reference | 48 | 0 | 1 | 0 |
| Additional disagreements | 47 | 6 | 0 | 0 |
| Other pairs | 625 | 28 | 17 | 0 |
| All source pairs | 720 | 34 | 18 | 0 |
| All after retaining the first source per map | 693 | 34 | 13 | 0 |

Three tasks have two source texts with identical mapped bytes, leaving 157 task-specific maps. Each such pair also has identical final layouts and periods. Filtering the original samples to the first representative per map leaves 0 reversals in 46 reference pairs and 6 in 45 directed pairs. No pair is redrawn. The directed rate is unsuitable as a population estimate. Pairs on a task share circuits.

## Evidence and replay

The preliminary mapped reports flagged 15 electrical limit violations in eight candidates, all from `p6v3` or `p6v4`. The [timing table](records/timing.csv) retains the counts as `mapped_limit_violations`. No policy picked an affected candidate. We kept each candidate for placement under the registered rules. All routed reports had zero limit violations.

The [frozen population](https://github.com/nazeeh111/Silicon-Verdict/commit/070fcc4c2c9e00833c2f314d4c8bb37c92970e68) and [mapping archives](forecast.md) precede the [choice commit](https://github.com/nazeeh111/Silicon-Verdict/commit/8bb7b374e8ffb570d7c4b1c0c9897329d9b5bb0c). The [placement code](https://github.com/nazeeh111/Silicon-Verdict/commit/d1498b89119f705f129d2e39bc104a574948a95e) rebuilds every mapped netlist byte for byte before running either assignment. Each source, its mapped circuit and both routed circuits were checked against an independent arithmetic reference over all 16,777,216 binary inputs under the specified register and reset conditions. The two sides must also pass the endpoint, clock tree, extracted parasitic, connectivity, antenna and route checks. These checks cover the isolated block. They do not establish foundry sign-off, board behavior, energy or manufacturing yield.

| Magnitude pair indices | Public run | Reports for all 40 sources |
|---|---|---|
| 0 and 1 | [52038230324](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52038230324) | [a596110f00e8](https://github.com/nazeeh111/Silicon-Verdict/tree/a596110f00e84fcd9475f567ec47a7dd8e6894a9/audit/sparse/records) |
| 2 and 3 | [52038243048](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52038243048) | [f5476642352c](https://github.com/nazeeh111/Silicon-Verdict/tree/f5476642352c0513e13a22d72160ee9e9864316e/audit/sparse/records) |
| 4 and 5 | [52038253938](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52038253938) | [80ff0ad1590e](https://github.com/nazeeh111/Silicon-Verdict/tree/80ff0ad1590e30d84180f00237aa610efe878108/audit/sparse/records) |
| 6 and 7 | [52038265261](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52038265261) | [a8e7f4dd18ee](https://github.com/nazeeh111/Silicon-Verdict/tree/a8e7f4dd18ee2b965cabe4a4511f5e631cee8352/audit/sparse/records) |

Use Python 3.12 or later from the repository root. The first three commands work offline. Run the last two for the complete public artifacts, or omit `--fetch` if the pinned Git objects are already local. The raw pass can take much longer than verification of the compact records.

~~~sh
python3 -Bu -m benchmark.sparse.polarity.score
python3 -Bu -m benchmark.sparse.polarity.verify_results
python3 -Bu -m unittest -v benchmark.sparse.polarity.test_results
python3 -Bu -m benchmark.sparse.polarity.evidence --raw --fetch
python3 -Bu -m benchmark.sparse.polarity.placements --raw --fetch
~~~

The scorer rebuilds the votes, qualifications and all output tables. The checker independently verifies the regression equations and choices, recovers the 960 periods from stored setup slacks, counts reversals and evaluates the sensitivity certificates. Failed or incomplete tasks cannot earn credit through a substitute. The [48-task extension](remaining/plan.md) has its own freeze and analysis.
