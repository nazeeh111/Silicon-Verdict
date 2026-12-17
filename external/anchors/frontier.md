# Calibration and scoring can have different errors

**With one gain per device and channel within each stage, a 0.2% error bound permits a reversal only when both stages change.** If calibration errors differ between settings, changing one setting can suffice. The last section gives the counterexample and the minimum comparisons to protect. This is a post hoc study of two policies on the same five external devices. All observations and the original ranking in [the registered evaluation](README.md) are unchanged. [Replaying one gain per device and channel across both stages](gain.md) is the diagonal of the following calculation.

## Model

Preserve the training records and both selected sets. Allow a current gain and a frequency gain for each evaluation device in the calibration stage, and another two gains per device in the scoring stage. Each gain stays fixed across the settings of its stage. All twenty multipliers are in $[0.998,1.002]$. A relative error of either sign is permitted. We give a deterministic sensitivity calculation without an error distribution. No physical specification for a particular tester enters the result.

At a fixed supply the comparison uses $C=|I|/f^2$. A current multiplier $a$ and frequency multiplier $b$ scale $C$ by $a/b^2$. For device pair 07/09 write the ratio of the two cost multipliers as $M(u)$ at calibration and $M(v)$ at scoring, where

$$
M(x) = ((1+x)/(1-x))^3.
$$

The signed coordinates $u,v$ range over $[-0.002,0.002]$ independently. An attainable choice for positive $u$ is current and frequency gains $1+u,1-u$ on 07 and $1-u,1+u$ on 09 at calibration. Use $v$ at scoring. Reversing the signs covers the negative directions. A shared gain on every device within one channel and stage cancels.

## Exact condition

Write $\Delta$ for mean regret of Decision minus Fit over all 2,040 comparisons. [The first calculation](gain.md) proves that other pairs always agree between these two policies inside this gain range. In particular they contribute zero regardless of their target costs. For 07/09 three of the five anchor comparisons switch. The calibration thresholds below are rounded for display. At equality the smaller ID wins, so the right endpoint of each interval belongs to it.

| Calibration interval for $u$ | Choices that differ | Decision chooses | $\Delta$ at $v=-0.2\%$ | at $v=0$ | at $v=+0.2\%$ |
|---|---:|---:|---:|---:|---:|
| $[-0.002,u_{24}]$ | 0 | same | 0 | 0 | 0 |
| $(u_{24},u_{12}]$ | 14 | 07 | +279.319 | +365.859 | +453.157 |
| $(u_{12},u_{22}]$ | 16 | 07 | +441.643 | +541.855 | +643.105 |
| $(u_{22},+0.002]$ | 35 | 09 | +277.148 | +68.943 | −138.230 |

The last three columns are in ppm. The signed calibration thresholds are approximately $u_{24}=-0.166350731\%$, $u_{12}=0.041560923\%$, $u_{22}=0.083796594\%$. The last row has a unique scoring zero $v_*$ in the box.

**Decision has lower loss if and only if $u>u_{22}$ and $v>v_*$**, with threshold enclosures in percent

$$
0.0837965939 < 100u_{22} < 0.0837965940,\qquad
0.0665620997 < 100v_* < 0.0665620998.
$$

Equality at $u_{22}$ keeps Fit strictly ahead throughout the scoring range. At $v=v_*$ with $u>u_{22}$ the aggregate losses tie despite 35 distinct choices. At $u\le u_{24}$ they tie through identical choices. All remaining points favor Fit. For example $u=0.1\%$ with $v=0$ leaves Fit ahead by 68.943 ppm. Setting both to $0.1\%$ puts Decision ahead by 34.614 ppm.

## Why the whole continuous region is covered

Label the active target ratios $r_j=C_{07,j}/C_{09,j}$. Within one calibration interval every disagreement has the same direction $s$ ($+1$ when Decision chooses 07 and $-1$ when it chooses 09). The target gain factor $z=M(v)$ gives

$$
2040\Delta=s\sum_j g(r_j z),\qquad
g(t)=(t-1)/\min(1,t).
$$

Each summand is continuous and strictly increasing before the direction sign. Thus endpoints determine the sign throughout the middle intervals. To locate the unique zero for a nonempty set, partition at the target ties $z=1/r_j$. On one such interval let $H$ collect the indices with $r_j z\ge1$ and $L$ the rest. Multiplication by positive $z$ leaves a quadratic

$$
z\sum_j g(r_jz)= A z^2 + B z - C,\quad
A=\sum_{j\in H}r_j,\quad B=|L|-|H|,\quad C=\sum_{j\in L}1/r_j .
$$

