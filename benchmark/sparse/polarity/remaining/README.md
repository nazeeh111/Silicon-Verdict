# Which layouts can change a timing comparison?

**Historical scope.** This page records the original selective calculation. The [separate subsequent census](../consensus/) placed the 37 omitted tasks and resolved their qualification.

Only eleven of 48 four-tap filter tasks needed routing to compute the four **paired differences** defined in the [follow-up protocol](plan.md). We mapped all 480 implementations and routed ten candidates under two pin assignments on each of those eleven tasks. **220 of 960 layouts** were built. All eleven menus passed the isolated-block checks. On the other 37 tasks the rules chose identical sources. Their contribution to each difference is zero whenever the task is eligible. We have no routed measurement of their absolute performance or qualification.

[Original sample](../) · [Registration](https://github.com/nazeeh111/Silicon-Verdict/commit/27b23997fa45e7d86f66887c7f768f8d9cf01e79) · [Pre-placement freeze](https://github.com/nazeeh111/Silicon-Verdict/commit/8bca2ff28e756df6230af0d1ea00246c1ad5a173) · [Selection reasoning](forecast.md) · [All 48 decisions](choices.csv) · [Task losses and differences](records/tasks.csv) · [All 480 rows](records/timing.csv) · [Exact totals and bounds](records/summary.json) · [Perturbations](records/sensitivity.json)

## Results on the remaining 48 tasks

**The primary prediction failed.** Agreement required a source change and a strict improvement over the fastest mapped choice. It did neither. The two fits agreed on a map on 38 tasks. They disagreed on ten, where the rule retained the mapped winner. The other comparisons are secondary. They use the same fixed fits from the [first experiment](../forecast.md). This adaptive follow-up began after its ballot was known. There were no new training examples.

A selector picks a single source. For every pin assignment and library corner, subtract the fastest of the ten routed periods from the period of the selected implementation. Its loss is the largest of the six resulting shortfalls. **Savings are mapped loss minus selected loss** in ps. Positive values favor the selector. The task CSV stores integer femtoseconds and leaves absolute losses blank for unobserved tasks. The full-population mean assumes every unobserved menu would qualify. The right column instead allows any number to qualify. These are deterministic bounds, without a population model.

| Rule | Source changes | Help / tie / hurt on the 11 | Total savings | Mean over 48 | Possible mean over eligible tasks |
|---|---:|---:|---:|---:|---:|
| Agreement | 0 | 0 / 11 / 0 | 0.000 | 0.000 | 0.000 to 0.000 |
| Arithmetic | 7 | 3 / 4 / 4 | −365.706 | −7.619 | −33.246 to −7.619 |
| Filter | 3 | 2 / 8 / 1 | 82.780 | 1.725 | 1.725 to 7.525 |
| Pooled | 3 | 2 / 8 / 1 | 108.457 | 2.260 | 2.260 to 9.860 |

All 13 source changes also changed mapped bytes. Two tasks triggered both Filter and Pooled. The seven Arithmetic changes cost 365.706 ps in total. Three changes helped and four hurt. On `p2v2`, replacing Digits with Contract alone added 179.373 ps.

The two favorable Pooled changes are the same ones that helped Filter. Switching from Digits to Weave on `p4v3` saved 88.501 ps. Switching from Contract to CSA on `p7v4` saved 43.078 ps. On `p5v7` the registered tie rule selected Direct and cost 23.122 ps relative to Digits. Those three choices account for the entire 108.457 ps improvement. The 37 unseen tasks supply no further successes. Sharing predictions across the two rules precludes treating the gains as independent replications.

### Initial and combined populations

Keep the original sixteen and the later set separate when interpreting the result. The last three columns are descriptive over the fixed family of 64 related functions. We observed 27 complete menus and 540 layouts across both studies. These are static timing estimates on IHP SG13 CMOS5L, with no physical chip, power, yield or cost measurements.

| Rule | Initial total | Initial mean | Combined total | Mean over 64 | Possible mean over eligible tasks |
|---|---:|---:|---:|---:|---:|
| Agreement | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 to 0.000 |
| Arithmetic | 0.000 | 0.000 | −365.706 | −5.714 | −13.545 to −5.714 |
| Filter | −50.557 | −3.160 | 32.223 | 0.503 | 0.503 to 1.193 |
| Pooled | 0.000 | 0.000 | 108.457 | 1.695 | 1.695 to 4.017 |

Write $D$ for a selector's total savings on the $C$ confirmed eligible menus. Each of the $U$ skipped tasks contributes exactly zero to the difference whenever it is eligible. With no other exclusions the possible means are $D/(C+j)$ for integers $0\le j\le U$. The endpoints are attained at $j=0$ and $j=U$ in either order. We use all 11 observed menus in every follow-up comparison, even when only another rule caused a task to be routed. All 38 possible denominator counts have been checked. A failed required menu would prevent a full-population result. With no confirmed tasks an empty denominator and a zero conditional mean are distinct.

### Sensitivity after freezing the choices

Perturb any source at each setting by up to the given radius. Both decisions must see the same table, including its competitors. The table gives the range for **total savings on the follow-up**, in ps. These checks were added to the registered comparisons. They assume independent bounds across entries and across tasks. No probability of fabrication error is implied.

| Rule | Radius 5 ps | Radius 10 ps | Radius 25 ps |
|---|---:|---:|---:|
| Agreement | 0.000 to 0.000 | 0.000 to 0.000 | 0.000 to 0.000 |
| Arithmetic | −465.706 to −267.731 | −565.706 to −162.117 | −796.309 to 161.156 |
| Filter | 42.780 to 117.119 | 2.502 to 156.846 | −142.361 to 275.645 |
| Pooled | 58.457 to 152.796 | 8.179 to 192.796 | −155.499 to 312.796 |

The two favorable secondary totals remain positive at a 10 ps radius on the 48 tasks. Each can change sign at 25 ps. The conclusion about Filter at 10 ps does not extend to the combined total. The earlier switch on `p0v6` makes the combined range −72.806 to 126.289 ps.

## Why route the whole menu on a changed task?

Take two hypothetical periods per candidate. With A = (11, 10) and B = (10, 12), losses are 1 and 2. Add C = (7, 14) and losses become 4, 3 and 4. The preferred choice between A and B reverses even though neither period changed. We kept the full menu, including implementations no rule selected.

### A worst-case query bound

Here a query reveals all three corner periods for one source and one pin assignment. Suppose all tasks are eligible, predictions are fixed, and all we know of the timing tables is positivity and strict ordering from fast to typical to slow within each source and orientation. In this model **220 queries are sufficient and necessary in the worst case** for the vector of four exact totals. This is an information bound for these decisions. Additional trusted constraints on timing or identical implementations can lower it. The result does not establish manufacturing cost or the smallest number of actual EDA runs.

For each changed task take the baseline A and any one different selected source B. Use the following synthetic times on both pin assignments. Add 5 to all typical values and 10 to all slow values. The shifts preserve every loss.

| Source | Typical before shift | Slow before shift | Fast |
|---|---:|---:|---:|
| A | 11 | 10 | 11 |
| B | 10 | 11 | 10 |
| Every other source | 11 | 11 | 11 |

A and B both have loss 1. For any *one* missing source and pin, change exactly one number before the shifts. For A increase typical to 12. For B increase slow to 12. For any other source lower typical to 8. Each modification respects corner order after the shifts and changes the A versus B loss difference by one in magnitude. All other query answers stay identical. Use the same nominal construction on every changed task. An exact algorithm stopping early on this input cannot distinguish it from at least one alternative with a different total. This argument covers adaptive querying. [The executable check](queries.py) tests all 220 modifications. Routing the registered union gives the matching upper bound.

## Provenance and checks

Each pre-placement report and every new layout is bound to a pinned Git object. The [mapping history](forecast.md) includes the corrected preflight. The [placement driver](https://github.com/nazeeh111/Silicon-Verdict/commit/7945a0682bf85b7b93d71d247660d30b403ee741) accepts only the [published union](decisions.json) and requires identical mapped bytes. The first [middle-batch attempt](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52050381944) stopped at a library download with HTTP 503 before placement. It produced no artifact. The retry used the same commit and ballots.

| Batch | Tasks | Public run | Raw layouts, proofs and endpoint reports |
|---|---|---|---|
| A | p2v2, p2v4, p2v6, p4v0 | [52050364723](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52050364723) | [369ce27476fc](https://github.com/nazeeh111/Silicon-Verdict/tree/369ce27476fcd6959b1656b5c71f2abe28f9476f/audit/sparse/records) |
| B | p4v2, p4v3, p4v4, p5v7 | [52051139777](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52051139777) | [a04d25275c9d](https://github.com/nazeeh111/Silicon-Verdict/tree/a04d25275c9d76884e64c8fdeb1cef7df32c7416/audit/sparse/records) |
| C | p7v3, p7v4, p7v6 | [52050398978](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52050398978) | [8dcacbd31f97](https://github.com/nazeeh111/Silicon-Verdict/tree/8dcacbd31f974497f4216cd3a582718ef78fd5af/audit/sparse/records) |

The preliminary mapped timing screen reported 50 electrical limit violations on 27 candidates. None was a selected source. No candidate was removed. All 220 routed layouts passed the prescribed signal, clock and connectivity checks. The two-register-bank function was checked on every 24-bit input at source and mapping, and for each routed layout. Internal route checks do not replace a full foundry deck or the test of an integrated chip.

Run the following with Python 3.12 or later from the repository root. The first five commands work offline. The two raw passes also fetch the archive objects. Once local, omit `--fetch`.

~~~sh
python3 -Bu -m benchmark.sparse.polarity.remaining.audit
python3 -Bu -m benchmark.sparse.polarity.remaining.score
python3 -Bu -m benchmark.sparse.polarity.remaining.check
python3 -Bu -m benchmark.sparse.polarity.remaining.queries
python3 -Bu -m unittest -v benchmark.sparse.polarity.remaining.test_score
python3 -Bu -m benchmark.sparse.polarity.remaining.maps --raw --fetch
python3 -Bu -m benchmark.sparse.polarity.remaining.layout --raw --fetch
~~~

The checker reconstructs votes, the selected set, 660 periods from slacks, full-menu losses, perturbation bounds, paired totals and every eligible denominator. The [initial ledger](../records/tasks.csv) is pinned separately and has its own [independent replay](../verify_results.py). Unobserved rows have no invented periods. **The manufacturing hold remains in place.**
