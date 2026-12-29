# How many independent devices would a claim require?

**No population claim is admitted.** This is a planning calculation and a software rehearsal. Three purchased boards could provide at most three separately identified chip observations. The board count does not establish independence, calibration, wafer coverage or even the number of usable recordings.

## The claim to test

Choose a fixed method for each of the two assignments before acquisition. The four-method vehicle implements the recurrence $Q\leftarrow21A+25Q$ modulo 256. The prespecified primary policy is Skew on both assignments. For each device compare the worse copy of each method on the full byte, using the existing [paired recording rules](../operator.md). Take the largest period excess over the best of four methods across all enrolled probes, assignments and conditions. The primary target is a device loss of **at most 50 ps for at least 90% of a specified population** with 95% one-sided confidence. The 50 ps is an engineering choice, not a measured noise floor. The selected bit gets a separate diagnostic result and cannot replace the byte.

The following are minimum enrollments under the stated rule. A miss means either a verified excess above 50 ps or an upper bound that does not guarantee the threshold. Each row is an alternative design at 95% confidence.

| Target population coverage | Policies available for selection | Zero misses | One | Two | Three |
|---|---|---:|---:|---:|---:|
| 90% | One fixed beforehand | 29 | 46 | 61 | 76 |
| 90% | Select one of four common choices | 42 | 62 | 79 | 94 |
| 90% | Select one of 16 assignment pairs | 55 | 77 | 95 | 112 |
| 95% | One fixed beforehand | 59 | 93 | 124 | 153 |
| 95% | Select one of four common choices | 86 | 125 | 160 | 192 |
| 95% | Select one of 16 assignment pairs | 113 | 156 | 194 | 228 |

Choose the target, family and sample size before exposure. Do not stop after a favorable interim count, or add chips one at a time until the bound passes. These thresholds assume a fixed enrollment. Protect any additional looks, families, targets, types of evidence or endpoints separately. The numbers do not price or authorize purchases.

## What three successes could show

If all $n$ independent devices verifiably pass one policy fixed in advance, a valid 95% lower bound on population coverage is $0.05^{1/n}$. For $n=3$ this gives **36.84%**. A simultaneous bound for choosing the best of four is **23.21%** and for 16 it is **14.62%**, rounded to two decimal places. Those conservative family bounds use a union bound. A single lot with three measured chips may supply only one lot sample, with no credible sampling frame. More operands, conditions and clock sweeps add no independent devices.

### How the calculation handles unknowns

Let $X$ denote the actual maximum excess of a randomly sampled unit. Assume the $n$ units are independent draws from the same defined distribution and that the entire vector of reported upper limits $U$ encloses its true values simultaneously. Unmeasurable or missing maxima have $U=+\infty$. No independent censoring assumption is needed. A known lower bound exceeding the target still establishes failure for that particular unit.

Let $q_p$ be the lower $p$-quantile of $X$. By definition $\Pr(X<q_p)\le p$, including ties. The $(k+1)$-th largest measured upper bound can fall strictly below $q_p$ only if at least $n-k$ true values are strictly below $q_p$. For a menu with $M$ policies, an upper bound on the chance of this occurring for any policy is

$$
 M\sum_{j=0}^k {n\choose j} (1-p)^j p^{n-j}.
$$

Take the largest $k$ for which this is at most $1/20$. With no such $k$, even the maximum is insufficient. If the order statistic is infinite it supplies no finite limit. Otherwise compare this single simultaneous upper tolerance limit with 50 ps. The bound allows all policies to be dependent within a device. [NIST's nonparametric tolerance discussion](https://www.itl.nist.gov/div898/handbook/prc/section2/prc264.htm) motivates the use of order statistics. For the related fixed-threshold calculation see [exact binomial limits](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbici.htm). [sampling.py](sampling.py) uses integer comparisons. A separate [reader](check.py) derives the 24 enrollment minima by repeatedly multiplying a polynomial and checking the corresponding coefficients. The program does not assume a Gaussian law.

**Sampling and instrumentation require separate justification.** No credit is given for a claimed IID sample without a documented population, recruitment, lot structure, enrollment and exclusion record. The lot calculation takes the worst upper limit among all devices in a lot. Interpreting it would require exchangeably sampled lot groups drawn independently with a common within-lot design. It concerns the maximum in such a group, not the distribution of an individual die. No pooling or down-weighting of unfavorable lots is allowed. A per-trace confidence interval does not by itself guarantee simultaneous enclosure. If measurement coverage is probabilistic, allocate an error budget for it and recompute the sampling confidence before using any such claim.

## Rehearsal

In an empty output location under the checkout run the following. No board, network, Silicon Verdict observation or third-party service is used.

```sh
mkdir -p build
python3 -B -m bench.fourpair.pilot.trial exercise build/pilot-demo >build/pilot-score.json
cmp bench/fourpair/pilot/example-score.json build/pilot-score.json
cmp bench/fourpair/pilot/example-freeze.json build/pilot-demo/pilot.json
```

The program creates the original three-device fixture, two conditions and three probes. It commits the policy and reader **before** generating artificial data. It then retains ten finished runs, one missing run and one interrupted run. It reproduces the existing [three paired digests](../example.json). Each device contributes six paired contexts and only one maximum per policy. No device has a fully bounded maximum. Fifteen policies still exceed the threshold somewhere on all three artificial devices. The remaining Signed / Signed policy is unresolved for each. The outcome is a regression test. There is no evidence favoring any physical design.

## Future operation

Use the **four-way vehicle only**. This reader cannot judge the two-placement E boards or the F clock experiment. The count calculation can inform a different design with a separately frozen loss definition. Use the [parent operator guide](../operator.md) to register all assignments, real plans, exposure metadata and procedure. Keep the run folder private. Freeze independent sampling units, primary target, enrollment, conditions, analysis version and calibrated uncertainty plan before the first exposure. The following commands are for offline files in a fresh run directory.

```sh
# Use the hash returned by the parent roster freeze, before acquisition.
python3 -B -m bench.fourpair.pilot.trial freeze "$RUN" --roster "$ROSTER"
# Recover TRIAL from an independent record of the preceding digest.
python3 -B -m bench.fourpair.pilot.trial inspect "$RUN" --roster "$ROSTER" --trial "$TRIAL"
# Only after the separate authorized campaign, closure and outcome commitment.
python3 -B -m bench.fourpair.pilot.trial score "$RUN" --roster "$ROSTER" --trial "$TRIAL" --outcomes "$OUTCOMES"
```

Archive the three exact external digests before the corresponding inspections. The last step reopens the original journals, missing-run reasons, waveforms, eligibility gates and freeze. It ignores a user-edited score spreadsheet. A digest can bind bytes but cannot prove when they existed or where they came from. The output always withholds population claims and training admission. Do not expose operator or device records. If a unit has no valid upper limit, retain the unit, document why and never assign zero loss in its place.