The expressions on neighboring intervals agree at a target tie. Each [root certificate](records/frontier.json) gives the neighboring target ties, exact coefficients, group sizes, and adjacent integers bounding the zero in signed gain units of $10^{-12}$. Direct integer comparisons verify that both ends of the bracket remain in this target interval. The middle two roots lie outside the scoring box, near −0.852700024% and −1.097195373%. The last uses 16 high and 19 low ratios. The checker recovers the same coefficients by interpolating the transformed regrets at the two ties and their midpoint. This proof uses no grid approximation to the interval between tested settings.

## Implications for an uncertainty budget

Let $e_c,e_s$ be symmetric bounds on calibration and scoring errors per channel, each at most 0.002. Some allowed assignment strictly favors Decision exactly when **both** $e_c>u_{22}$ and $e_s>v_*$. Fit stays strictly ahead for **all** assignments exactly when

$$
e_c < -u_{24}\quad\text{and}\quad(e_c\le u_{22}\ \text{or}\ e_s<v_*).
$$

For a fixed calibration interval all differences have the same orientation. Consequently the extreme scoring gains remain simultaneously attainable even if separate target settings are allowed different errors bounded by $e_s$. The conclusions about the **existence** of a reversal and the **guarantee** of a strict lead extend to that larger scoring model. A single coordinate $v$ describes the common-gain case. The four calibration intervals require gains shared across calibration settings.

## Which comparisons have to be preserved if errors vary by setting?

Now allow each current and frequency reading to vary separately by ±0.2% around the recorded value. The same reading must be shared wherever it appears. The previous 50 anchor inequalities still leave just three possible changes. A gain at one calibration setting places no constraint on another. The eight rows below exhaust the reachable patterns for the two policies.

Read each three-digit string in anchor order **24, 12, 22**. A 0 chooses 07 and a 1 chooses 09. The two count columns show which device Decision picks where it differs from Fit. The bounds allow a separate error for each target reading. Numerical entries are rounded to three decimals for display. The [exact enclosures](records/local-errors.json) use units of $10^{-12}$ in relative regret.

| Choices | 07 | 09 | Minimum ppm | Recorded scoring ppm | Maximum ppm |
|---|---:|---:|---:|---:|---:|
| 000 | 0 | 0 | 0 | 0 | 0 |
| 001 | 0 | 51 | −781.335 | −472.912 | −164.495 |
| 010 | 8 | 6 | +87.315 | +175.997 | +264.957 |
| 011 | 0 | 49 | −591.387 | −296.916 | −2.171 |
| 100 | 14 | 0 | +279.319 | +365.859 | +453.157 |
| 101 | 6 | 43 | −403.187 | −107.053 | +189.833 |
| 110 | 16 | 0 | +441.643 | +541.855 | +643.105 |
| 111 | 0 | 35 | −138.230 | +68.943 | +277.148 |

The recorded pattern is 100. A +0.1% opposing shift on 07/09 at **22 alone** yields 101. With every target unchanged Decision wins by 107.053 ppm. Also applying a −0.17% shift at 24 gives 001 and a 472.912 ppm win. The shifts are constructions, without a claim that any gain error occurred.

**Why the bounds are attainable.** For each active target use the low-cost multiplier on the chosen device and high on its rival to minimize the difference. Reverse the multipliers to maximize it. No target appears in two active pairs and none is a calibration setting. The other nine pairs contribute zero. In 010 and 101 the orientations are mixed, so one common scoring gain cannot in general attain these extremes.

**Minimum controls.** To prevent Decision from winning under these bounds it is necessary and sufficient to preserve the choice of 07 at index 22. Every pattern ending in 0 has a nonnegative lower bound. Freeing 22 admits 101 even if 24 and 12 are protected. To keep Fit **strictly** ahead also preserve the choice of 09 at index 24. Otherwise 000 remains possible. The surviving patterns 100 and 110 have positive lower bounds. Preserving 12 cannot replace either requirement. Here a control guarantees a comparison across its admissible errors. This does not specify how many repeat instrument readings would be enough.

Equivalently, with independent symmetric per-channel bounds $e_k$ at each calibration setting (each at most 0.002), a weak guarantee requires and suffices that $e_{22}\le u_{22}$. A strict guarantee additionally requires $e_{24}<-u_{24}$. The difference in endpoint inclusion comes from the lower-ID tie rule. The thresholds may be approached from either side using the explicit opposing gains above.

These conditions describe the identified historical sample. Retraining, additive offsets, invalid readings, device-specific operating constraints and an unseen circuit family require different tests. No chip was measured in this analysis. Data derived from [Tim Strobel, DaRUS V1 (2026)](https://doi.org/10.18419/DARUS-5866), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The gain scenarios are ours.

~~~sh
python3 -m external.anchors.frontier
python3 -m external.anchors.verify_frontier
python3 -m external.anchors.local_errors
python3 -m external.anchors.verify_local
python3 -m external.anchors.weighting
python3 -m unittest external.anchors.test_frontier external.anchors.test_local -v
~~~
