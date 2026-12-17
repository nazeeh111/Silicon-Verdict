# When recalibration changes the conclusion

[Registered experiment](plan.md) · [Published result before this analysis](https://github.com/nazeeh111/Silicon-Verdict/commit/4c06b00a24733ef179b05fce13172baea5dc9930) · [Exact factors and intervals](records/reissue.json) · [Independent calculation](verify_gain.py)

**At 0.1% paired gain perturbation, rescoring the original choices favors Fit by 409.393 ppm. Recomputing the choices first favors Decision by 34.614 ppm.** This is a post hoc sensitivity test of the same public measurements. Neither amount estimates the gain error of an actual instrument or the performance of a Silicon Verdict chip.

## Two experiments on the same records

[The original check](README.md#error-and-influence) holds all issued choices fixed. It allows uncertainty in each evaluation response. A reversal of the Decision versus Fit contrast first becomes possible at about 0.8527% per current and frequency reading. In the following calculation, each evaluation device has a separate current multiplier and a separate frequency multiplier. Each stays constant across that device’s calibration and target settings. Apply them to **both** stages and reissue the choices. The fitted calibration sets and development data stay fixed. There is no retraining.

Let $C=|I|/f^2$ at a common supply. If the two multipliers for device $i$ are $a_i,b_i$, the score scales by $h_i=a_i/b_i^2$. A common pair of multipliers on all devices cancels. The stress case allows each of the ten multipliers on the five devices to vary in $[1-e,1+e]$. It changes the comparison of devices $i,j$ by $z=h_i/h_j$. For every pair,

$$
M(-e)\le z \le M(e),\qquad M(u)=\left(\frac{1+u}{1-u}\right)^3.
$$

The endpoints occur at opposing gains. Every intermediate ratio is attainable by using opposing perturbations of a smaller magnitude. No assumption of independence or probability enters the bound.

## A sharp transition, including equality

The two rules use nearest measurements. For a pair with $i<j$ and calibration index $k$, the first device wins exactly when $z\le q_k=C_{jk}/C_{ik}$. Equality selects the lower identifier. The five distinct calibration labels used by Decision and Fit give 50 such comparisons across ten pairs. At $e\le0.2\%$ all 45 inequalities outside pair 07/09 retain their original signs. The nearest of them concerns 06/10 and would require about 0.27517%. Decision and Fit agree on every one of the other nine pairs at every target. No integral over independently perturbed pairs is needed.

Write $z=M(u)$ for 07/09. Positive $u$ increases the 07/09 cost ratio. One realization raises 07's current magnitude and lowers its frequency, with opposite changes on 09. Three switch values $u_k$ fall in the tested interval. The brackets below give outer bounds in **percent**, obtained by integer comparisons of cubes.

| Index | Lower | Upper |
|---|---:|---:|
| 24 | −0.1663507310 | −0.1663507309 |
| 12 | +0.0415609230 | +0.0415609231 |
| 22 | +0.0837965939 | +0.0837965940 |

Only 57 of 204 targets use different nearest anchors. Of these, 35 use index 22 under Decision and 13 under Fit, eight use 22 and 12, eight use 22 and 24, and six use 12 and 24. Index 24 changes first as $u$ increases, then 12, then 22. Each threshold belongs to the interval to its left. The signed difference below averages over **all 2,040 decisions**, including 1,836 invariant choices on other pairs.

| Signed gain | Differences | Decision picks | Mean Decision minus Fit, ppm |
|---|---:|---|---:|
| $[-0.2\%,u_{24}]$ | 0 | same as Fit | 0 |
| $(u_{24},u_{12}]$ | 14 | 07 | +293.841 to +383.928 |
| $(u_{12},u_{22}]$ | 16 | 07 | +562.805 to +584.141 |
| $(u_{22},0.2\%]$ | 35 | 09 | −17.841 to −138.230 |

The two numbers in each nonconstant row are the limiting value approached from inside the left end and the value at the included right end, rounded to three decimals. They describe the dependence on gain. They are not confidence intervals.

**Why the endpoints suffice.** At a target with original ratio $r=C_{07}/C_{09}$, choosing 07 instead of 09 changes regret by $g(rz)=(rz-1)/\min(1,rz)$. This is strictly increasing for every positive ratio. Within each row all differences have the same direction. The sum is therefore monotone even when some target rankings reverse internally. Each omitted endpoint is checked as a one-sided limit. A separate exact replay recovers the calibration ties, eligible pair, changes of choice and endpoint signs from the original decimal columns.

**Consequence.** Every admissible gain assignment keeps Fit strictly ahead for $0\le e\le u_{22}$. At $e=u_{22}$ the tied calibration comparison still selects 07. For every larger radius, a feasible ratio just above this value reverses the winner. Thus $u_{22}$ is the largest guaranteed radius and the infimum of reversal radii. The reversal is not attained at equality. No statement about all assignments beyond that radius is implied.

At $u=0.1\%$, 96 Decision picks and 47 Fit picks change. There are 35 remaining disagreements. At $u=-0.17\%$ the two rules agree on every target. Across the six registered rules, all 173 nonunanimous comparisons at the original readings involve this same pair.

## A different ordering for Speed

Speed incurs lower observed mean relative regret than Fit despite making 49 more errors. It chooses 09 in all 159 disagreements with Fit. Under fixed choices, the opposing target gains needed to reverse this particular ordering are only 0.0329276776–0.0329276777%. At 0.05% they make Speed worse by 80.923 ppm. The largest single deletion leaves Speed ahead by about 0.058 ppm. Removing settings $(88,-139,5)$ and $(87,-189,15)$ together makes it worse by 38.184 ppm, using 2,020 remaining comparisons. Both omissions were selected after looking at the results. Neither alters the reported study.

[Separate calibration and scoring](frontier.md) to identify which settings matter. A single-device gain shared across all settings is a specific model. Allowing different errors at different settings can reverse the ranking while leaving the targets unchanged. [Changing how the original choices are averaged](README.md#why-the-loss-definition-matters) also changes the descriptive Speed versus Fit ordering.

## Reproduction

Use Python 3.12 or later. The first command rebuilds the piecewise proof with exact rational arithmetic. The second checks the endpoints by independently computing scaled costs, tie direction and the number of decisions at every boundary. The tests include corrupt witnesses.

~~~sh
python3 -m external.anchors.gain
python3 -m external.anchors.verify_gain
python3 -m unittest external.anchors.test_gain -v
~~~

Based on selected, transformed data from Tim Strobel, [Ring Oscillator Characterization under Supply Voltage and Body Bias Variation in 22nm FDSOI Technology](https://doi.org/10.18419/DARUS-5866), DaRUS V1 (2026), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Our calculations and hypothetical multipliers are separate from the published measurements.
