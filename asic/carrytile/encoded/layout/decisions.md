# A forecast can narrow its error and still choose the same circuit

On six new layouts, the calibrated rule reduced the typical mean absolute gap error from **380.164 to 258.074 ps** relative to transferring the single matched layout. A simple pooled forecast reached **253.826 ps**. All four numerical forecasts chose Direct for the whole input population on every layout. That choice cost the same **106.281 ps** on average. Always selecting Neural cost **44.023 ps**.

These are **modeled period differences on routed macros**. No device was measured. Each layout contributes once at a given model corner. The three corners reuse the same physical geometry and nominal parasitics.

[Plan before routing](plan.md) · [Frozen forecasts](https://github.com/nazeeh111/Silicon-Verdict/tree/1b1aaf870c92e76d649e983bea86c32f37c25acc/asic/carrytile/encoded/layout) · [Six issued layouts](README.md) · [Class records](analysis/classes.csv) · [Exact fractions](analysis/results.json) · [Replay](#reproduce)

## Registered outcomes

The first run of each design passed the [ten macro checks and routed simulation](README.md#geometry-and-timing-checks). The forecast about failure of the fitted visibility masks held. The forecast of opposite mean and peak winners failed. The calibrated rule beat its specified comparator on gap error. The prediction that encoding would leave every timing value unchanged failed.

### Who won on each layout?

A gap is Direct's required period minus Neural's. Negative favors Direct. The mean weights every logical operand pair and starting carry equally. The peak subtracts two separate maxima over directed endpoint reports. It is an upper envelope of the query, which does not establish full sensitization. The primary query holds both complements and polarity inversions off. It includes the launch path and the fixed 250 ps uncertainty allowance. These numbers cannot set a safe device clock.

| First lane | Bits | Mean (ps) | Peak (ps) | Reversed | Both >50 ps | Target moved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 0 | −15.597 | −582.844 | 38.36% | 0.07% | 48.08% |
| Direct | 8 | 273.339 | 387.650 | 84.16% | 80.92% | 48.12% |
| Direct | 32 | −103.007 | −217.604 | 18.99% | 9.38% | 44.99% |
| Neural | 0 | 114.971 | 194.192 | 46.53% | 46.30% | 35.06% |
| Neural | 8 | −145.534 | −178.602 | 18.52% | 12.21% | 35.05% |
| Neural | 32 | 249.374 | 760.523 | 90.38% | 79.35% | 42.86% |

At typical, the registered event required a mean below −50 ps and a peak above +50 ps on at least four layouts. **Zero** qualified. Reversed is the input probability for which the sign changed from the matched historical E layout in the same lane order. The next column counts only reversals where both absolute gaps exceeded 50 ps. Target moved counts a change in at least one nominated bit. On the first row, 38.36% reversed but only 0.07% cleared both margins.

### What was the cost of the prediction?

For a fixed implementation, whole excess is the difference between its mean period and the lower of the two means on that layout. Class excess instead assumes a free selector with advance knowledge of the carry class and compares against the better adder for each class. These two columns have different comparators. Wrong input mass is the probability of a strictly worse class choice. Errors and costs average the six layouts equally.

| Rule | Gap error (ps) | Wrong input mass | Class excess (ps) | Whole excess (ps) |
| --- | ---: | ---: | ---: | ---: |
| Matched E | 380.164 | 49.49% | 120.209 | 106.281 |
| Same order | 289.514 | 49.38% | 119.792 | 106.281 |
| All four pooled | 253.826 | 44.27% | 110.003 | 106.281 |
| Calibrated | 258.074 | 42.09% | 106.456 | 106.281 |
| Always Direct | — | 48.14% | 119.480 | 106.281 |
| Always Neural | — | 51.86% | 57.223 | 44.023 |

The fitted coefficient was zero. Calibration used the mean of the two opposite-order E controls. It beat matched transfer on each of the six typical layouts. Omitting any single layout leaves a mean error reduction of 116.043 to 134.004 ps. The pooled rule has the lower error than calibration at every corner under both uniform inputs and equal class weighting. These are sensitivity checks on fixed layouts. They provide no sampling interval for chips.

Always Neural lost on more than half the input mass yet had the lowest class excess among the listed rules. Counting how often a forecast is wrong misses how costly each error was.

### Why did the earlier mask fail?

For one logical input, can the host make a retained bit distinguishable from a correct write at **every** nominated position across both layouts? A lane can complement its protected positions together. For a target outside the mask, visibility depends on the old word. Shared targets in different lanes can require the same old bit, so counting independent lanes would be incorrect. For each class, count distinct unprotected target indices and halve the probability once per index.

| Target layout width | No mask | Fitted 21 | Low 7 each | Low 8 each |
| --- | ---: | ---: | ---: | ---: |
| 0 | 43.9683% | 74.8277% | 99.5347% | 99.7544% |
| 8 | 38.7708% | 78.0775% | 99.5618% | 99.7816% |
| 32 | 37.4669% | 96.8419% | 99.5763% | 99.7960% |

Rows select the target tables of the three actual layouts paired by width at typical. Columns change the mask on the **fixed targets**. Only the no-mask, eight-bit and full-width designs were routed. A full mask gives 100% under this single-target rule. The 21-position solution from [earlier placements](../allocation.md) fell below 99.5% on both new zero-width layouts taken together at all three corners. Seven per lane suffices for these observed tables. Eight per lane has a separate worst-case guarantee for four fixed targets.

A short witness explains much of the failure. When the low bit of A XOR Q is one and the next bit is zero, the carry length is one. This happens with probability one quarter. In the second lane of the Direct-first zero-width design, the target changed from bit 0 to bit 1 for both starting carries at all corners. The mask 0x79 protects bit 0 and omits bit 1. Exactly half of this class hides the retained bit in that lane. That single omission accounts for a loss of **12.5 percentage points** from full coverage.

### Did the encoding affect its own test?

Across all sixteen settings, the available paths and their identities were unchanged. Switching both complements on changed **1,131 of 4,608** directed periods by as much as **2.558 ps**. The primary results remain conditional on the frozen setting. See the [view checks](analysis/views.json) and [inverted slots](analysis/inverted.csv.z).

## Follow-up analyses after the results

The following checks were developed after inspecting the new evidence. They carry no claim of prospective prediction.

### Does a second choice change the first one?

In [4,032 file comparisons](analysis/controls.json), each lane's arithmetic reports depended only on its own complement setting among the four stable controls. The [consistency test](consistency.py) enumerated every assignment of the old-word bits used by either setting in every class. It chose the complement from the original target, recomputed the target under that setting and asked again. On this panel, each case had a unique consistent setting under the rule. No selected bit moved in this retest and no strictly opposite winner appeared. This concerns stable controls in timing software. It cannot exclude switching hazards.

### What did exchanging the lane order change?

Take the mean of the two signed gaps at the same width, weighting both layouts equally. The first three numeric columns show this paired average. The typical half difference is the Direct-first gap minus the Neural-first gap, divided by two. Adding it to the typical average recovers Direct-first. Subtracting it recovers Neural-first. Switched is the typical input mass with opposite winners across orders. The last column imposes both 50 ps margins.

| Bits | Fast (ps) | Typical (ps) | Slow (ps) | Half difference (ps) | Switched | Both >50 ps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 35.312 | 49.687 | 79.362 | −65.284 | 63.99% | 13.38% |
| 8 | 40.756 | 63.902 | 97.715 | 209.436 | 90.60% | 56.12% |
| 32 | 44.372 | 73.183 | 116.739 | −176.190 | 84.39% | 62.50% |

The paired averages all favor Neural. The individual mean winners differ in **nine of nine** width and corner pairs, six with both gaps larger than 50 ps in magnitude. In the width-eight pair, the sign of the half difference itself changes relative to the other widths. Each order is a separate synthesis, placement and route. The contrast cannot isolate a physical location effect.

### How much could a predictor that ignored width improve?

The four numerical forecasts share one value per order, corner and input class across the three widths. The [bound calculation](bounds.py) verifies that restriction in every forecast row. Even after revealing the answers, such a predictor cannot score below the following values on the six layouts. Each column optimizes its own objective.

| Corner | Gap error (ps) | Wrong input mass | Class excess (ps) | Whole excess (ps) |
| --- | ---: | ---: | ---: | ---: |
| Fast | 105.833 | 32.90% | 37.769 | 30.229 |
| Typical | 157.200 | 32.38% | 55.497 | 44.023 |
| Slow | 249.837 | 32.90% | 88.511 | 70.855 |

For each order and class, take the median of the three true gaps to minimize absolute error. For class excess, sum the positive gaps and the absolute negative gaps separately, take the smaller sum and divide by three. For wrong mass, count the two signs instead of summing their magnitudes. Average by input probability and lane order. For a whole-design choice, take each layout's weighted mean **before** minimizing the two losses across widths.

These are exact minima on a finite panel, with the outcomes available to the calculation. They are neither forecast scores nor limits on a method that observes the layout. Always Neural happens to attain the whole-choice minimum under uniform inputs. [All grouping and weighting variants](analysis/limits.json) include the deliberately saturated case where every observed layout can have its own answer.

## Reproduce

Use Python 3.12 or later from the repository root. The first three commands read the published tables without rebuilding the large timing reports. The last four reconstruct every result from the original [OpenSTA archive](analysis/replies.zip) and compare all seven outputs. Choose a new, empty output directory.

```sh
mod=asic.carrytile.encoded.layout
python3 -IB asic/carrytile/encoded/layout/independent.py
python3 -B -m "$mod.report"
python3 -B -m unittest "$mod.test_evaluate" "$mod.test_bounds" "$mod.test_policy"
out=build/replay-f-scores
python3 -B -m "$mod.analyze" --out "$out"
python3 -B -m "$mod.switches" --out "$out"
python3 -B -m "$mod.bounds" --folder "$out" --out "$out"
python3 -B -m "$mod.report" --folder "$out"
```

The [first clean replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52412430753) printed rule metrics in picoseconds with incorrect `_fs` key labels. Read its JSON and CSV in femtoseconds. The corrected display uses `_ps` for the converted values. Probabilities are dimensionless. No forecast or stored observation was adjusted.
