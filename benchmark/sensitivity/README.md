# How much timing error can change the compiler comparison?

**A 2% residual error per implementation cannot remove the learned rule's lead over the analytic rule on these 24 functions. A 2.5565% error can.** At that radius it takes changes on every one of the 21 functions where their selected graphs differ. At 5% eleven functions suffice. The all-nine mapped selector remains ahead of the learned compiler at 2%. This is a stress test on simulated ASIC layouts. No error rate has been inferred from a wafer.

[Plan and proof](plan.md) · [Original routed costs](../unmapped/records/outcomes.csv) · [Full intervals, identities and witnesses](development.json) · [Independent enumeration](vertices.py) · [Two-map follow-up](../budget/plan.md)

## What is held fixed?

The selection, forecasts, two orientations and nine candidate labels are fixed. A common chip or environmental multiplier cancels from relative regret. The remaining multiplicative perturbations may move arbitrarily within a box. Two names denoting one mapped graph within a task share its costs. An adversary can change which graph is best. The endpoints include that oracle change.

Contrast is Learned minus the reference in mean excess period, in percentage points. Negative favors Learned. Mapped first pays to map all nine. The first two comparisons involve no fresh mapping to choose the source. The columns give distinct graph choices, the original difference, sharp attainable bounds at ±2%, first integer error in parts per million that admits a tie, and the minimum perturbed functions to reach a tie at ±5%.

| Cohort | Reference | Different | Mean | Bounds at 2% | First ppm | Tasks at 5% |
|---|---|---:|---:|---|---:|---:|
| Ordinary | Analytic | 21/24 | −4.952 | [−8.891, −1.075] | 25,565 | 11 |
| Ordinary | Signed | 8/24 | −2.709 | [−4.213, −1.253] | 37,260 | 6 |
| Ordinary | Mapped | 9/24 | +2.781 | [+1.174, +4.431] | 34,852 | 7 |
| Stress | Analytic | 8/8 | −14.685 | [−19.406, −10.125] | 66,157 | Unreachable |
| Stress | Signed | 1/8 | +0.351 | [−0.180, +0.896] | 13,317 | 1 |
| Stress | Mapped | 1/8 | +0.850 | [+0.327, +1.395] | 32,887 | 1 |

These outcomes were available when the sensitivity method was specified. The stress sample was selected for disagreement. It must stay separate from the ordinary sample. The 288 labels comprise 252 distinct sources and 251 distinct mapped graphs within tasks. For the ordinary cohort, 20 labels differ between Learned and the mapped policy but only nine lead to different circuits. Varying the same graph twice could make such decisions appear far less stable.

## Replay and inspect

Run from the repository root. The first command compares every stored byte with the exact recomputation. The second independently enumerates 219,456 corners of the cost boxes across tasks, comparisons and radii. It checks every supplied witness at each grid point and on both sides of the integer threshold. The third uses all independent bus-assignment endpoints on small panels and checks sparse changes against subset enumeration.

~~~sh
python3 -m benchmark.sensitivity.study
python3 -m benchmark.sensitivity.study --vertices
python3 -m unittest benchmark.sensitivity.test_sensitivity -v
~~~

The graph representatives in each cohort give the bit order for each task, starting at zero. In each probe, high_masks is in the published task order. Its two integers per task describe the lower and upper witnesses respectively. For bit i set, multiply both original periods of graph i by one plus the radius. For a clear bit use one minus the radius. Either period may dominate. Compare the resulting maximum with the minimum over all nine graph assignments. The denominator can change at any radius. The exact_pp pairs give the numerator and denominator of each mean. At the narrower of the two bracketing radii a displayed zero may be a rounded nonzero value.

The registered 88-function follow-up uses the same procedure, with the two-map comparison primary. A missing routed orientation or inconsistent alias withholds that full analysis.

## The two-map trial and its missing assignment

**The original comparison across 88 functions is withheld.** The [public trial](../budget/records/holdout.json) has 1,583 qualified layout outcomes among 1,584 scheduled label assignments. Nine labels on 88 tasks correspond to 670 distinct source programs and 664 mapped graphs within tasks. Aliases share outcomes. The Digits circuit on the right side of k33x49 hit a 600-second timeout. All policy choices in the four contrasts are known. Both paired selectors chose Signed on that task. Across the 88 there are 15 wins, 71 ties and two losses for the learned pair against the conventional pair on the selected costs alone. The complete oracle required for the planned regret score is absent.

The [supplement](timeout.md) was written after inspection of that failure and the complete-case effects, before computing these perturbation results. It asks about the 87 fully observed tasks and about **every possible positive missing period**, conditional on eligibility. No period is imputed. Read the [machine-readable proofs](partial.json) and [independent enumeration](audit_timeout.py). For the first two comparisons, the pair of choices on the incomplete task has the same mapped identity. The contribution is exactly zero even if the best circuit changes.

