# Choosing a four-term accumulator before routing

**Later transfer test.** On [64 four-tap filters](../fir/) the same frozen correction made nine decisions costlier and two better. The two experiments have different candidate sets and functions.

The correction changed **four of 24** frozen choices. All four had lower worst-case setup loss in the routed model. This is a small, related-family test of a prediction policy. It cannot tell us whether a faster model result survives fabrication.

[Interactive decisions and uncertainty](https://nazeeh111.github.io/Silicon-Verdict/choice/) · [Plan](plan.md) · [Forecast before routing](forecast.md) · [Task decisions](records/tasks.csv) · [All periods](records/timing.csv) · [All pair comparisons](records/pairs.csv) · [Uncertainty bounds](records/intervals.csv) · [Summary](records/summary.json)

## What changed

Each circuit sums four bytes, with zero, one or two inputs formed by a bitwise AND of two bytes. Each task specifies how to complement the three original terms. The fourth byte is new. Fit a correction on 198 three-term sources, then lock all decisions before routing a single four-term candidate. The [published freeze](https://github.com/nazeeh111/Silicon-Verdict/tree/cb553b0fd4b65b3f2824a6cedb12e2eb58763729/benchmark/sparse/accumulate) includes the decisions, all aliases and the trained coefficients.

The 190 distinct sources represent 173 different mapped netlist files when counted within task. All 380 placements passed both the physical checks for these model blocks and the logic checks. No task was removed. For each pin assignment and library corner, recover a required setup period from the lowest of ten setup slacks. In each of these six settings subtract the fastest period available on the task. A decision pays its largest such difference, called **loss** below. All columns of times in the next two tables are in ps. A smaller loss is preferable.

| Task | Mapped choice | Fitted choice | Mapped loss | Fitted loss | Reduction | Least possible loss |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| a0m3 | Generate | Majority | 75.647 | 28.383 | 47.264 | 28.383 |
| a1m0 | Compatibility heuristic | Split | 134.827 | 42.292 | 92.535 | 37.493 |
| a2m4 | Balanced | Majority | 86.846 | 57.635 | 29.211 | 45.153 |
| a2m7 | Balanced | Split | 51.090 | 40.672 | 10.418 | 30.024 |

The primary total fell from 625.628 to 446.200 ps, an equally weighted mean decrease of **7.476 ps** across all 24 tasks. One task, a1m0, accounts for over half of that decrease. The means after dropping the entire zero-, one- and two-product groups in turn are 8.260, 5.431 and 8.737 ps. These are three descriptions of a finite panel. Reused logic and shared timing contexts make independent-sample inference inappropriate.

| Frozen rule | Mean loss | Worst loss | Mean excess over oracle | Oracle choices | First in every setting | Loss > 50 ps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Least area | 179.717 | 374.735 | 166.450 | 1 | 1 | 22 |
| Mapped among six conventional | 27.064 | 107.643 | 13.796 | 15 | 10 | 5 |
| Direct | 197.921 | 374.735 | 184.653 | 1 | 0 | 23 |
| Fitted, penalty 1/256 | 18.592 | 57.635 | 5.324 | 17 | 12 | 3 |
| Fixed penalty 1/16 | 20.995 | 75.647 | 7.728 | 16 | 12 | 5 |
| Mapped | 26.068 | 134.827 | 12.800 | 16 | 12 | 6 |
| Mapped among six plus Sparse | 20.745 | 86.846 | 7.478 | 17 | 12 | 4 |
| Unit-delay settling | 120.618 | 278.820 | 107.351 | 3 | 0 | 17 |

The oracle is one fixed implementation chosen with all six outcomes available. It pays 318.421 ps in total. A rule can achieve this minimum on a task without placing first everywhere. Both primary policies led in all six contexts on 12 tasks. The count of minimax choices rose by just one. The newly chosen circuits are all conventional designs. This comparison tests the selector. It gives no basis for claiming a model-generated circuit generally beats expert RTL.

## Ordering and uncertainty

Of the 72 hash-selected reference pairs, 15 reversed order between ideal mapped setup and the slower routed typical side, 55 kept order and two tied. Of the 72 pairs selected for a disagreement between unit delay and mapping, 20 reversed and 52 kept order. There were 122 reversals, 511 preservations and 31 ties in all 664 within-task pairs. **No reversal exceeded 50 ps in both stages.** The two panels answer different sampling questions. Multiple pairs share the same circuits.

The [sensitivity supplement](sensitivity.md) was fixed after the routing jobs started, before reading their periods. Use the same perturbed timing table for the two policies. The [attainment certificates](records/certificates.json.z) give the error signs that realize both extremes. Each row below gives a sharp interval in ps for the mean reduction. The errors are hypothetical radii. They carry no probability or confidence level.

| Radius per period | Independent across settings | Same error for a source everywhere |
| ---: | ---: | ---: |
| 0 | [7.476, 7.476] | [7.476, 7.476] |
| 2 | [6.335, 8.643] | [6.502, 8.476] |
| 5 | [4.505, 10.394] | [5.002, 9.976] |
| 10 | [1.172, 13.077] | [2.593, 12.476] |
| 25 | [−7.881, 20.189] | [−6.046, 20.189] |
| 50 | [−18.860, 28.840] | [−18.860, 28.840] |

On these four tasks every source has its own mapped file. Tying errors for identical mapped files therefore has no effect. The two intermediate assumptions are included in the download. At ±25 ps even the fully shared variant permits a negative mean difference. No electrical accuracy for either hypothetical radius is assumed.

## Continuous sensitivity after scoring

After evaluating the registered grid we asked where the lower bound on the **mean** difference first reaches zero. At every radius, opposite effects on the same source and setting must use exactly one offset. The [piecewise calculation](envelopes.py) and [independent check](test_envelopes.py) give the following results. These are exact breakpoints of the model built from the reported integer times. Rounding here describes the calculation only. Device precision remains unknown.

| Setting errors within each source | First possible mean tie in ps | Approximation |
| --- | ---: | ---: |
| Separate in each setting | 167409 / 14000 | 11.958 |
| Shared across pin assignments at each corner | 167409 / 14000 | 11.958 |
| Shared across corners at each pin assignment | 210339 / 14000 | 15.024 |
| Shared in all six settings | 210339 / 14000 | 15.024 |

For each candidate witness of one choice, take the minimum of the affine comparisons to all witnesses of the other. Lines of equal slope collapse to the one with the smallest intercept. There are at most three slopes, 0, 2 and 4. First split the radius axis at every intersection within a witness. On any resulting interval each witness is a line. To find the maximum over witnesses, keep the largest intercept at each active slope, split again at crossings and retain the upper line. Swap the two choices and negate to get the lower bound. This yields 226 segments across the four changed decisions, two endpoints and eight ways to share offsets. A single sign vector attains each segment. Ties can admit several vectors.

Sum the four lower bounds on their common intervals. The 20 unchanged choices contribute exactly zero throughout. The first zero of this continuous piecewise linear sum is the first mean tie because tasks can be perturbed independently. The exact root need not lie on any individual task's quarter-femtosecond grid. The zero-error result is preserved in the [original evaluation](https://github.com/nazeeh111/Silicon-Verdict/tree/badf401bedd3f34ee395ae2c3453010561d13c26/benchmark/sparse/accumulate).

~~~sh
python3 -Bu -m benchmark.sparse.accumulate.envelopes
python3 -Bu -m unittest -v benchmark.sparse.accumulate.test_envelopes
~~~

[Compressed segment records](records/envelopes.json.z) use zlib over UTF-8 JSON. Coordinates are quarter fs. The segment value equals `base + slope × radius`. Adjacent segments agree at a shared endpoint. Signs are indexed in lexicographic order by the product of the source or mapped identity with the setting group.

## Reproduce

From the root with Python 3.12 or later, the first three commands need no network. The tests include a second calculation of every choice from the ten slacks, a forced failure on an unchosen circuit, and an independent upper bound compared with each signed witness.

~~~sh
python3 -Bu -m benchmark.sparse.accumulate.placement
python3 -Bu -m benchmark.sparse.accumulate.score
python3 -Bu -m unittest discover -s benchmark/sparse/accumulate -t . -v
python3 -Bu -m scripts.temporary_replay accumulators
python3 -Bu -m scripts.temporary_replay accumulator-routes
~~~

The last two commands check the [mapping](https://github.com/nazeeh111/Silicon-Verdict/tree/0622bbb50bcdb6693904bea7a3424d7343156dd7/audit/sparse/records) and route reports in disposable Git object stores. [Archive identities](records/index.json) bind the compact projections. Counts below are distinct sources. Each was routed twice.

| Products | Sources | Linux run | Archived reports |
| ---: | ---: | --- | --- |
| 0 | 56 | [51929738355](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51929738355) | [Batch A](https://github.com/nazeeh111/Silicon-Verdict/tree/1bdb3a0bce35e3425e2eb467fccaf01cca64e809/audit/sparse/records) |
| 1 | 64 | [51929796306](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51929796306) | [Batch B](https://github.com/nazeeh111/Silicon-Verdict/tree/91feaf4df1b8b0465e9706ad525edd6a11a4eb73/audit/sparse/records) |
| 2 | 70 | [51929861297](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51929861297) | [Batch C](https://github.com/nazeeh111/Silicon-Verdict/tree/d6d1e17e9f9f87759c1037fb260894ff857a3b7a/audit/sparse/records) |

The output concerns the bare, isolated digital blocks under a single routing recipe. No hardware has been measured in this study. A future physical test needs a separately frozen prediction, calibration, suitable equipment and approval before fabrication.
