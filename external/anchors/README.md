# Which four readings should a calibration use?

**The rule trained to reduce the cost of a wrong choice lost to the rule trained to predict performance differences.** They selected different devices in just 14 of 2,040 comparisons. The first rule helped in two of those 14 and hurt in twelve. All 14 concerned devices 07 and 09. Dropping either device leaves exactly the same decisions.

[Plan and code before collection](https://github.com/nazeeh111/Silicon-Verdict/commit/91c8263723a746ac1a8f5cb766e4b0820ca828a9) · [Published choices before evaluation](https://github.com/nazeeh111/Silicon-Verdict/commit/61b51d694d0f79b3f40afbef928bb276e75ed89d) · [Primary results](records/results.json) · [Sensitivity analysis](records/sensitivity.json)

**What if calibration readings change too?** [The post hoc recalculation](gain.md) applies one gain per device and channel to both calibration and target readings. At one feasible 0.1% perturbation, scoring the original choices favors Fit by 409.393 ppm. Reissuing the choices favors Decision by 34.614 ppm. This example uses the same five evaluation devices throughout. It estimates no instrument error.

[Separating the two stages](frontier.md) shows that the answer depends on whether gains are shared across settings. An error at setting 22 alone can reverse the winner if calibration settings may have different errors. Within the 0.2% model, preserving the ordered comparisons at 22 and 24 is necessary and sufficient to keep Fit strictly ahead.

[Explore the recorded choices and recalculation](https://nazeeh111.github.io/Silicon-Verdict/anchors/). Use the signed gain control, inspect the two sides of a tie, omit a device or export each target's contribution. The browser rounds ratios for display. The accompanying proof uses exact decimal inputs.

## What was measured

Tim Strobel recorded ten 22 nm FDSOI ring oscillators. [The DaRUS V1 archive](https://doi.org/10.18419/DARUS-5866) lists frequency $f$ in hertz and VDD current $I$ in amperes. Its description names an Advantest V93000 while the Instruments field gives V97000. We leave the exact tester model unresolved and use no tester-specific accuracy specification.

At one common supply we prefer the lower score $C=|I|/f^2$. It is proportional to a supply energy-delay product if the readings are comparable steady-state quantities with common scales. Supply voltage cancels between alternatives in one comparison. We give no absolute energy, safe operating setting, background correction or allocation to just the oscillator. Bias-rail energy is absent from this score.

This is **historical external evidence** from devices with the same circuit function. These chips have no Silicon Verdict design on them. The data do not enter the competition, hardware learner or submission decision.

## Test before looking at outcomes

We retained the [earlier device split](../darus/), excluded all 359 previously used setting labels and drew 204 other targets, twelve at each of 17 supply levels. All 27 candidate calibration labels are also disjoint. The ten full files were already public. This is separation within an analysis of historical data. The devices were familiar.

The [first job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49979014597) checked 6.8 million setting labels and the ten file hashes. The [fit table](records/fit.csv) contains 924 eligible development readings, 231 flagged rows for device 03 with their responses withheld, and 135 calibration rows for the five evaluation devices. It produced a [choice digest](records/collect-receipt.json) before any target response for devices 06–10 was extracted by this study. We published the table, all 2,600 training scores and the implication for deleting either of two devices in the [forecast](forecast.md).

The [second job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49980251545) re-created the digest, checked it against the published bytes, and only then extracted the [1,020 target readings](records/assessment.csv). All were eligible. Each device pair at the same setting contributes one decision. Each four-reading rule must use a single calibration set across the campaign. We evaluated all six rules on all 2,040 decisions. Five devices and repeated readings create dependence. Pair counts are not independent replications.

## Matched decisions

Loss is $C_{\rm chosen}/\min(C_i,C_j)-1$. Values in parts per million (ppm) multiply this ratio difference by $10^6$. The last column instead uses the actual period $1/f$ for the same issued choice.

| Rule | Readings per device | Wrong choices | Mean loss (ppm) | Worst loss (ppm) | Mean period loss (ppm) |
|---|---:|---:|---:|---:|---:|
| Decision | 4 | 72 | 978.465 | 318,069.488 | 504.865 |
| Fit | 4 | 62 | 612.606 | 318,069.488 | 403.589 |
| Distance | 4 | 72 | 978.465 | 318,069.488 | 504.865 |
| Center | 1 | 72 | 978.465 | 318,069.488 | 504.865 |
| Speed | 4 | 111 | 456.632 | 32,420.811 | 29.069 |
| Interpolate | 4 | 65 | 763.823 | 318,069.488 | 454.953 |

Decision minimized empirical choice loss. Fit minimized squared error of the dimensionless spread $(C_i-C_j)/(C_i+C_j)$. Their four-element sets differed at one index. Distance optimized coverage without response data, while Center used only the required anchor. All three of Decision, Distance and Center returned identical choices here. Speed compared frequencies at Decision's nearest anchor. Interpolate used the four Fit anchors with reciprocal squared-distance weights. [The plan](plan.md) specifies ties, masks, integer rounding and the sample exactly. All three training minimizers were unique.

**The fewest wrong choices and the lowest mean relative regret picked different rules.** Speed made 49 more mistakes than Fit and had the lowest mean relative regret of these six. At label $(88,-139,5)$ Fit and Decision both incurred 31.807% loss on one pair. Speed chose correctly there. Deleting this setting cuts Speed's 155.974 ppm mean advantage over Fit to about 0.058 ppm. Also removing $(87,-189,15)$ reverses the contrast, leaving Speed behind by 38.184 ppm. These deletions were examined after scoring. No observation was removed from the registered result. [Searching again](records/results.json) on the evaluation responses can find four anchors with about 131.09 ppm. That figure is a hindsight comparison only.

## Why the loss definition matters

The registered comparison averages $C_{\rm selected}/\min(C_i,C_j)-1$ over settings and pairs. Averaging raw selected scores gives a different weight to each setting. Multiplying by the supply before averaging changes the weights again, even though it cannot change the preferred device at any one setting.

| Rule | Mean relative regret (ppm) | Mean selected $C$ × $10^{19}$ | Mean selected $VC$ × $10^{19}$ |
|---|---:|---:|---:|
| Decision | 978.465 | 1.409811901 | 1.115714904 |
| Fit | 612.606 | **1.409538441** | 1.115480201 |
| Speed | **456.632** | 1.409553900 | **1.115470462** |

All 2,040 original choices per rule enter each mean. The last two columns are post hoc diagnostics with $I$ in amperes, $f$ in hertz and supply $V$ in volts. The circuit contribution to total current is unknown. [Both calculations](weighting.py) verify the three rankings for [all six rules](records/weighting.json). The registered objective and choices stay fixed.

## Error and influence

Decision's excess over Fit is **365.859 ppm**. With the choices fixed, independent errors of at most 0.5% of each target current magnitude and frequency give a simultaneous interval of **150.421 to 586.038 ppm** after rounding outwards. Holding the target rows fixed and deleting any one reading gives 296.587–369.947 ppm. Deleting any one whole setting gives 297.463–371.041 ppm. Omitting device 07 or 09 gives zero. Omitting any one other device gives 609.765 ppm.

A post hoc calculation sharpens the interpretation. Every difference compares the same oriented pair with Decision choosing 07 and Fit choosing 09. For the fourteen cost ratios $r=C_{07}/C_{09}$, the contribution to the sum of regrets is the strictly increasing function

$$
g(r) = (r-1)/\min(1,r).
$$

For a relative error bound $e$, the lower endpoint uses $r((1-e)/(1+e))^3$ in each term. This simultaneous endpoint is attainable even with **one gain per device and channel** across all target settings. Give 07 the low current and high frequency multiplier and give 09 the opposite multipliers. Reversing those assignments attains the upper endpoint. The first zero of the lower endpoint is between 0.8527000238% and 0.8527000239%. This stress test perturbs the target responses only. It neither reissues the choices nor estimates a probability of instrument error.

Exactly ten whole settings must be selectively discarded to erase the sign. Sorting the fourteen contributions from largest to smallest gives the most damaging deletion at every cardinality. [The second test](test_sensitivity.py) enumerates all 16,384 masks in an integer scale. One excluded device is enough, because a single pair carries the entire contrast. These calculations do not justify ranking a method for a new device family.

## Reproduce

From the repository root, run the following with Python 3.12 or later. These commands use only the checked-in data and standard library. The history option needs a complete Git checkout. Leave it off in a ZIP.

~~~sh
python3 -m external.anchors.timeline --history
python3 -m external.anchors.experiment issue
python3 -m external.anchors.experiment evaluate
python3 -m external.anchors.independent
python3 -m external.anchors.sensitivity
python3 -m external.anchors.gain
python3 -m external.anchors.verify_gain
python3 -m external.anchors.frontier
python3 -m external.anchors.verify_frontier
python3 -m external.anchors.local_errors
python3 -m external.anchors.verify_local
python3 -m external.anchors.weighting
python3 -m external.anchors.export
python3 -m unittest external.anchors.test_frontier external.anchors.test_local -v
python3 -m unittest external.anchors.test_anchors external.anchors.test_sensitivity external.anchors.test_gain -v
~~~

The first scorer uses rational arithmetic and outward integer intervals. The independent implementation redraws labels, enumerates calibration sets, recomputes ordered choices and checks the reported bounds at 90-digit precision. The primary [result intervals](records/results.json) use units of $10^{-15}$ in relative loss. The [additional bounds](records/sensitivity.json) use $10^{-9}$. The gain bracket has denominator $10^{12}$.

To test the browser calculation independently, run `node test/anchors.cjs`. This compares 4,001 slider positions with direct evaluation of all ten pairs. Open [the static page](../../docs/anchors/index.html) offline or run `node test/anchors.browser.cjs` with Playwright 1.56.1 and `SV_CHROMIUM` set to the Chromium executable.

For a raw replication, use two clean, full checkouts. Run `python3 -m external.anchors.experiment collect` in the first and `python3 -m external.anchors.experiment assess` in the second. This requires curl, an internet connection and about 750 MB of space per checkout. Compare the SHA-256 values of the numerical tables under `build/anchors/` to the corresponding published files. The collection reads only development and calibration responses. The assessment checks commitments before parsing evaluation responses. Repeating a published study creates no new holdout.

**Attribution.** The raw-file identifiers and hashes originate in [Tim Strobel, Ring Oscillator Characterization under Supply Voltage and Body Bias Variation in 22nm FDSOI Technology, DaRUS V1 (2026)](https://doi.org/10.18419/DARUS-5866). The source and transformed excerpts are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the original author, dataset and version. We selected rows, scaled setting labels by 100, masked flagged responses and derived predictions and scores. No endorsement is implied.
