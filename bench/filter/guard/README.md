# Which readings still settle the choice?

**The clock assumption can decide the result.** In 17 menus built from an external oscillator archive, the same device had the best recorded period at all 354 individual settings. Allowing a 5% scale factor shared by all devices at a setting preserves the exact choice in every menu. Letting the factor vary separately for each device removes the guarantee in all 17.

This is a sensitivity calculation with hypothetical limits. The archive supplies the readings. It does not establish either error model. A dependence assumption needs independent support before using it for a decision.

[Protocol](plan.md) · [Decisions](sensitivity.json) · [All candidate rows](alternatives.csv) · [Derivation](#why-the-check-is-exact) · [Independent checker](inspect_scale.py) · [Source credit](../../../external/darus/data/README.md)

## Try your own readings

List one row per design and required case. Use the [example](matched.csv) as a starting point. Replace `period` by a comparable positive cost if needed, leaving the column name unchanged. Lower is better. Leave unknown readings blank. Keep all planned cases. `effort` prices retaining or checking the report. Enter positive integers. Specify the allowed excess, report-specific error and second scale error as integer parts per million. For example 50,000 ppm means 5%.

Run from this directory with Python 3.12 or later. No toolchain or connection is needed.

~~~sh
python3 -IB certify.py matched.csv --matched --common 50000 --limit 0 --proof linked.json
python3 -IB inspect_scale.py matched.csv linked.json --matched --common 50000 --limit 0
python3 -IB certify.py matched.csv --separate --common 50000 --limit 0 --proof split.json
python3 -IB inspect_scale.py matched.csv split.json --separate --common 50000 --limit 0
~~~

The first analysis selects A. Its two reports and the aligned x and y reports of B cost 11 units. The cheaper z report of B cannot settle the matched decision alone. The second analysis abstains. The two models have identical marginal error ranges. Both receipts verify. The planner returns 2 on abstention, 1 on invalid input and 0 for a choice. The checker returns 0 for any valid decision, including abstention.

* Use `--matched` only for a factor proven common to records with the **same case-sensitive job code**. All unshared error belongs in `--local`. Use `--separate` to avoid cancellation. A repeated condition name alone is insufficient.
* The default allowed excess is 20,100 ppm. The default values for `--local` and `--common` are zero. Each radius can be 0 to 999,999 ppm. `--fixed A` tests only the choice A while retaining the other rows as competitors. Specify the same options to the reader. Proof files are write-once.
* Follow the [table rules](../assessment.md#reuse-on-a-different-problem) with up to 64 designs and 4,096 jobs. Any missing entry can have any strictly positive value. Failed runs, unsupported ranges and incomparable costs need human review. Never substitute a penalty for an unobserved period.
* `keep` lists the minimum-price evidence for the reported choice. Ties between designs use the smaller worst excess in the original data, then declaration order. `minimum_limit_ppm` gives the lowest sufficient tolerance. A null minimum is unbounded. A null radius means even zero error on that axis is insufficient with the other radius fixed. A radius of one is an open endpoint. Record the target before testing. Changing it after seeing the answer changes the claim.

## What the records show

Counts below are certified menus. Parentheses give the **sum of minimum certificate costs among certified menus only**. Prices are one per report. Cost totals with different denominators are not comparable. Matched means a common second multiplier for equal case labels. Separate allows that same second multiplier to vary across all entries. The local term always varies by entry. Exact means zero excess. The same source reports recur across scenarios.

| Allowed excess | Local | Second | Coupling | First reports / 6 | All routes / 6 | Device groups / 17 |
|---:|---:|---:|---|---:|---:|---:|
| Exact | 0 | 0 | Either | 6 (36) | 6 (36) | 17 (422) |
| Exact | 1% | 0 | Either | 4 (24) | 6 (36) | 3 (74) |
| Exact | 0 | 1% | Matched | 4 (24) | 6 (36) | 17 (437) |
| Exact | 0 | 1% | Separate | 4 (24) | 6 (36) | 3 (74) |
| Exact | 0 | 5% | Matched | 2 (12) | 4 (27) | 17 (652) |
| Exact | 0 | 5% | Separate | 2 (12) | 2 (12) | 0 |
| Exact | 0.5% | 5% | Matched | 2 (12) | 4 (29) | 6 (190) |
| Exact | 0.5% | 5% | Separate | 2 (12) | 2 (12) | 0 |
| 2.01% | 0 or 1% | 0 | Either | 6 (36) | 6 (36) | 17 (422) |
| 2.01% | 0 | 1% | Either | 6 (36) | 6 (36) | 17 (422) |
| 2.01% | 0 | 5% | Matched | 3 (18) | 5 (34) | 17 (586) |
| 2.01% | 0 | 5% | Separate | 3 (18) | 3 (18) | 0 |
| 2.01% | 0.5% | 5% | Matched | 2 (12) | 5 (35) | 17 (614) |
| 2.01% | 0.5% | 5% | Separate | 2 (12) | 2 (12) | 0 |

**Timing-model reports.** These are the [six original filter decisions](../assessment.md). The selected implementation stays fixed. The first reports omit 36 jobs. The full panel adds those 36. The smallest of the six maximum local radii for the exact choices is 6,671 integer ppm on the first reports and 11,438 on the full reports. Matching identical router seeds is hypothetical. It does not imply a shared physical effect.

**External measurements.** Tim Strobel's [DaRUS V1 ring oscillator archive](https://doi.org/10.18419/DARUS-5866), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), supplies the [attributed excerpt](../../../external/darus/data/test.csv). This analysis takes reciprocal frequencies, groups by the archived supply code and matches the triple of supply and bias codes. Each group has 20 or 21 settings on five devices. The full table contains 1,770 readings. Device 8 has a strictly lower recorded period at each individual setting. This explains why any positive common factor at each setting preserves its lead when local error is zero. It also makes the data a poor test of a ranking predictor. At a 5% common bound the exact certificates need 652 of the readings in hindsight. Adding only 0.5% local uncertainty removes the guarantee from 11 groups. The results concern those devices and recorded settings. The labels are identifiers, never operating instructions. No project hardware, fabrication result, new measurement or transfer estimate is involved.

**Equal prices.** Of the 272 oscillator decisions across settings and assumptions, 21 have more than one qualifying device at the minimum certificate price. All are at 2.01% allowed excess with zero local error. Fourteen occur with zero second error and seven with 1% matched error. At supply label 77 with zero error, devices 7, 8 and 9 each cost 25 reports. Their minimum tolerances are 9,343, 0 and 16,857 ppm respectively. Device 8 wins on the declared excess tie-breaker. That choice is different from saying only device 8 qualifies.

The [candidate file](alternatives.csv) contains 2,128 rows across all menus and scenarios. `price_tie` marks every eligible option tied at minimum price. A preselected filter design remains fixed. The file also records the other options' hypothetical costs and sensitivity. Empty effort or job fields mean the option does not meet the target. An empty excess with `unbounded=1` has no finite limit. The oscillator rows are a further derivative of the credited DaRUS excerpt, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Why the check is exact

For option $i$, let $x_{is}$ be the reported period at job $s$. Its true period is $x_{is}a_{is}b_s$ with $1-e\le a_{is}\le1+e$ and $1-r\le b_s\le1+r$. Put $A=(1+e)/(1-e)$ and $d=(1-r)/(1+r)$. Let $L_j$ be the greatest known period of rival $j$ and $y_{js}$ the known period at the same label, using zero for a missing match or for the separate model.

For complete option $i$, the sharp worst ratio to the best option is

$$
R_i=\max\left(1,\max_{j\ne i}\max_s
 \frac{A x_{is}}{\max(y_{js},d L_j)}\right).
$$

An unfinished option or an entirely unobserved rival gives an unbounded ratio. Otherwise choose a rival and a numerator job. Push that job's scale up, all other scales down, the candidate's local errors up and the rival's down. The same-label rival term scales with the numerator. All other terms only become less restrictive as the numerator scale rises. Set any missing rival costs to sufficiently small positive values. This attains the displayed pairwise ratio for the worst pair. Taking the maximum over jobs and rivals is valid because a single adverse challenger suffices. In the separate model every rival term may take the low scale. The positive excess witness in each record identifies the rival and job for this construction.

To certify at factor $q$, test $R_i\le q$. Hold the common error fixed and invert the constraint on $A$ for the local radius. For the common radius, skip a pair whenever $A x_{is}\le q y_{js}$. Otherwise $r\le(qL_j-Ax_{is})/(qL_j+Ax_{is})$. Take the most restrictive bound. No sampled error grid or rounded ratio enters these decisions.

## Proving the lowest price

A certificate must retain the entire chosen row. Each rival can then be handled independently. Suppose a largest retained reading for one rival has value $p$ at job $t$. The common worst scale makes that reading sufficient for all candidate jobs satisfying $A x_{is}\le q d p$. Each harder job requires its own matching report with $A x_{is}\le q y_{js}$. Missing that report rules out the proposed maximum. The union of $t$ and those mandatory matches suffices whenever they pass. It may include an even larger value. Testing every possible $t$ includes a largest member of an optimal subset, so the least price is exact. Sorting the candidate tasks makes each price a prefix sum plus at most one extra report.

The independent reader checks a second lower bound. Starting at the hardest uncovered case, either one discounted rival report can satisfy it and every easier case, or the same-label report is compulsory. Evaluate the least cost of finishing immediately and continue down the compulsory chain. This covers every price possibility. The reader separately checks the returned subset, deterministic ties and the limits.

## Reproduce

~~~sh
python3 -B test_scale.py -v
python3 -B exhaustive.py
python3 -B sensitivity.py
~~~

The [exhaustive exercise](exhaustive.py) checked 256 generated menus, 158,192 endpoint assignments, 3,322 rival subsets and 379 pivotal deletions. There were zero differences. The [historical calculation](sensitivity.py) checks all 464 menu and assumption combinations. It repeats the evidence checks on 5,564 included reports, accounting for the repeated scenarios. A missing chosen report makes its maximum unbounded. For each dropped rival report it finds a specific unsupported candidate job. Input errors are tested separately. The checker verifies the mathematics conditional on the declared data and assumptions. Independent measurements and calibration remain external requirements.
