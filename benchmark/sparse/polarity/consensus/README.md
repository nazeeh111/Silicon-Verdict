# What does a learned search find when the decisions agree?

**The prediction of lower loss failed.** On 37 previously unplaced tasks the new rule chose the fastest mapped implementation every time. The separate search for reversals found 56 in 111 nominated pairs, compared with 48 from the closest mapped margins. The only reversal with both margins above 50 ps came from the reference sample. Every result here is from a software flow for IHP SG13CMOS5L.

[Protocol](https://github.com/nazeeh111/Silicon-Verdict/commit/ebf60a3d72b36ae0a7e6f29bf323d65a39060d8b) · [Forecast](https://github.com/nazeeh111/Silicon-Verdict/commit/d158cdeafa686be36d1e448e621e8745c0add86b) · [What was known before layout](forecast.md) · [Source decisions](records/tasks.csv) · [Routed periods](records/timing.csv) · [Pair comparisons](records/comparisons.csv) · [Full census](records/census.csv) · [Results](records/summary.json)

## Design

Take the 37 tasks that four earlier timing rules agreed on. Their six-period timing tables were still missing after the [selective test](../remaining/). We already knew the mapped features, the earlier decisions and the prior studies' scores. The 37 are related to the [64 parent filters](../../fir/) by a change of sign. This is a prospective test of the layout stage on a selected set. The result does not estimate transfer to unrelated designs or to physical devices.

For each parent, refit the locked ridge regression excluding every parent with that coefficient magnitude pair. Predict all ten methods in six conditions. Add that parent's error table to the target predictions, matching source labels and preserving correlations within each table. Repeat for all 64 parents. Scenarios minimizes total worst-setting loss across those tables. Tail minimizes the largest eight losses summed and Average takes extrema after averaging the tables. All three retained the baseline. The [forecast audit](audit.py) reconstructs eight sets of normal equations by pairwise differences and checks the predictions and search lists.

The software mapped 370 distinct sources to 361 distinct mapped netlists in this set. None of those mapped digests appeared in the routed parent, initial or selective sets. All nine duplicate-map pairs within these tasks have identical periods. We retained their original method identities. The mapped screen had 50 electrical violations on 27 sources. No mapped winner had one. All 740 layouts passed the registered timing, routing, antenna, clock, annotation and connectivity screens. The two-register function was checked at source, mapping and placement against the arithmetic reference over all 16,777,216 binary inputs. These are block checks, with no foundry acceptance or board evidence.

## Choosing a circuit

At each setting subtract the fastest of the ten periods from the selected period. Take the maximum over three cell corners crossed with two pin assignments. An optimum minimizes that maximum, which may still be positive. Each rule gets one choice before layout. A switch means a different source than the fastest mapped option. The loss columns are in ps.

| Rule | Mean | Worst | Optima | Loss >50 | Source switches | Distinct-map switches | Total saving |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mapped and Scenarios | 17.126 | 106.184 | 29 | 5 | 0 | 0 | 0.000 |
| Alphabetical tie break | 16.965 | 106.184 | 26 | 5 | 16 | 15 | +5.969 |
| Six conventional controls | 20.180 | 90.015 | 26 | 6 | 4 | 4 | −112.996 |
| Parent optimum | 26.598 | 125.447 | 24 | 9 | 12 | 12 | −350.476 |
| Earliest settling tick | 91.618 | 365.728 | 13 | 19 | 21 | 21 | −2,756.193 |
| Direct | 181.031 | 628.272 | 9 | 23 | 21 | 21 | −6,064.498 |
| Minimum area | 470.680 | 974.359 | 4 | 32 | 32 | 32 | −16,781.478 |

All 16 mapped ties were Direct versus Balanced. Favoring Balanced helped four times, hurt eight times and left loss unchanged four times among those 16. Removing magnitude pair 1 turns its 5.969 ps advantage into a 6.138 ps deficit. Scenarios made no change even when the mapped leader was tied. Its zero contrast persists under every perturbation of the common table for fixed choices and fixed eligibility. The [paired sensitivity record](records/sensitivity.json) includes 5, 10 and 25 ps budgets.

## Choosing which comparisons to inspect

**[How costly were the reversals?](cost/)** At one distinct pair per task Scenarios exposed one more reversal than Margin but 29.904 ps less total delay. At three source nominations per task Scenarios exposed 404.980 ps more. These exploratory costs use the already published pairs and routed periods.

**[Timing sensitivity](ordering/).** With the mapped periods fixed, the eight-reversal advantage over closest margins can first disappear at 5.1175 ps of error in routed typical timing. Allowing error in both stages makes the boundary open at 2.901 ps. The possible changes are calculated after scoring, with the original nominations held fixed.

Count a reversal only when a strict mapped order flips under the larger of the two routed typical periods. We recorded 118 reversals and 46 ties among 1,665 pairs. Of those pairs 1,619 had strict mapped orders. Each search chooses three with a strict order on each task, for 111 selections apiece. Reference uses a digest order. Simulation prioritizes the sign of the unit-delay disagreement. Margin chooses the closest mapped periods. Scenarios ranks the number of reversals across the 64 residual tables. Each uses the [published tie rules](plan.md).

| Search | Reversals | Tasks with a reversal | Both margins >50 ps | Reversals after keeping first per map |
|---|---:|---:|---:|---:|
| Reference | 6 / 111 | 6 | 1 | 6 / 107 |
| Simulation | 14 / 111 | 11 | 0 | 13 / 107 |
| Margin | 48 / 111 | 30 | 0 | 45 / 106 |
| Scenarios | 56 / 111 | 32 | 0 | 52 / 105 |

The two leading searches share 75 pairs and 40 reversals. Among their exclusive pairs Scenarios found 16 of 36 and Margin found 8 of 36. Scenarios found more on ten tasks, fewer on four and the same number on 23. Counting shared circuits or the six settings as independent trials would distort uncertainty. These comparisons are secondary. The 37 full menus were collected separately, so search counts do not measure resources spent on building just a shortlist.

The large reversal was Digits versus CSA on `p3v0`. Digits led by 56.006 ps after mapping. Its worse typical period after layout was 2,386.538 ps, against 2,332.973 ps for CSA. That is a 53.565 ps reversal. **Zero of the 64 scenarios predicted it.** The reference sample included it. A high hit count can miss the rare, high-margin case.

## What became observable later?

The [earlier experiment](../remaining/) used 220 layouts to compute the four differences on 48 tasks. Routing the 740 skipped layouts here establishes qualification and absolute costs on all 48. Together with the [initial 16](../) this is a full census of 640 sources and 1,280 layouts, with 3,840 period estimates. The fixed-choice estimates conditional on complete eligibility now agree with the realized static timing totals in every comparison. The later census has its own cost. It does not turn the adaptive stages into one blind trial.

| Selector | Total loss on 64 (ps) | Mean loss (ps) | Saving versus mapped (ps) |
|---|---:|---:|---:|
| Mapped | 1,497.031 | 23.391 | 0 |
| Agreement | 1,497.031 | 23.391 | 0 |
| Arithmetic | 1,862.737 | 29.105 | −365.706 |
| Filter | 1,464.808 | 22.888 | +32.223 |
| Pooled | 1,388.574 | 21.696 | +108.457 |

The [shared error analysis](../bounds/) and its [method-wide extension](../bounds/permanent.md) still apply. Each term with the same decision is zero under any common perturbed table.

## Explore the cases

[Timing reversals](https://nazeeh111.github.io/Silicon-Verdict/polarity/) shows the full pair list, the four shortlists with selection ranks, and the precise boundaries for three error models. The second view compares five earlier rules using all six timing settings. Select the sample to see which stage accounts for each saving. Exported CSV values use femtoseconds.

Open [the local copy](../../../../docs/polarity/index.html) offline, or verify its inputs with `python3 -B -m benchmark.sparse.polarity.consensus.viewer` and `node test/polarity.cjs`. The viewer is generated from eight digest-checked tables and records. The exact analysis always uses the full Scenarios and Margin lists, even when the displayed pairs are filtered.

## Verification

From the repository root use Python 3.12 or later. The first three commands work offline. The last retrieves the nine public raw archives. Omit `--fetch` if the Git objects are available locally.

~~~sh
python3 -Bu -m benchmark.sparse.polarity.consensus.score
python3 -Bu -m benchmark.sparse.polarity.consensus.check
python3 -Bu -m unittest discover -s benchmark/sparse/polarity/consensus -t . -v
python3 -Bu -m benchmark.sparse.polarity.consensus.admit --raw --fetch
~~~

The [independent checker](check.py) rebuilds 2,220 periods from endpoint slacks, checks the arithmetic proofs and recounts every loss, switch, tie and pair. The source revision [52596427](https://github.com/nazeeh111/Silicon-Verdict/commit/52596427204a8c42dbf19414e9cae0410b9efacd) follows the [public decisions](decisions.json). Each batch has one successful attempt. The [run index](records/runs.json) binds each run, source, archive commit and manifest digest. The [replay rule](attempts.py) forbids silently replacing an earlier verified result.

| Batch | Tasks | Run | Full archive |
|---|---:|---|---|
| A | 4 | [52079868204](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52079868204) | [352fc4c9d2b4](https://github.com/nazeeh111/Silicon-Verdict/tree/352fc4c9d2b49077492b8bf7614e76e5ac10e98b/audit/sparse/records) |
| B | 4 | [52080023939](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52080023939) | [920807fb616d](https://github.com/nazeeh111/Silicon-Verdict/tree/920807fb616d774789d6c59dff17bbd36c569752/audit/sparse/records) |
| C | 4 | [52080066812](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52080066812) | [90a87626bee1](https://github.com/nazeeh111/Silicon-Verdict/tree/90a87626bee1fba0d89995372474503e4ca0a2ec/audit/sparse/records) |
| D | 4 | [52080915607](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52080915607) | [8802db54ab70](https://github.com/nazeeh111/Silicon-Verdict/tree/8802db54ab700230a0093df79ed0c4927d2abc6a/audit/sparse/records) |
| E | 4 | [52080956364](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52080956364) | [5810a676186d](https://github.com/nazeeh111/Silicon-Verdict/tree/5810a676186d3d6df652288d75c16e29497cab00/audit/sparse/records) |
| F | 4 | [52080993349](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52080993349) | [d0a4c98805d9](https://github.com/nazeeh111/Silicon-Verdict/tree/d0a4c98805d9da29979950b6afb22dfafa334876/audit/sparse/records) |
| G | 4 | [52082028331](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52082028331) | [09b3d6e2a517](https://github.com/nazeeh111/Silicon-Verdict/tree/09b3d6e2a517df5ef235998f370af58ae18c0c8c/audit/sparse/records) |
| H | 4 | [52082096784](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52082096784) | [146644833936](https://github.com/nazeeh111/Silicon-Verdict/tree/14664483393648adf07764fb26f614d54fd18d51/audit/sparse/records) |
| I | 5 | [52082451234](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52082451234) | [c11274d8d446](https://github.com/nazeeh111/Silicon-Verdict/tree/c11274d8d44689b89ea3efd990aa31efe024132a/audit/sparse/records) |

There were no measurements of a Silicon Verdict board or fabricated device. Manufacturing remains on hold.
