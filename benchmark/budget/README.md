# A fair second mapping

When the first choice is Signed, which second source merits an expensive technology mapping? This study fixed two distinct RTL sources per policy and task. The smaller ideal-wire mapped period chose the source to deploy. An exact tie kept Signed. The cost is the larger typical required period over two routed bus orientations. Regret is 100 times the excess over the best of nine routed alternatives divided by that best cost.

The [first 32 tasks](../unmapped/) were known before [this registration](plan.md). The other 88 are the exact complement of the original frame of 120 odd coefficient pairs between 33 and 63. They need not represent arbitrary arithmetic. Two separate 44-task batches cover that complement. No measured silicon was used. Mapping count does not include time spent on program generation, compilation, proof, or scoring.

## Keep the original failure

**The prespecified 88-task result is withheld.** Of 1,584 routed assignments, 1,583 finished. The right-side Digits route on `k33x49` reached its 600 s allowance. Its left side already required 2,772,161 fs, above the best available two-sided cost of 1,669,498 fs for Skew. Both primary policies selected Signed on that task. The [original table](records/outcomes.csv) and [score](records/holdout.json) preserve the missing side.

The [recovery protocol](repeat.md) increased only the OpenROAD time allowance to 2,400 s. The [isolated repeat](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49457053475) recovered 2,846,355 fs on the right, leaving the prior minimum unchanged. Use the [supplementary table](records/blue/repeat/complete.csv) and [score](records/blue/repeat/sensitivity.json) for that separate comparison.

| Selection strategy | Maps | Original 87 complete tasks, mean regret | Supplementary 88, mean regret |
|---|---:|---:|---:|
| Signed only | 1 | 4.114% | 4.190% |
| Signed and Conventional | 2 | 3.243% | 3.329% |
| Signed and Learned | 2 | 2.211% | 2.309% |
| Signed and Analytic | 2 | 1.478% | 1.583% |
| Minimum ideal timing across nine labels | 9 | 0.148% | 0.146% |

The conventional policy used [historical results](records/conventional.json) to order eligible partners before seeing these timings. Joint was first. In the supplementary analysis, Learned lowered regret relative to that policy by 1.020 percentage points on average. It won 15 tasks, tied 71 and lost two. Only 17 final choices differed in RTL. Learned fell back to the conventional partner on 59 tasks because its proposed source duplicated Signed. The paired 10,000-resample percentile interval for Learned minus Conventional was [−1.668, −0.466] percentage points. Dropping one task at a time yielded [−1.064, −0.875]. Its worst adverse difference was 2.833 points on `k35x53`.

Analytic was a stronger comparator at the same mapping allowance. Learned had **0.725 percentage points more regret** than Analytic, with 15 wins, 57 ties and 16 losses. The best reference by observed mean is a descriptive result. It became the primary baseline for the [next prospective study](../gain/plan.md) on disjoint coefficient pairs.

The 792 labels correspond to 670 RTL programs and 664 mapped graphs. Exactly 306 labels carried an ideal electrical flag, and zero tasks had nine alternatives clear of all applicable ideal and routed flags. The cost tables describe compiler decisions. They cannot establish readiness, generalization to other processes or a physical speed advantage. The [sensitivity study](../sensitivity/) separates resampling from bounded error in the model itself.

## Reproduce

Run from a full Git checkout with Python 3.12 or later. Each command is a separate process because the generator imports the original method definitions.

```sh
python3 benchmark/budget/test_budget.py
python3 benchmark/budget/study.py
python3 benchmark/budget/completed.py
```

Use `--raw` for cached native reports or `--fetch` for public evidence branches with the last two commands. [Programs](records/programs.json) · [Two-source decisions, amber](records/amber/partners.json) · [Two-source decisions, blue](records/blue/partners.json) · [Build records](records/receipts.json)
