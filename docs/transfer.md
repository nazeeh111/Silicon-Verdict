# Prospective transfer experiment SV2

The original SV1 selector lost to direct synthesis on the two-task holdout, with mean excess routed period 12.32%. This observation motivates a second test. That holdout is now development data. No SV2 routing outcome was used to define this rule.

Draw 24 ordered coefficient pairs by sorting all distinct pairs of odd integers from 3 through 31 by SHA-256 of `sv2-frame|x|y` in base ten, rejecting both orientations of every SV1 example and retaining only x < y to avoid swapped tasks. Take the first 24. There are no redraws or exclusion of ties. Use the same seven methods, package pins, transition corpus, synthesis, router settings and seed triple as SV1. The sampling unit is the coefficient pair. All tasks share the generator, output modulus and device. The experiment cannot identify a model effect or a general ASIC speedup.

Fit to the eight previous tasks, once, with unit ridge penalty. Model the log routed period ratio relative to direct synthesis as log depth ratio plus a linear residual. Use log ratios of (1 + ticks, depth, gates, LUTs and carries) and indicators of each non-reference recipe. All ratios use the same direct denominator for that feature. For each of the eight training tasks, train on the other seven and record the largest optimistic log-period error over its six alternatives, lower bounded by zero. Let the guard be the median of those eight maxima. Switch away from direct only if the estimated log-ratio plus the guard is negative. This heuristic is deliberately cautious and can abstain on every task. It has no distribution-free coverage claim.

Freeze the frame and all seven relative period predictions per task before routing. Compare the guarded policy to direct, the unguarded refit, the original frozen SV1 weights, smallest LUT count, depth, unit ticks and depth within the conventional subset. Report hindsight optima for all and conventional-only, switches, hit rates with ties, normalized regret per task, medians, worst case and mean. Compute a paired 95% percentile bootstrap over whole task differences with 10,000 deterministic resamples. It describes sensitivity to task mix and ignores population, measurement and model uncertainty. Aggregate over the declared seeds before resampling. Never combine these outcomes with fabricated or FPGA measurements.

## Recorded test

The [preparation run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48937587053) produced 168 feature rows and no routes. The [public forecast](https://github.com/nazeeh111/Silicon-Verdict/commit/13f456666c75af9ff0484e1eef438f79b3f2d3c5) preceded the [Linux evaluation](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48938807417). The evaluator regenerated and compared both committed files before invoking the router. Its five outputs are [archived independently of the Actions expiry](https://github.com/nazeeh111/Silicon-Verdict/tree/461328705e54c7ce53ee507079476c5e2aaa23b2). Run `python3 scripts/transfer_audit.py` from the checkout root to verify the digests, regenerate candidate source, rescore and write supplementary pair and seed tables in `build/transfer-audit/`.

| Decision rule | Switches from direct | Best of seven, including ties | Mean regret | Worst regret | Mean difference from direct, 95% paired interval in percentage points |
|---|---:|---:|---:|---:|---:|
| Direct | 0 | 12 | 4.78% | 19.21% | 0 |
| Original model | 20 | 13 | 4.46% | 21.55% | −0.32 [−4.09, +3.49] |
| Refitted model | 18 | 15 | 3.82% | 21.55% | −0.96 [−4.49, +2.77] |
| Guarded rule | 3 | 13 | 4.46% | 19.21% | −0.32 [−1.19, +0.48] |
| Smallest depth | 18 | 14 | 5.23% | 70.35% | +0.45 [−4.00, +6.13] |
| Fewest ticks | 15 | 13 | 5.16% | 34.56% | +0.37 [−4.08, +5.26] |
| Fewest LUTs | 24 | 8 | 16.37% | 59.71% | +11.59 [+3.30, +20.32] |
| Conventional depth | 8 | 9 | 14.04% | 70.35% | +9.26 [+2.45, +17.70] |

All three learned choices have intervals spanning zero. The maximum refitted loss exceeds the worst direct loss. The conventional-only oracle, allowed to inspect actual routing, incurred 4.25% mean regret. [All estimates](../data/transfer/summary.json), [decisions](../data/transfer/regret.csv) and [seed-level periods](../data/transfer/routes.csv) are available. The bootstrap is descriptive, with no correction for multiple comparisons. Shared recipes and common board settings constrain generalization.

A [supplementary analysis](../data/transfer/sensitivity.json) written after routing found 108 depth-to-route reversals among 337 strict pairs and 167 ties. Six of 16 strict direct-versus-drawn comparisons reversed, with eight ties. The 504 pair comparisons reuse designs. They are distinct from the 504 individual seed runs. The macOS rerun uses the same disclosed frame and recorded [compiler-specific netlist hashes](../data/transfer-macos/). It is a replication check only.
