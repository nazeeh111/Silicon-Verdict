# Testing all 43 unresolved inputs

**All 43 orders can now be classified inside the same model.** The [original table](README.md) records what the registered method achieved. We inspected the unresolved margins before [specifying this refinement](https://github.com/nazeeh111/Silicon-Verdict/blob/11641c11c534722d978c8c74cb62041b45a160be/manufacturing/toggles/shared/refinement.md). The follow-up uses every open input at one percent, with no change to the uncertainty set.

| Assignment | Previously open | New stable | New reversals | Stable of 65,536 | Reversible of 65,536 | Still open |
|---|---:|---:|---:|---:|---:|---:|
| Mixed | 18 | 9 | 9 | 64,860 | 676 | 0 |
| Swapped | 25 | 11 | 14 | 64,631 | 905 | 0 |

Each column of final decisions is about individual launches. A different perturbation is allowed to witness each reversal. For the separate problem of picking one layout on the fixed uniform workload, West is still guaranteed under the shared one-percent box. These are conditional statements about a translated, printed capacitor network. Physical covariance, energy, speed and yield are unmeasured.

## What made the difference

On the nominal loser, move the free voltages to their true perturbed minimizer. Apply the same displacement on the winning layout as a feasible trial. This can only reduce the calculated advantage. In the difference, the first-order terms in the displacement cancel by nominal stationarity. Most of the remaining quadratic terms are small because matching weights are close. See the [derivation](refinement.md).

We solved the nominal systems exactly. A maximum principle followed by three row bounds enclosed the displacement. We minimized the resulting quadratics over the two perturbation endpoints and all allowed displacements, including interior minima. We also intersected with the prior lower bound component by component. The direct upper bound came from a feasible error in the direction opposite the nominal margin gradient. No recentering or subdivision was needed.

For Mixed word 60,018 the first reported interval crossed zero. The new lower bound is at least $1.81742510\times10^{-5}$ fF. For Swapped word 38,058 the feasible shared pattern makes the formerly positive margin at most $-3.27683319\times10^{-5}$ fF. Each margin is nominal loser minus nominal winner, including the changed shunts. The sign of a near-zero modeled difference can be definite even though no measurement resolution has been established.

## Independent arithmetic

The [second reader](verify.py) uses standard-library integers and approximate trial voltages scaled by $10^{18}$. It selects the affected islands by endpoint reachability. It computes scores and current residuals directly from branches. Let $a_i$ be the terminal anchor weight and $h_i$ the residual at free vertex $i$. An approximate trial score $F$ encloses the true minimum in

$$
\left[F-\sum_i h_i^2/a_i,\ F\right]
$$

because the anchored matrix dominates the diagonal of anchor weights. This verifies the nominal order and each feasible upper witness even when the iterations have stopped short of exact balance.

For a lower certificate let $M_i$ bound displacement from each approximate loser voltage. Include $|h_{L,i}|$ in the forcing bound, round upwards, and intersect eight row updates. In the transfer formula use approximate drops. Subtract $2\sum_i |h_{L,i}-h_{W,i}| M_i$ for the missing cancellation. With $D_e$ the cap for a drop and $q,\alpha,g$ from [the formula](refinement.md), subtract the conservative edge penalty

$$
r|g_e|+2r|\alpha_e|D_e+(1+r)\max(0,-q_e)D_e^2.
$$

The second reader obtained the same 43 decisions without using the reported lower endpoints to infer a sign. It checks the original cohort, endpoint order, direct witness feasibility and agreement with the published nominal and perturbed margins. Tests enumerate 243 parameter settings on an anchored pair with two unmatched branches. They also cover zero iterations, an interior minimum, a missing anchor and damaged witness data.

## Reproduction

| Assignment | Byte-loaded signals | Bounds and feasible errors |
|---|---|---|
| Mixed | [81,972 monitored bits and 288 readback checks](mixed-signals.json) | [18 cases](mixed-refined.json) |
| Swapped | [113,050 monitored bits and 400 readback checks](swapped-signals.json) | [25 cases](swapped-refined.json) |

Each entry records outward endpoints in units of $10^{-13}$ fF. In a perturbation string, minus, zero and plus set the multiplier to 0.99, 1 and 1.01. Keys have the same order as the [original endpoints](README.md). Canceled terms may use multiplier one. The registered status streams are untouched.

~~~sh
python3 -Bu manufacturing/toggles/shared/verify.py
python3 -Bu -m manufacturing.toggles.shared.refine
python3 -B -m unittest -v manufacturing.toggles.shared.test_variant
~~~

Run at the repository root with Python 3.12 or later. After the [pinned gates](../shift/inputs.md) and Icarus are available, run the following to compare every bit from the independent byte-loading bench with the original packed logic planes.

~~~sh
python3 -Bu -m manufacturing.toggles.shift.gateproof --fetch
python3 -Bu -m manufacturing.toggles.shared.traces --simulate
~~~
