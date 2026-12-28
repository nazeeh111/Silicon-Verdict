# Can one clock setting separate two implementations?

**Only under an exact common-period model.** In a synthetic three-level sweep, one adder passed and the other failed on the same two rising edges. The shared true period establishes a strict order under deterministic thresholds, with no positive minimum size of the difference. Allowing even 1 femtosecond of independent timing perturbation per lane makes that particular order ambiguous. Continue to use the [original measurement procedure](../measurement.md) as the primary analysis.

**HOLD.** There are no measured devices and no operating settings here. This is an offline study of previously routed E-series circuit models, plus artificial scope traces. No assumed clock bound is a measurement. The [plan was fixed before this comparison](https://github.com/nazeeh111/Silicon-Verdict/commit/ed3cad910554b12f2f75ae3011681de006fa693f). Earlier endpoint tables, code and planted thresholds were known.

[Changing the timing query](transfer/) tests these exact schedules against both output transitions and a separate population-weighted design. The earlier and expanded queries need different endpoints on many reference cases. In the four-setting illustration, protecting the least-covered condition costs about half a percentage point of mean coverage.

## What the forecasts would require

The optimizer asks for one hypothetical list of requested periods usable on both assignments and in all three modeled corners. The input panel repeats two targeted cases and the same unfiltered stream of 64 reference triples per assignment and corner. The targeted triples can change across configurations. Every grid is applied to all 66 cases within each pretest. Keep the six corner and assignment combinations separate. These 396 rows are not independent dies or 396 unique designs.

| Cases | Total | No eligible pair | Hidden | Visible within 50 ps | Ranked |
|---|---:|---:|---:|---:|---:|
| Targeted | 12 | 0 | 0 | 3 | 9 |
| Reference | 384 | 288 | 54 | 10 | 32 |

A **ranked** pair requires two visible preselected writes and a forecast difference strictly larger than 50 ps in magnitude. All results concern the original zero-selector arithmetic forecast and include the readback circuit.

The [registered illustration](plan.md) permits a ±25 ps interval around each requested clock period and a separate ±25 ps range on each predicted threshold. One picosecond (ps) is 1,000 femtoseconds (fs).

| Sufficient rule | Targeted | Reference | Distinct settings | Events per pretest |
|---|---:|---:|---:|---:|
| Two separated levels, closed brackets | 6 | 27 | 36 | 29,314 |
| One shared level, same 33 cases | 6 | 27 | 18 | 15,058 |
| One shared level, all 35 eligible cases | 7 | 28 | 20 | 16,642 |

The two additional cases are the exchanged assignment's fast target 10001 and slow reference 10024. Neither can fit two separated settings in its interval. Even the single-setting rule leaves six of the 41 forecast orders outside this screen. The event count includes the before and after references, eight identity challenges, two guards per arm and two repeats of every period. The 14,256-event difference for identical cases is a count in a model. Wall time, costs and real recovery rates are unknown.

At a ±650 ps request tolerance, no pair has a separating request even with zero forecast uncertainty. The synthetic instrument's ability to read deliberately distant thresholds does not establish enough precision for these models. Before purchasing access, measure the shared clock, pulse delivery, lane variation, hazard behavior and operating envelope of the integrated design independently. Without those checks no device comparison follows.

## Reproduce the evidence

Use Python 3.12 or later from the repository root. No CAD tool, network or device is required.

~~~sh
python3 -B -m bench.carrytile.common_pulse.check
python3 -B -m bench.carrytile.common_pulse.study
python3 -B -m unittest discover -s bench/carrytile/common_pulse -t . -v
python3 -B -m bench.carrytile.common_pulse.exercise build/pulse-example
cmp build/pulse-example/replay.json bench/carrytile/common_pulse/synthetic.json
~~~

Choose a fresh folder for the exercise. It regenerates 688 artificial transactions across both orders and both grids, writes the raw scope samples and checks their full receipt chains. The [summary](synthetic.json) contains only artificial evidence. Keep native records, confidential integration files and unreleased reports private. Before observing any device output, publish the exact authorized pretest bytes and digest as required by the [measurement protocol](../measurement.md#freeze-before-acquisition). Record the independent timestamp and approval. A digest alone cannot prove prior publication.

The [checker](check.py) has no dependency on the planner. The registered input rule uses one timing record per launch and destination. The later [two-direction query](../../../asic/carrytile/bypass/direction-results.md) addresses the missing-path problem. The two queries can rank the same input differently. Rebuild the pretest before transferring any schedule to a different query or integration. It independently reads the [timing table](../../../asic/carrytile/bypass/records/timing/endpoints.csv.z), recalculates bit transitions by addition, regenerates both targeted and reference inputs, and enumerates all integer settings between each pair of predictions. It checks all 63 answers in [periods.json](periods.json), including the proofs of incompatibility. The [tests](test_common.py) compare the grid solver with enumeration for all 4,600 small problems in their panel. They also compare two algorithms for the pulse constraints and reject altered evidence.

The first reference, 10002, has no eligible forecast pair. A separate 250-event test keeps three reference cases and changes just one repetition before both scan directions are generated. The receipt is valid but the mixed repetition in 10001 has no supplemental order. The genuine hidden case 10004 also has none. Case 10010 tests one hidden and one exposed bit separately. The [receipt controls](test_capture.py) also reject corrupted digests and mismatched reads.

## What is actually identified?

For a fixed input, layout, die and condition, let each method have a positive minimum passing period. Any fixed clock-path offset belongs to that threshold. For event j, the true common period x is in the measured interval [L,U]. Allow a signed shift of at most r on each lane and event. Pass means the threshold is at most x plus that shift. Failure is the strict opposite. All intervals for distinct captures and shifts are allowed to vary independently. Extra unmodeled correlations can make this an outer bound.

A failure implies a threshold strictly above L − r. A pass gives an upper limit U + r. Intersect these with positivity for each lane. Write Δ for Direct minus Neural. Subtracting the separate threshold intervals gives an open interval for Δ. Each finite endpoint is open because one strictly open lower endpoint participates in the difference.

* When Direct passes and Neural fails on the **same** pulse, also require Δ < 2r.
* In the opposite case require Δ > −2r.
* With different pulses neither inequality follows.

These bounds are sufficient as well as necessary in this model. For every trial, take the greater of L and each passing threshold minus r. This choice for x is at most U and strictly smaller than every failing threshold plus r. Each lane can now choose a permitted shift. [The second solver](bounds.py) retains individual pulse variables, constructs a graph of difference constraints and preserves the strict inequalities on each path. The gate still withholds results for mixed repeats or overlapping levels even when an unconstrained mathematical projection would exist. Empty intersections invalidate the model. The program rejects differences between the solvers.

The [three-level artificial example](synthetic.json) has a separate closed interval of [−21,080, +1,080] ps on the original assignment. The strict separate-pulse calculation still straddles zero. The shared interval is (−21,080, 0) ps when r is zero. Direct is strictly faster under that assumption, even though the lower bound on the penalty of choosing Neural is zero. At r = 1 fs the upper limit is +2 fs and either sign is possible. At 50 ns, physical lane zero passes and lane one fails in both assignments. Exchanging the method placements changes the name of the winner. With four levels the original closed interval is [−21,080, −4,920] ps. The selected bit, whole word and bypass remain distinct endpoints.

### Read an existing capture privately

The following command replays a complete [E matched pretest](../selector.md) and its raw inputs. It cannot operate an instrument. To rehearse, use one of the generated folders, the two hashes in its `digests.json` and omit `--documents`. An operator declaration requires the six integration documents, the previously published authorized pretest and its digest, and the independently recorded completion digest.

~~~sh
python3 -B -m bench.carrytile.common_pulse.replay "$PLAN" "$RAW" \
  --plan-sha256 "$FROZEN" --receipt "$RECEIPT" --documents "$DOCS"
~~~

The supplement preserves the original decision, the source label and separate signed bounds. Positive favors Neural, negative favors Direct. Open endpoints are expressed as exact fractions of a femtosecond. Null endpoints are unbounded. A null sensitivity table means unavailable evidence or a failed gate. A report cannot authenticate hardware, promote a synthetic trace to a measurement or authorize model training.

## How the minimum is checked

Use integer picoseconds for requests. Let g denote clock tolerance, a the symmetric forecast radius, and F and S the predicted faster and slower thresholds. To guarantee different outputs for all modeled errors, a request t must satisfy

~~~text
t − g ≥ F + a          t + g < S − a
~~~

With a common period, a single such request suffices for a conditional sign. Two requests strictly more than 2g apart force disjoint brackets when both runs are valid. The count is minimized for these stated requirements. The calculation does not optimize over alternative detectors or adaptive experiments. All guarantees assume the required pretest gates, including consistent repeats. Circuit timing is rounded only when converting the inequalities to integer request limits.

Let C(t) count chosen levels up to t, and s = 2g + 1. Every required closed interval [l,h] of demand k gives C(h) ≥ C(l − 1) + k. Counts cannot decrease. At most the ceiling of (v − u)/s settings fit in (u,v]. We impose this for every pair of interval boundaries. A nonempty sweep needs at least two levels. We allow one additional spacing on the right to pad a one-point solution. Empty panels require no pretest.

Each certificate step is [u,v,w] and asserts C(v) ≥ C(u) + w. The steps form a chain. A sum equal to the number of levels proves minimality when the separate coverage and spacing checks pass. A positive sum on a closed chain proves infeasibility. The [solver](grid.py) places points as early as possible within each count span. Failure of that placement would require a contiguous run exceeding the corresponding packing bound.

For example, with g = 50 ps and a = 0, all 28 individually feasible closed-bracket cases cannot coexist. Two required intervals are [30,714, 30,822] and [30,735, 30,890] ps. Each needs two points, but only two fit in their union and at most one fits in the intersection. The four-step certificate has weights +2, −1, +2, −2, giving a contradiction.

These are computational constraints. The experiment remains on **HOLD** even when a grid exists.
