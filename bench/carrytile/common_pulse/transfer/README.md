# Which clock settings still work after a timing query changes?

**A grid can cover more tests and lose most of its previous comparisons.** Asking for both ending directions changes how we select paths on the same two routed 32-bit adders. A fixed 36-setting sweep went from 33 covered cases to 100. Only six were covered in both analyses. This is a design study on existing data. **Hardware and fabrication remain on HOLD.**

[Read the seven-page paper](../../../../output/pdf/clock-coverage.pdf) · [Rebuild it from source](../../../../paper/periods/) · [Registered comparison](https://github.com/nazeeh111/Silicon-Verdict/commit/b5200c7bdce194ff9aedeb423250bd8c6c63603d) · [Model results](results.json) · [Separate follow-up](balance-plan.md) · [Worst-configuration results](balance.json) · [Pulse assumptions](../)

**Sampled clock follow-up.** An idealized clock reader can change which schedules qualify. With six settings and two required hits, increasing the rate from 55 to 56 GSa/s lowers the best minimum from 12.5% to 3.125% at exact delivery. It returns to 12.5% at 57 GSa/s. [See the missing picosecond](sampling.md) or [compare all 84 tested rates](https://nazeeh111.github.io/Silicon-Verdict/rates/). These are calculations on the same forecasts.

## What changed?

The original timing report retained a single direction at each destination bit for each carry launch. A real sum may change that bit in the other direction. A second report kept both the rising and falling alternatives. We calculate the latest eligible path in each lane. We keep the same [first 64 unfiltered operand triples](../../../../asic/carrytile/bypass/population.md), two targeted triples per configuration, both lane assignments, three library corners, physical design and wiring parasitics. Every assignment and corner contributes 66 cases. The three corners are sensitivity analyses on the same two layouts.

| Arm | Cases | Originally ranked | Newly ranked total | Gained | Lost | Retained |
|---|---:|---:|---:|---:|---:|---:|
| Targeted | 12 | 9 | 9 | 0 | 0 | 9 |
| Reference | 384 | 32 | 171 | 168 | 29 | 3 |

Both selected result bits must differ from their stored initial values for a missed write to be detectable. The predicted gap must strictly exceed 50 ps in magnitude for a ranking. In the reference stream the new query supplied missing paths on 288 cases and changed at least one nominated bit on 94 others. It still left 213 hidden. No order reversed among the three retained ranked reference cases. The twelve targeted cases alone would conceal the change in eligibility.

## Transfer the original schedules without tuning

A request counts when it would pass the predicted faster method and fail the slower one over the whole timing box. We use ±25 ps static model uncertainty in each threshold and ±25 ps delivered-clock tolerance. A single separating setting identifies a strict order only if the two lanes share the same true period with fixed thresholds. A second, sufficiently separated setting gives disjoint conservative period brackets. The [original pulse study](../) explains the gates, synthetic controls and limits of this distinction.

| Original schedule | Earlier coverage | Replayed on expanded query | Retained | Gained | Lost | Changed bypass mask among new covered set |
|---|---:|---:|---:|---:|---:|---:|
| 18 settings, one separator | 33 | 117 | 6 | 111 | 27 | 9 |
| 20 settings, one separator | 35 | 118 | 7 | 111 | 28 | 9 |
| 36 settings, two separators | 33 | 100 | 6 | 94 | 27 | 8 |

Every retained case was targeted and its predicted winner stayed fixed. None of the 27, 28 and 27 previously covered reference cases survived on the respective schedules. In the 36-setting row those 27 losses involve just six distinct operand triples. The 94 new reference cases involve 29 distinct triples. Counts across layouts and corners do not measure independent replication. The endpoint is the zero-mask addition. A mismatch in the last column means the new bit would need a different matched bypass setting. It earns no credit as a measured control. Retain the original pretest and prepare new physical predictions and controls before using a different query in a laboratory.

In the expanded panel, 178 ranked pairs are individually eligible for one separating setting. A joint grid needs at least 23 settings and achieves that bound. For the 174 pairs individually eligible for two settings, 43 settings suffice and are necessary. A single-separator analysis on those same 174 cases needs 21. The deposited schedule includes a lower bound chain or a contradiction, checked separately from the search.

## A fixed four-setting budget

Now weight all 2^65 ordered operand and initial carry triples uniformly within each configuration. Keep invisible and unranked inputs in the denominator. The affected class determines which output bits change. Each distinct selected bit fixes one bit of the stored operand Q for an exposed write. The weighted total counts each covered input once. No independence assumption between lanes is used.

The objective is the mean of the six coverage fractions. A point in the table is a percentage of **all inputs**. Four requested periods would cost 3,970 events per original 66-case pretest, including controls and repeats. We do not physically sweep all 2^65 inputs.

| Query and scheduling rule | One separator | Two separators |
|---|---:|---:|
| Earlier query, best equally spaced | 5.7295% | 3.2553% |
| Earlier query, best unrestricted | 9.2123% | 4.7201% |
| Earlier equally spaced settings scored on expanded query | 6.2508% | 3.3856% |
| Earlier unrestricted settings scored on expanded query | 11.9147% | 5.7293% |
| Expanded query, best equally spaced | 11.2142% | 5.9896% |
| Expanded query, best unrestricted | 19.8569% | 9.4402% |

Reoptimizing on the expanded query changes the mean by **7.9422 percentage points** under the one-separator rule and **3.7109 points** under the two-separator rule. These are exact model-objective comparisons to displayed precision. They do not estimate manufacturing yield or a speedup. The expanded query offers at most 40.1346% and 38.7506% respectively even before requiring all intervals to share a finite schedule. At ±650 ps tolerance, none of the ranked pairs admits even one separating request.

## Can every configuration receive a useful test?

**This was a follow-up.** We saw the mean-optimized result before [fixing this objective](https://github.com/nazeeh111/Silicon-Verdict/commit/203155264ba801bba5255e7e0733c3c96c25a2b0). We maximize the lowest of the six modeled fractions, then the mean, then use the lexicographically earliest increasing grid. There is no prior over actual process conditions.

| Four requests, single separating level | Original typical | Original fast | Original slow | Exchanged typical | Exchanged fast | Exchanged slow | Mean |
|---|---:|---:|---:|---:|---:|---:|---:|
| Best mean | 0% | 31.25% | 28.13% | 0% | 25.39% | 34.38% | 19.86% |
| Best minimum | 31.25% | 15.63% | 15.63% | 25.00% | 12.89% | 15.63% | 19.34% |

Here is the cost at both the fixed budget and the minimum budget. All fractions include inputs that cannot be ranked.

| Separators per input | Requests | Highest mean | Mean when protecting the minimum | Best minimum | Mean cost in percentage points |
|---:|---:|---:|---:|---:|---:|
| 1 | 3 | 15.1694% | 14.6486% | 12.5000% | 0.5208 |
| 1 | 4 | 19.8569% | 19.3361% | 12.8906% | 0.5208 |
| 2 | 4 | 9.4402% | 9.4402% | 0% | 0 |
| 2 | 6 | 14.1277% | 14.1277% | 12.5000% | 0 |

With one separator, the mean falls by exactly 1/192 of the full population at both budgets. At four requests the minimum rises from zero to 33/256. With two separators the mean and minimum objectives select the same grids at each budget. The three corners occupy disjoint period bands. One useful request cannot serve two corners. Four cannot protect a positive minimum under the stronger two-setting rule. Six are necessary and sufficient.

At fixed ±25 ps forecast uncertainty the last integer tolerances with a positive fraction in every configuration are **139 ps** for four requests and one separator, and **54 ps** for six requests and two separators. These limits concern *some* exposure per configuration. They neither guarantee 12.5% at the boundary nor establish a feasible clock, stable lane timing or usable chip.

The proof uses three timing bands that stay disjoint throughout the search. Each band must give both assignments a nonzero result. At ±139 ps the fast corner needs separate requests for the two layouts. At ±140 ps the exchanged fast layout has no eligible request. For the stronger rule the fast corner has one pair of windows sharing two sufficiently separated settings at ±54 ps and none at ±55 ps. In `balance.json`, a `null` entry in `next_band_demands` means the band cannot fit the remaining budget. The cause matters. At ±55 ps four original and five exchanged fast windows still support pairs, but the two sets of windows are disjoint. The fast corner needs four settings and each other corner needs at least two. **Eight settings are necessary and sufficient** in this model. The [regression test](test_balance.py) checks 30235, 30346, 32446, 32557, 44625, 44736, 69420 and 69531 ps against both the class table and the raw timing rows. Its weakest fraction is just 1 in 16,777,216. At ±140 ps no extra settings can restore the missing fast window.

The boundary witnesses are particularly weak. At ±139 ps the least-covered assignment in the stored example receives only 1 in 33,554,432 inputs. At ±54 ps that figure is 1 in 2,048. A positive floor alone is a poor reason to fund a device trial.

## Requiring one eighth of the inputs

A [third calculation](https://github.com/nazeeh111/Silicon-Verdict/commit/cf07099d1b73cad264cdbf293350eed743d6f03c) uses the known 12.5% floor as an illustrative minimum in each of the six configurations. We selected it after the earlier comparisons. No instrument or workload has been measured. The table gives the **largest symmetric clock tolerance** in integer picoseconds. The independent static allowance stays at 25 ps.

| Separators | Settings | Any positive coverage | At least one eighth | Best minimum at the next ps after the one-eighth limit |
|---:|---:|---:|---:|---:|
| 1 | 3 | ±110 ps | ±71 ps | 1/32 at ±72 ps |
| 1 | 4 | ±139 ps | ±95 ps | 1/64 at ±96 ps |
| 2 | 6 | ±54 ps | ±35 ps | 1/32 at ±36 ps |

In each row the fast corner sets the limit. At ±71 ps the two windows for a common fast input class overlap at exactly 30251 ps. At ±72 ps the original window ends at 30250 and the exchanged one begins at 30252. With four settings we can spend two in the fast band. At ±96 ps the original window for that class vanishes. For two separators at ±35 ps, both windows contain the interval from 30215 to 30287 ps, enough for two requests at least 71 ps apart. At ±36 ps the overlap shrinks to a span of 70 ps while the required gap grows to 73 ps. Other classes can still be tested. The calculations below bound their contribution.

[Full certificates](coverage.json) include the highest minimum on both sides of each limit. A missing witness means no grid at that budget can cover all configurations with a positive fraction. The counts are out of 2^65 inputs per configuration. At ±139 ps the best minimum is 1 in 16,777,216, twice the fraction of the earlier feasibility witness. The earlier search only needed to find a positive value.

The [first calculation](coverage.py) maximizes the minimum at each band by moving one or two settings left to interval starts or the spacing limit. The [second](protect.py) enumerates cells of constant membership from the raw timing paths. For each split of the budget between bands, the weakest of the three band maxima is both an upper bound and attainable. The bands are always far enough apart to combine the three choices. Higher tolerance shrinks every window and increases the minimum spacing, so adjoining integer checks certify the limits. The example intervals and exact integer endpoints have [executable tests](test_coverage.py).

## How to check the calculation

An integer setting t separates thresholds F and S (faster and slower in ps) when t − g ≥ F + a and t + g < S − a, for request tolerance g and static uncertainty a. Keep consecutive requests at least 2g + 1 ps apart. The intersection is a closed integer interval after rounding. Each distinct carry class contributes the weight of exposed inputs only when enough settings lie inside that interval.

* For free grids, left-shift each point to the last start of a window containing it or to its earliest allowed position after the previous point. No hit is lost. For one hit, new credit at a point comes from intervals excluding the previous point. For two hits, credit the intervals containing the last two points and excluding the one before them. At any fixed final point an earlier predecessor with an equal or better score and appropriate tie priority dominates a later one. [The search](optimize.py) implements this recursion.
* For uniform grids with spacing s, hitting k consecutive settings starting at index p requires a first setting between l − ps and h − (p + k − 1)s in an interval [l,h]. The smallest spacing supporting an optimum is either the minimum allowed or forced by one translated lower and one translated upper limit. Enumerate those integer crossings and all rounding slack. Break ties by smaller spacing then earlier start.
* The [separate C++ solver](oracle.cpp) uses a suffix recursion and enumerates every potentially useful integer spacing. All population weights are divisible by 2^30. The solver removes that factor to keep the arithmetic exact in signed 64-bit integers. The [independent checker](verify.py) reads the raw path slots and enumerates the stored operand bits to reconstruct input weights. [Another checker](protect.py) partitions the integer axis by window membership to verify the floor and both tolerance boundaries.

Run these commands with Python 3.12 or later. The last command needs a C++17 compiler. It checks 58 grid optima and tie choices. No result or command here enables equipment.

~~~sh
python3 -B -m bench.carrytile.common_pulse.transfer.study
python3 -B -m bench.carrytile.common_pulse.transfer.balance
python3 -B -m bench.carrytile.common_pulse.transfer.coverage
python3 -B -m unittest discover -s bench/carrytile/common_pulse/transfer -t . -v
python3 -B -m bench.carrytile.common_pulse.transfer.verify
python3 -B -m bench.carrytile.common_pulse.transfer.protect --optimal
~~~

The prior [pin study](../../../../asic/carrytile/bypass/pin-results.md) checked the matched paths under settled Boolean logic. These results cannot resolve dynamic hazards, analog behavior, part-to-part variation or a lane-specific error in the pulse. No layout is approved for fabrication.
