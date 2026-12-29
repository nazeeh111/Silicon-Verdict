# The bypass passes, but the two layouts need different clocks

The proposed one-pin change achieved the predeclared clearance target in **all twelve matched timing comparisons**. The eight-bit layouts with a direct bypass at stage 108 had at least 311.836 ps of modeled clearance. The smallest forecast across the training groups was 275.051 ps.

**The higher-bit goal failed.** At the typical corner we wanted one request to cover at least one input in 512 with every nominated target above bit zero. Even after optimizing, the model covers only one in 8,388,608. Giving each layout its own request instead covers one in 128. One objective evaluates the bypass. The other also depends on where the two arithmetic windows overlap.

[Plan before placement](https://github.com/nazeeh111/Silicon-Verdict/tree/8237c225f569829574acbfa7ed7f58bb2b344462/asic/carrytile/early) · [Frozen forecasts](forecast.json) · [Four layouts](layout.md) · [252 extracted timing views](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52505261692) · [Outcomes](analysis/outcomes.json) · [Request separations](analysis/windows.json)

All comparisons use unfilled, routed macro models. No measurements, safe operating periods, independent chips or manufacturing improvements are established. **HOLD for hardware.**

## Forecast versus outcome

The 32-bit layouts have either Direct or Neural in physical lane zero. Each has a direct bypass at stage 112 or 108. The arithmetic gate keeps its buffer at 112. Compare stages at fixed assignment, corner and transition direction. These three repeated views of each direction use the same geometry and nominal parasitics.

For each layout, corner and starting carry, clearance is the smallest signed arithmetic setup requirement minus the largest bypass requirement. Positive clearance is a sufficient condition for a clean bypass under the matching allowances, after also checking control paths. The extreme endpoints need not belong to the same input. This condition is conservative.

| Prediction fixed before routing | Result |
|---|---|
| All four first layouts meet the logic and macro checks | Passed. Every deliberately changed pickoff passed the sums and failed the topology test. |
| Stage 108 improves all twelve matched clearances and meets 250 ps | Passed. Improvements ranged from 1,220.755 to 2,948.084 ps. |
| Linear beats unadjusted transfer for stage 108 | Passed on this panel. Mean absolute error fell from 1,857.817 to 89.611 ps. |
| All six positive 108 coverage optima survive a whole bypass requirement, with a loss somewhere at 112 | Passed. At 112, three positive optima lost coverage and three common settings had no positive arithmetic solution. |
| At least 1/512 with higher targets and one setting at typical | Failed for both stages. The 108 result is 16,384 times smaller than the target. |

The table gives absolute clearance errors in ps, averaged equally over twelve comparisons per stage. Each threshold count gives the number of wrong decisions at zero and 250 ps respectively.

| Bypass tap | Rule | Mean error | Largest error | Wrong at 0 | Wrong at 250 |
|---:|---|---:|---:|---:|---:|
| 112 | Transfer | 123.193 | 407.270 | 0 | 0 |
| 112 | Linear | 123.193 | 407.270 | 0 | 0 |
| 112 | Pooled | 294.215 | 662.731 | 0 | 0 |
| 112 | Fitted | 294.237 | 643.594 | 0 | 0 |
| 108 | Transfer | 1,857.817 | 2,910.177 | 12 | 12 |
| 108 | Linear | 89.611 | 206.740 | 0 | 0 |
| 108 | Pooled | 125.367 | 375.496 | 0 | 0 |
| 108 | Fitted | 119.652 | 356.359 | 0 | 0 |

Linear uses a stage time derived exclusively from the historical taps. The fitted rule gave unit weight to the same order, then averaged across historical protection widths in stage units. A more elaborate fit offered no additional gain against Linear here. None of these predictors learned from manufactured chips. The two layouts per stage cannot estimate a process distribution.

## What an optimized test would cover

Request one integer period for both layouts, or one for each layout. Never adapt a request to the input. Demand opposite winners, absolute gaps above 50 ps, a visible individual retention fault at every target, and a fast pass and slow failure in both layouts. Include all nonlaunch paths and carry echoes. Hold static and delivery error to 25 ps each. A separate bypass trial uses the same nominal period in its own layout. Fractions always use all 2⁶⁵ logical triples.

| Tap | Corner | Common, arithmetic | Common, whole bypass | Separate, arithmetic | Separate, whole bypass |
|---:|---|---:|---:|---:|---:|
| 112 | Fast | 0 | 0 | 1/128 | 1/4096 |
| 112 | Typical | 0 | 0 | 1/128 | 1/4096 |
| 112 | Slow | 0 | 0 | 3/256 | 1/4096 |
| 108 | Fast | 1/8388608 | 1/8388608 | 1/256 | 1/256 |
| 108 | Typical | 1/8388608 | 1/8388608 | 1/128 | 1/128 |
| 108 | Slow | 1/256 | 1/256 | 1/128 | 1/128 |

The whole-bypass columns are identical when requiring a minimum bit of 0, 1 or 4. At typical the mean Direct-minus-Neural periods are positive in **both** assignments at both stages. Neural leads by the population mean. Individual inputs can still have opposite winners. There is no population-mean reversal here.

## Why one setting loses coverage

At typical and tap 108, take A = 31, Q = 0 and starting carry zero. The sum changes from 31 to 32. Every lane nominates bit 5. Compare separate layouts with robust endpoints rounded to integer ps.

| First lane | Fast requirement (ps) | Slow requirement (ps) | First request (ps) | Last request (ps) |
|---|---:|---:|---:|---:|
| Direct | 44,763.198 | 44,867.307 | 44,814 | 44,817 |
| Neural | 44,989.008 | 45,254.694 | 45,040 | 45,204 |

Only four integer ticks work in the first layout. The last of them falls **223 ps short** of the first usable request in the other. For a shared period the optimum instead comes from carry length 20 and starting carry zero. It requires one specific value of operand bit 20, beyond the eight protected positions. The probability of that carry class is 1/2²². The additional bit divides the probability by two. A representative is A = 1,048,575, Q = 0. The two windows intersect from 47,869 to 47,932 ps.

### Exploratory question after scoring

How far apart must the nominal requests be allowed to move? The following breakpoints were calculated after seeing the failed higher-bit target. They do not revise it.

| Allowed difference begins at (ps) | Example requests (ps) | Best coverage | Carry length |
|---:|---:|---:|---:|
| 0 | 47,869 and 47,869 | 1/8388608 | 20 |
| 33 | 45,070 and 45,103 | 1/512 | 6 |
| 34 | 45,069 and 45,103 | 1/256 | 6 |
| 223 | 44,817 and 45,040 | 1/128 | 5 |

For each assignment to the relevant operand bits, make a rectangle from its two closed integer request windows. Between consecutive endpoints the covered population stays constant. Keep the closest pair of requests in each occupied rectangle of this partition and retain only strict coverage increases. An independent check works from the active population instead. Intersect its intervals for each axis. Overlap allows a common request. Disjoint intervals achieve their smallest separation at the nearest ends. This provides an exhaustive set of candidate endpoint pairs. The two methods agree across 24 layout-pair, corner and tolerance combinations, plus 100 exhaustive small instances.

A one-picosecond grid is a feature of the model. The 33 and 34 ps breakpoints do not demonstrate instrument resolution. At a delivery allowance of 95.75 ps, typical stage 108 falls to 1/2,147,483,648 even with independent requests. At 250 ps no positive solution remains in that case.

## Reproduce from the repository root

The raw ZIP is the exact [public runner artifact](analysis/direct-timing.zip). The per-corner records bind every invocation to its routed source and original clock, control, library and SPEF files. The fast reader checks the ZIP digest, the projections and their dimensions. For the full path check, use the first command as written. It reopens all 252 views, including the 16 stable arithmetic controls and four bypass settings per corner.

```sh
python3 -B -m asic.carrytile.early.records --full
python3 -B -m asic.carrytile.early.score
python3 -B -m asic.carrytile.early.windows
python3 -B -m unittest -v asic.carrytile.early.test_score asic.carrytile.early.test_windows
```

Final integrated placement, electrical checks, tap calibration and pretest freezing remain necessary. The process study uses its own geometries. Timing estimates on the original paths must not be used as post-fill measurements.
