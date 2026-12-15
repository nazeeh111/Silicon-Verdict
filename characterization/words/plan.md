# Can the faster bit identify the faster complete word?

This follow-up uses the [coupled circuit](../carrier/joint.md), historical stub 34, project-era pad, two-tile SV5 netlist, and the archived [solver comparison](../carrier/records/gmin/contrast.json). Those results are known. At the earlier short pulse spacing both Skew copies have the correct low two bits while Binary misses bit 1. All four complete bytes are wrong. At the 5 ns guard all 124 stored bits are correct. The [held setup calculation](../../asic/recurrence/README.md) favors Binary for the worst path across eight bits. We have not examined full-bank transient results at the intermediate spacings below.

**Prediction.** The held-maximum winner Binary will be the first to return complete correct words on both copies at the typical corner. The low-two-bit choice Skew will still be correct on those two bits there. The primary test asks whether the first Binary passing spacing has both correct Binary bytes, at least one incorrect Skew byte, and correct low two bits on all four lanes. The reverse at the first Skew pass is a counterexample. A tie or evidence for both directions leaves the directional claim unresolved. Separately report the first passing levels and the conservative delay penalty. An incorrect bit at one level can recover at the next. Never infer an untested interval, silicon speed or yield.

## Fixed grid before any new response

All values are external rising-edge separations in ps. The fast and slow columns are prespecified extensions, not independent chips. They use the earlier fast and slow to typical period ratios, rounded to 0.66 and 1.59 and then to 5 ps (half up). Runs at the same stimulus letter share only the spacing rank.

| Case | Typical | Fast | Slow |
|---|---:|---:|---:|
| a | 1575 | 1040 | 2505 |
| b | 1700 | 1120 | 2705 |
| c | 1825 | 1205 | 2900 |
| d | 1975 | 1305 | 3140 |
| e | 2150 | 1420 | 3420 |
| f | 2400 | 1585 | 3815 |
| g | 2800 | 1850 | 4450 |

At each point repeat both earlier solution settings. Keep 124 registers, every coupled parasitic in the same closure, A = 205 and initial Q = 2. The four target lanes must start at 2 and reach 3 after launch. The expected capture is 28. A stable wrong value counts as an error and remains in the study. Hold mask, setup, simulator and library models fixed. Replace only the two final input pulses using the prior width formula and shift the end time to 6.5 ns after the second external rise. Use a separate DC solution per point, direct gmin startup, KLU, ordered console checks, and the same retained probes as the accepted comparisons. Use the simultaneous external clock for ranking. Report the actual delivered interval as well. This is a finite simulation experiment. It confounds corner with voltage and temperature and omits package delay, supply motion and non-clock pad paths.

## Admission and primary outcome

Require all paired short-spacing controls, wide guards and the nine solver controls from the frozen prior study for the relevant corner. At each new point require both qualified startup records, validated preparation and delivery, unambiguous preload and first state for every register, 28 correct reference bits on both reads, correct clock ancestry and independent read-sampling checks. Keep every wrong or indeterminate data bit in the log. At both resolutions require unambiguous, identical final reads of all 32 target bits. Require no change in these 32 decisions across resolutions, and no more than 10 ps change in the interval, either high width or intervening low at the project pin. Disagreement on unrelated arithmetic bits is recorded. Invalid preparation, loss of clock integrity, control faults, unresolved target values, disagreement on a target byte between reads or resolutions, a failed grid check or an incomplete solver run constitute missing evidence. Retain the point with a reason, avoid substitution, withhold the affected corner's headline. Keep all failed attempts.

A byte passes only if **all eight bits** match decimal 28 on both reads. Binary uses lanes 10 and 13, Skew uses 11 and 12. For each method take the logical AND of its two byte passes. A level favoring one method needs both of its copies correct, at least one incorrect opposite byte and all four low-two-bit tests correct. Also show positional pairings (10,11) and (13,12), every level with both or neither method passing, and each individual byte. Report the primary order only with a complete corner, a directional witness at the earlier first passing level, no conflicting witness, a strictly earlier first passing level for the indicated method and a monotone fail-then-pass pattern for both methods. Distinguish no witness, ties, nonmonotonicity, conflicts and missing data. A lack of evidence for a direction does not prove equal thresholds. The fast and slow analyses use the same rule and stay separate.

Give the observed extra requested period of the Skew policy on this finite grid, clipped at zero, including the old wide guard as the last passing level. For a sensitivity calculation under monotonicity, put each first-pass boundary between its last failed and first passed external spacings, including the old short probe below the grid. Report Skew minus Binary as [Skew lower minus Binary upper, Skew upper minus Binary lower] and additionally clip both endpoints at zero for nonnegative regret. Adjacent brackets may touch. Do not use this sensitivity to declare a positive speedup. Withhold boundaries on incomplete or nonmonotone grids. As a separate per-corner sensitivity, subtract 50 ps from the unshifted gap between the earlier method's upper and the later method's lower bracket. Only a strictly positive residual supports that order under opposing 25 ps shifts. This is a separation in ps, independent of how many tested levels lie inside the gap.

## Decision examples frozen before execution

If Binary first passes at a while Skew still misses bit 1 and at b Skew misses only bit 4, then both methods pass from c onward, report the later witness and withhold the primary direction. With all others correct, two identical reads of 12 on lane 11 at the first Binary pass are a valid Binary witness. Changing one of those reads to 28 withholds the corner. At typical settings, first passes at b and d imply a 125 ps lower separation and a 75 ps residual after perturbation. The wide guard is a previously observed nominal-only anchor. A first pass only at that guard cannot distinguish the two policies on a new point.
