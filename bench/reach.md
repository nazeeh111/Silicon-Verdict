# Can a planned sweep separate two boundaries?

This calculation uses the four locked AREA 0 lead tests. The [decision table](../characterization/toggle/contrasts.csv) screens a gap between two estimated delays. In an actual experiment both delays have to be bracketed and **the brackets must be disjoint**. The extra condition changes the design of the sweep.

No command here touches an instrument. The input numbers are conditional OpenSTA predictions and hypothetical error limits. A grid is a certificate of a sufficient screening rule, with no assertion about silicon, the carrier or the precision of the equipment.

## Absolute offsets

Let `T` be a lane's estimated lead, `C` the largest control requirement in that library view and `r` a common deterministic sensitivity radius for each threshold including controls. Assume the response changes once at a threshold in the declared interval. Let all delivered intervals at a requested level `q` lie within `[q−e,q+e]`. This bound includes the setpoint error and uncertainty of the measured offset. It is distinct from `r`. Use integer picosecond levels, with predictions retained in integer femtoseconds. This is scenario analysis. There are no probability levels or independence assumptions.

1. Every level must be strictly above `C+r+e`. At least one must be strictly below the smallest `T−r−e` and one above the largest `T+r+e`. This brackets every target with controls clear.
2. For each predicted faster and slower lane, require **two** levels in the open interval `(T_fast+r+e, T_slow−r−e)`. The fast lane definitely passes both and the slower one fails both under the model. The first bounds the faster bracket from above. The second bounds the slower bracket from below. With just one interior level, a common observation can make both brackets include that level.
3. Consecutive requested levels must be more than `2e` apart. The returned intervals are then disjoint. For each pair in isolation the modeled gap must exceed `2r+4e`. An integer lattice and other lanes can impose tighter constraints.

These are sufficient requirements. An actual narrower-than-budget interval might also support a conclusion. A nonmonotone response, violation of a control, or unknown operating envelope invalidates the assumptions. The replay checks retain those failures.

### Exact minimum under this rule

Index the integer levels from 1 to N. Use `P[j]` for the number selected through j, with `P[0] = 0`. Monotonicity and `P[j] − P[max(0,j−h)] ≤ 1` enforce a minimum spacing h. A window [a,b] requiring k points gives `P[b] ≥ P[a−1]+k`. Every relation is a lower bound on one prefix count in terms of another. Successive longest-path relaxations from zero either encounter infeasibility or reach a componentwise least integer solution. Its last entry minimizes count. The finite upper search limit is the first admissible final passing level plus h. Longer solutions can move their last point into this range after dropping redundant late points.

The [brute-force controls](test_reach.py) compare the algorithm against all subsets for 2,250 deterministic small cases and test the ledger of real routed designs. Selected grids are also checked against the actual signed-interval reducer on opposite extremes of each modeled threshold.

### Consequence for the development chip

The fast view's first target needs 1,104.698 ps. The slow view's control ceiling is 1,826.570 ps. Even with zero assumed error, one fixed grid cannot both clear the latter and find the former's failure. Library views are scenarios. A particular die need not realize any of them.

At `r = 25 ps`, the largest integer delivery bounds with a feasible grid per view were 18 ps (fast), 32 ps (typical) and 57 ps (slow). At `e = 10 ps` their separate minimum level counts were 8, 8 and 6. At two repeats, four vectors and one read operation per vector and level, that means 64, 64 and 48 sample transactions respectively, plus 16 guard transactions and two reference events per sweep. These are planning numbers. Never identify a real die's library corner from its board temperature alone.

```sh
python3 -m bench.reach
python3 -m bench.reach --query all --radius-ps 0 --delivery-ps 0
python3 -m bench.reach --query ff --radius-ps 25 --delivery-ps 10
python3 -m unittest bench.test_reach -v
```

## Proposed reference-relative design

Before scoring a second approach, fix the transformation `T' = T−C` and `C' = 0` within each of the same three views. The hypothesis is that a shared timing shift can be removed using an independent reference. Keep the trigger words, target bits and order unchanged. Suppose there is an unknown common anchor Z. Let the actual control and target thresholds be Z and `Z+T'`, respectively, each with an additional independently bounded deviation of magnitude at most r. The frozen procedure must estimate Z using only the reference channel within a stated bound a. Select a single grid in relative coordinates. Add the same estimated anchor to every level in a block. Use the conservative radius `r+a` without attributing the error to separate trials. The spacing requirement is still `>2e` because a constant anchor error is shared.

Test whether one relative grid exists at `r = 25 ps` and `e = 10 ps`. Report its minimum length and the greatest additional integer anchor error the rule can tolerate. Test reference offsets of 0, 5, 10, 15, 20 and 25 ps and preserve unsuccessful results. The shared-shift model is a design hypothesis. It requires independent evidence, including an actual error budget at the chosen planes and a calibration procedure locked before powering the device. No control observation of this chip exists yet.