For the other two comparisons, write L = 2,772,161 fs for the observed side of Digits and B = 1,669,498 fs for the best complete two-sided cost, Skew. The unobserved maximum is at least L. Even if every other cost rises, Digits cannot improve the denominator when (1−e)L ≥ (1+e)B. This holds through 248,254 ppm. At 248,255 ppm any right period in (0,L] permits Digits to win if it falls and all others rise. That threshold concerns the **identity of the oracle**, separate from the much smaller radii at which mean comparisons first become ambiguous.

| Learned choice minus comparator | Mean on 87 (pp) | Paired 95% interval on 87 (pp) | First ambiguous ppm on 87 | Conditional mean on 88 (pp) | Conditional first ppm | Fewest tasks at that ppm |
|---|---:|---:|---:|---:|---:|---:|
| Pair minus conventional pair | −1.032 | [−1.673, −0.473] | 24,470 | −1.020 | 24,470 | 17 |
| One minus analytic | −1.236 | [−2.764, +0.275] | 9,036 | −1.222 | 9,036 | 55 |
| One minus signed | −0.614 | [−1.374, +0.105] | 8,848 | −0.559 | 7,844 | 29 |
| One minus nine-map selection | +3.352 | [+2.337, +4.429] | 30,788 | +3.484 | 31,633 | 46 |

The percentile intervals resample the complete tasks as pairs. They describe variation under resampling this particular remainder of a finite frame. The perturbation intervals instead allow all costs to move jointly within bounds. With 2% error the paired conditional interval is [−1.879, −0.186] pp. At the first ambiguous integer every one of the 17 distinguishable tasks must move. At 5% eight suffice. Single-source Learned remains behind nine-map selection throughout the 2% box. None of these error sizes is calibrated on silicon.

Run the supplement from the repository root. The original complete-table reader must reject the raw CSV. The second command checks required failures including a changed timeout, a made-up period, a different decision and an unsafe radius.

~~~sh
python3 -m benchmark.sensitivity.timeout --vertices
python3 -m unittest benchmark.sensitivity.test_timeout -v
~~~

The supplementary verifier checks 1,369,728 graph corners including each threshold and its preceding integer. On the incomplete task only observed graphs need corner masks under the dominance proof. All nine labels stay in the input. A [separate recovery](../budget/repeat.md) must preserve the original timeout and be reported separately.

## A separately recovered side and the strongest two-map baseline

The [isolated run](../budget/records/blue/repeat/) used the preannounced 2,400 s limit and recovered 2,846,355 fs on the right. Its 2,772,161 fs left side was already above the observed minimum. The [original trial](../budget/records/holdout.json) remains incomplete. In the follow-up **all four contrasts agree exactly** with every rational endpoint, change threshold and minimum task count predicted by the no-imputation argument. We verified the sole replacement, retained the original model choices and enumerated 2,059,776 corners on the separately completed table.

The table below uses the complete follow-up. Charge each strategy two distinct RTL mappings including Signed, let the faster ideal mapping decide, and compare with the best two-placement cost among all nine labels. Analytic had the smallest mean regret. Learned beat the preselected Conventional strategy and lost to Analytic. The identity of the best strategy and the extra comparisons were selected after seeing the follow-up.

| Second strategy | Mean regret (%) | Decisions differing from Analytic | First ppm admitting a tie with Analytic |
|---|---:|---:|---:|
| Analytic | 1.583 | 0 | — |
| Learned | 2.309 | 31 | 9,648 |
| Skew | 2.487 | 40 | 9,321 |
| Conventional | 3.329 | 27 | 26,375 |
| Joint | 3.329 | 27 | 26,375 |
| Binary | 3.638 | 39 | 21,659 |
| Digits | 3.767 | 37 | 24,229 |
| Direct | 4.077 | 35 | 29,260 |
| Shared | 4.098 | 35 | 29,518 |

The nearest challenger by mean need not be the first possible challenger under perturbation. To preserve strict first place, every comparison must have the same sign for every vector of errors. A single attainable tie suffices to lose it. The minimum of these eight radii therefore gives the exact threshold even though the errors in different comparisons share the same costs. At 9,320 ppm Analytic stays strictly ahead of all eight. At 9,321 ppm Skew can draw level by perturbing all 40 tasks on which their decisions differ. This does not estimate a probability of such errors.

[Replayable intervals and attaining assignments](recovery.json) · [Complete follow-up CSV](../budget/records/blue/repeat/complete.csv) · [Subsequent prospective policy test](../gain/plan.md)

~~~sh
python3 -m benchmark.sensitivity.recovery --vertices
python3 -m unittest benchmark.sensitivity.test_recovery -v
~~~
