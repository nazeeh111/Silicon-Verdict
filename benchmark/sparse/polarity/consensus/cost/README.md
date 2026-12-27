# What does each search cost to trust?

**A higher hit count can miss more costly mistakes.** At a common limit of two distinct mapped netlists per task, each search requests 148 layouts, counting two pin assignments per netlist. Counting each distinct pair once gives 25 reversals for Scenarios versus 24 for Margin. The modeled period penalty exposed by those pairs totals 1,074.267 versus 1,104.171 ps. **Margin finds 29.904 ps more.** A per-netlist timing shift of just $14952/19$ fs (about 0.787 ps) suffices for a tie. Under the full three nominations per task the direction changes.

This is [retrospective](plan.md). All [timings](../records/timing.csv) and [lists](../pairs.csv) were known before the cost analysis. Each score asks how much slower the mapped winner of a two-source comparison became after routing at the typical corner, taking the worse pin assignment. A larger score means a search exposed more delay across separate decisions. It is neither a circuit speedup nor the loss of the [ten-way selection](../). Qualification and the lists stay fixed throughout.

[All budgets and curves](report.json) · [Distinct pairs](distinct.json) · [Distinct-pair sensitivity](impact.json) · [Proof and checker](method.md) · [Offsets attaining the first full-list tie](tie.json)

## Same number of source comparisons

For each task and search keep all three ranked pairs. Include zeros in the mean. The layouts column estimates demand if one reused the two physical implementations of each mapped netlist within a task. In the actual study we built all 740 layouts. These are estimates from static timing.

| Search | Pairs | Flips | Layouts | Total ps | Mean ps | Largest term ps | Total without largest ps |
|---|---:|---:|---:|---:|---:|---:|---:|
| Scenarios | 111 | 56 | 320 | 2,280.863 | 20.548 | 111.094 | 2,169.769 |
| Margin | 111 | 48 | 360 | 1,875.883 | 16.900 | 111.094 | 1,764.789 |
| Simulation | 111 | 14 | 360 | 495.404 | 4.463 | 75.607 | 419.797 |
| Reference | 111 | 6 | 362 | 214.415 | 1.932 | 72.518 | 141.897 |

The Scenarios minus Margin difference is +404.980 ps. Omitting one magnitude family at a time leaves +91.676 to +430.955 ps. Family 6 alone accounts for 313.304 ps of the difference. These checks describe a finite, related set.

## Same maximum number of netlists

Read nominations in rank order. Accept a pair if its new netlists fit the per-task cap. Do not refill from outside the original three. The entries below are the total for all accepted source pairs, in ps. Shared sources can occur more than once. The software counts actual layouts and pairs separately at every cap.

| Cap | Scenarios | Margin | Simulation | Reference |
|---:|---:|---:|---:|---:|
| 2 | 1,103.118 | 1,175.899 | 116.496 | 116.470 |
| 3 | 1,757.677 | 1,374.578 | 116.496 | 188.988 |
| 4 | 2,192.871 | 1,720.441 | 195.777 | 117.750 |
| 5 | 2,280.863 | 1,830.394 | 313.035 | 190.268 |
| 6 | 2,280.863 | 1,875.883 | 495.404 | 214.415 |

An earlier accepted pair can displace a later one. A larger cap need not increase this total. For example Reference exposes less at four than at three. Both lists below use the same upper limit. Only the first row also matches the actual layout count and the number of distinct pairs.

For the following **additional** check, collapse repeated oriented netlist pairs within task after applying the cap. This differs from discarding every pair with a non-leading source label. At two netlists only the first distinct pair survives on each task. The difference column uses Scenarios minus Margin.

| Cap | Layouts S / M | Pairs S / M | Flips S / M | Difference ps | First tie ps |
|---:|---:|---:|---:|---:|---:|
| 2 | 148 / 148 | 37 / 37 | 25 / 24 | −29.904 | 0.786947 |
| 3 | 200 / 184 | 70 / 57 | 39 / 30 | +340.191 | 8.780658 |
| 4 | 268 / 282 | 85 / 78 | 49 / 38 | +429.522 | 11.023900 |
| 5 | 312 / 332 | 104 / 100 | 52 / 43 | +407.561 | 9.710214 |
| 6 | 320 / 360 | 106 / 107 | 52 / 45 | +362.072 | 7.876957 |

## Uncertainty in the full source lists

Each mapped netlist has one shift bounded by the given radius. The same value applies to every use of that map in the task. Maps on different tasks can move separately. Hold mapped preferences fixed. For comparison, the final column cancels common source nominations and then permits a new shift on each remaining occurrence, even when the map repeats. The table gives closed ranges of the total difference in ps.

| Maximum error ps | Shared by netlist | Independent occurrences |
|---:|---:|---:|
| 0 | [404.980, 404.980] | [404.980, 404.980] |
| 1 | [358.980, 451.352] | [356.980, 453.352] |
| 2 | [313.086, 499.352] | [309.086, 503.352] |
| 5 | [168.958, 644.258] | [158.958, 648.642] |
| 10 | [−74.749, 909.841] | [−94.749, 914.225] |
| 25 | [−837.379, 1,705.074] | [−921.338, 1,709.458] |

The exact first tie for the total is $25328/3$ fs or about 8.443 ps, compared with 5.1175 ps for the [strict count](../ordering/). The statistics can give different answers under the same box. No measured distribution selects a radius.

## Repeat the calculation

From the repository root with Python 3.12 or later, run the following commands. Only the last needs a separate tool, Z3 on PATH. All evidence is in the checkout.

~~~sh
p=benchmark.sparse.polarity.consensus.cost
python3 -Bu -m "$p.envelope"
python3 -Bu -m "$p.check"
python3 -Bu -m "$p.distinct"
python3 -Bu -m "$p.impact"
python3 -Bu -m unittest -v "$p.test_cost"
python3 -Bu -m "$p.challenge"
~~~

The second reader checked the full-list curves at 304 local knots, requiring a common attaining branch on each interval. All 74 real counterexample queries were unsatisfiable. The separate small-case tests compare with enumeration and challenge the checker with incorrect knots, a fabricated tie and altered accounting.
