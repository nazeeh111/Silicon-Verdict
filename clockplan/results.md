# Should the next test retain the best first setting?

**Sometimes retaining the best setting sharply reduces coverage.** In the typical-corner model of the stage 108 adders, the best pair covers 1 in 128 uniform inputs. Keeping any optimal first request limits the pair to 129 in 8,388,608. The ratio is exactly 65,536 / 129, or about 508. Both plans cover two representative cases, so a simple case count hides the difference.

[Inspect a retained setting](https://nazeeh111.github.io/Silicon-Verdict/clockplan.html) · [Run the planner](README.md) · [All choices](outcomes.json) · [Enumeration of optimal first settings](existing.json)

This is a retrospective analysis of published setup models. We selected the questions after seeing timing results. Neither period separation nor a setup violation is an observed pass or failure. No chip, FPGA, tester or power instrument was used in this comparison.

## Two competing plans for the same calibration budget

Use the [two lane orders](../asic/carrytile/early/outcomes.md) with the arithmetic connection at stage 112 and the bypass at stage 108. Hold the corner at typical. Keep the whole bypass and the unrestricted control requirements. Require opposite leaders, an exposed result transition on each lane, and an observable missed write. Count every ordered pair of 32-bit operands and every starting carry once. That is 2⁶⁵ inputs. Each class supplies a representative input and a weight. The class partition and timing thresholds come from the same public archive in both arms.

At any one request, the same period must work for both lane assignments. With more than one, each assignment can take a different member of the selected set, including for the same input. A case earns its weight **only after both assignments have a setting**.

| Plan | Example periods in ps | Share of all inputs |
|---|---|---|
| One setting | 47,901 | 1 / 8,388,608 |
| Keep 47,901 and add one | 47,901 and 48,230 | 129 / 8,388,608 |
| Replace both | 44,815 and 45,202 | 1 / 128 |
| Optimize three together | 44,815, 45,067 and 45,351 | 3 / 256 |

The best single setting covers one class, starting carry zero and carry length 20. All 64 best single values are in the inclusive range from 47,869 to 47,932 ps. All yield the same optimum when expanded to two. Even allowing both settings to move while preserving the original **case** leaves the same upper bound. The best free pair relinquishes that case. The contrast measures a tradeoff between continuity and weighted coverage. A replication study may reasonably prioritize continuity.

An [independent enumeration](existing.py) separates all 3,268 useful integer periods by which windows they satisfy. It considers 65 membership patterns and 2,138 attainable pairs of patterns, including repeats when they represent distinct periods. Four pattern pairs attain the free maximum. A setting outside all useful windows can never help. The search checks case retention and setting retention separately. This makes the conclusion independent of how the first tie is resolved.

The maximum clock error preserving the free pair's score is ±26.802 ps. Retaining 47,901 ps trades coverage for a different limit of ±56.332 ps. These are bounds in the stated setup model. The experiment does not estimate a failure rate or a calibrated jitter distribution.

## Does the effect persist elsewhere?

| Panel | Candidate cases | Individually possible | Distinct ordered window lists among those | Settings needed for all possible cases |
|---|---:|---:|---:|---:|
| Adders, bypass at 108 | 268 | 29 | 26 | 19 |
| Adders, bypass at 112 | 264 | 11 | 11 | 14 |
| Feedback, Binary and Skew | 818 | 256 | 8 | 5 |
| Feedback, Signed and Direct | 818 | 48 | 1 | 3 |

Both adder panels weight the same full population. Their class partitions differ because the nominated output bits can change. The second panel uses the original stage 112 pickoff in the paired intervention. The best two- and three-setting plans for it both reach 1 in 4,096. The four-setting plan reaches 129 in 524,288. The largest adder discrepancy is specific to the stage 108 model.

The [feedback circuit](../asic/fourway/observability.md) implements a different recurrence. Use all 818 supported word and bit probes, drawn from 626 distinct words. They came from screening 65,536 input words for single-bit launches and shared path support. The denominator is the supported probe list. Each case needs all four copies per layout of the two methods being compared. The two assignments must share one period per corner and all three corners must succeed. A reversal is not required. We use the larger control ceiling across the assignments. The held word is the intermediate state of the recurrence. These source rows provide no matched hold check, so this panel uses the explicit setup-only option. It would be blocked under the default rule.

| Distinct periods allowed | Binary and Skew | Signed and Direct |
|---:|---:|---:|
| 1 | 0 | 0 |
| 2 | 0 | 0 |
| 3 | 224 | 48 |
| 4 | 224 | 48 |
| 5 | 256 | 48 |

One more period after the third earns zero. Two more earn 32 Binary and Skew cases. The 256 cases have only eight distinct window lists. None of these counts estimates the number of independent hardware replications.

### Two comparison rules

The [replay](study.py) tries two additional policies at every budget. The first greedily maximizes newly completed weight, then newly hit window weight, then chooses the smallest candidate right endpoint. The second optimizes the sum of hit window weights exactly. Each condition contributes separately in that objective. Both plans are then scored under the complete-case rule.

| Stage 108 budget | Complete-case optimum | Greedy | Optimize individual windows |
|---:|---:|---:|---:|
| 1 | 1 / 8,388,608 | 1 / 8,388,608 | 0 |
| 2 | 1 / 128 | 129 / 8,388,608 | 1 / 128 |
| 3 | 3 / 256 | 1,035 / 67,108,864 | 1 / 128 |
| 4 | 98,305 / 8,388,608 | 259 / 16,777,216 | 3 / 256 |

The two comparison rules match the exact complete-case score on **all the tested budgets for the other three panels**. This is an adverse case for incremental selection. It cannot establish a population-wide advantage for this algorithm or any design method.

[Follow one input back to the raw reports](reports.md). The additional digital test checks every one of the 29 individually possible stage 108 cases and 49 timing-qualified cases with hidden writes.

## How the planner proves its claims

Use integer femtoseconds throughout. Let F be the maximum requirement of the faster copies and required controls, and S the minimum requirement of the slower copies. Each threshold can move by up to A and each delivered request by up to J. To meet every early threshold and miss every late threshold, a request t has to satisfy

$$
F+A+J \leq t \quad\text{and}\quad t < S-A-J.
$$

In this study A and J each equal 25,000 fs. The second inequality is strict, so the largest allowed integer is S − A − J − 1. Intersect windows for runs sharing a clock and round inward to the actual grid. All calculations use the maximum against the minimum across copies. Overlapping copies, missing control data, hidden missed writes, and an empty window cannot justify a strict direction.

For full coverage, take the first right endpoint, drop every interval it hits and repeat. The triggering intervals are pairwise disjoint. No point can cover two of those witnesses. Taking their right endpoints hits all intervals, so the lower and upper bounds agree. With fixed settings, first remove only the obligations they satisfy.

For a restricted budget the [primary search](solve.py) branches at the earliest remaining deadline. A useful point before that deadline can move right to it without losing any hit. If no point is taken there, each case needing that deadline must be dropped. Taking it removes all windows that contain the point and pays a case only after its last window is gone. The solver merges identical remaining lists and memoizes them with the remaining budget. It prefers the smallest number of settings on a score tie, then maximizes the tolerable clock error at that score and count. Feasible windows can only shrink as the error grows, so adjacent integer bounds suffice. It returns one deterministic schedule among ties.

The [second search](audit.py) computes the lane decisions independently and branches on sets of cases. If a proposed roster contains more disjoint intervals than the budget, at least one owner must be absent. Branch on those omissions until a feasible upper witness or a contradiction is reached. This checks the best weight, smallest number of settings and next-femtosecond boundary. Both searches share the CSV parser. A third check enumerates endpoint membership combinations on the four reported panels. The tests also enumerate small grids directly.

**Scaling limit.** Exact grouped selection can be exponential. To see the obstruction, give each vertex of a simple graph a different programmable period. Give each edge a unit-weight case requiring its two endpoint periods as singleton windows. With k settings, at most k(k−1)/2 cases can be earned. Equality holds exactly when the selected vertices form a k-clique. A large number of repeated windows can therefore be much easier than a smaller heterogeneous panel. There is no runtime guarantee for arbitrary inputs.

### Related work

Optimizing test frequencies has a substantial history. [Kampmann et al., ATS 2015](https://doi.org/10.1109/ATS.2015.26) consider frequency selection for hidden delay faults and timing-aware pattern generation. [Brank and Hočevar, 2026](https://arxiv.org/abs/2611.34089v2) establish concavity for the objective that awards each hit interval independently. The grouped score above awards all the weight only when every required interval has a hit. Its marginal gains can increase. The feedback example shows exactly where the single-interval argument stops applying. These citations motivate the distinction and do not establish scientific priority.

### Reproduce

From the repository root with Python 3.12 or later, run

~~~sh
python3 -B -m clockplan.study
python3 -B -m clockplan.existing
python3 -B -m clockplan.package --exercise
python3 -B -m unittest discover -s clockplan -t . -v
~~~

[The adder archive](../asic/carrytile/early/analysis/) includes the raw timing checks and pinned derived tables. The feedback adapters use [the frozen support and query records](../asic/fourway/records/). The app includes derived examples to enable offline replay. Those examples, the corner choices and the model errors are known. A prospective lab run still needs a predeclared roster, independent stimulus validation, timing and hold signoff, calibration, matched controls, environmental records and explicit equipment approval.
