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
