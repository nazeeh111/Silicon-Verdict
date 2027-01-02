# What should you measure?

[Try both outcomes](https://nazeeh111.github.io/Silicon-Verdict/compare/) · [Download the offline Python kit](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/compare.pyz) · [Standalone page](../../../docs/compare/index.html) · [Study protocol](plan.md) · [Paper and LaTeX](../../../paper/compare/)

A design team has two tests left. It can buy two comparisons in advance, choose the second after the first, or keep the values behind each decision. Which choice would protect it from picking the slower implementation?

For filter 17–29 with independent wire scales and one part in a thousand of comparison uncertainty, the best fixed pair of binary tests permits **18.1179%** worst excess. Adapting the second pair cuts the limit to **0.2001%**. The greedy order ties it on this example. If each purchase instead unlocks calibrated readings for both endpoints, a fixed schedule guarantees **0.1%**. Permit one missing channel and even the best fixed reading plan allows up to **14.4855%**. These outward limits are for the stated model. The hardware has not been measured. The information returned per test changes, so a laboratory must cost the two disclosure modes separately.

[Try an unfamiliar filter](pixel/). Four implementations pass all 65,536 input pairs each. The route model separates the direct expression from every rewrite without asking for another comparison.

## Try the archived experiment

Use Python 3.12 or later. The kit runs locally with the standard library. It neither connects to a device nor requests data. Save the downloaded file as `compare.pyz`. Output files are write-once.

~~~sh
python3 -IB compare.pyz demo
python3 -IB compare.pyz example model.json
python3 -IB compare.pyz plan model.json adaptive tree.json
python3 -IB compare.pyz verify model.json tree.json
python3 -IB compare.pyz verify model.json tree.json --answers R
python3 -IB compare.pyz verify model.json tree.json --answers RL
~~~

Direct wins the first hypothetical comparison against Delta. The second comparison then pits Direct against Fold. An L reply picks Direct. R would pick Fold. If Delta had won initially, the second test would instead pit Delta against Fold. L and R refer to **the order printed for each test**. The app lets you replay those same branches and download the matched input and proof.

For a different circuit, export the full `wire-1` report with the [placement tool](../stress/view/). The importer uses all supplied seeds even after an early stop and rejects missing slots. It assumes the equivalence and timing evidence has been verified upstream. For a pure model comparison you can also edit a copy of the example.

~~~sh
python3 -IB compare.pyz import full.json my-model.json --coupling shared --budget 2 --error 1000
python3 -IB compare.pyz plan my-model.json fixed panel.json
python3 -IB compare.pyz verify my-model.json panel.json
~~~

## When you can save readings

Start from the same `model.json`. A measurement of an option reveals one reusable upper reading y, with actual cost C between y/f and y. Here f = 1.001. Both endpoints of a paid pair become available. This models an upper envelope, not an ordinary noisy point estimate. Use the calibrated workflow only with a known hard bound in the same absolute units as the model. A standard error is insufficient. One lost channel removes that option's reading everywhere. An empty placeholder, an invented zero or a duplicated value is not a reading.

~~~sh
python3 -IB compare.pyz plan model.json readings readings.json --ppm 1000 --lost 1
python3 -IB compare.pyz verify model.json readings.json --ppm 1000 --lost 1
~~~

In this example the plan requests Delta, Direct and Fold. Suppose Direct is missing. Save the **hypothetical** values below in `values.json`. Use integer values or quoted exact decimals.

~~~json
{"Delta":"23960.168","Fold":"25760.736"}
~~~

~~~sh
python3 -IB compare.pyz read model.json readings.json values.json --ppm 1000 --lost 1 --calibrated
python3 -IB compare.pyz relative model.json values.json --ppm 1000
~~~

These commands make different assumptions. The second permits any single positive gain converting the supplied readings to model units. It reports the feasible gain interval and a new conditional guarantee for every choice. No optimal acquisition claim carries over. Unknown gain with a missing competitor can change the decision even when every observed value is individually inside the expected range. If readings have different unknown gains, abstain. Retained-reading optimization requires independent ranges and every row eligible to win.

## Find a conflict even if the gain is unknown

A rejected model should tell a lab which observations to recheck. Use a JSON object of readings in a **common scale**, keyed by design name. A single unknown positive conversion is permitted, even for the shared and one-exception models. This is a consistency check. It neither identifies the defective item nor grants a new performance bound.

~~~sh
python3 -IB compare.pyz diagnose model.json values.json --ppm 0
~~~

For given readings y, a common conversion exists at factor f precisely when the true costs can satisfy Cᵢ/yᵢ ≤ f Cⱼ/yⱼ for every observed pair. The planner minimizes f continuously over path envelopes. The independent check seeks a strictly better solution by propagating pair inequalities. It enumerates subsets in increasing size and returns **every smallest contradiction** at the supplied error. Exit 2 means hold. A compatible set returns 0. The first compatible integer margin is a diagnostic distance. Changing the threshold after observation cannot validate a forecast.

[Both unexpected losses](conflicts.json) include the exact relative measurements, model, answers and recommendations. The **8 / 8** reference case (menu / device) stopped with no comparisons, predicting zero excess for A. D was faster by the decision criterion, with 1.695352% realized excess for A. In **33 / 7**, A was reported ahead of D, then B ahead of A. Choosing B cost 4.579362% against a 4.514544% bound. The A, B and D readings fit jointly even when required to be exact. Every minimal contradiction includes C. Revealing C and any one other option exposes the mismatch. These are archival diagnostics on external devices. A compatible partial record cannot certify a missing measurement.

## If the timing forecast itself could fail

The most dangerous failure can look like a valid answer. In our harder historical replay, one adaptive overrun required no answers and the other followed a feasible pair of answers. A check for impossible branches would have missed them. For four choices with equal-cost, equal-quality comparisons, **plan for the third test before running the first**.

~~~sh
python3 -IB compare.pyz plan model.json reserve backup.json
python3 -IB compare.pyz verify model.json backup.json --answers RL
python3 -IB compare.pyz verify model.json backup.json --answers RLL
~~~

This plan compares disjoint pairs first, choosing the matching with the smallest worst conditional ratio after those two tests. For the third, compare the two reported winners. The final winner is within f² of every cost even if all timing forecasts fail. The third test needs **one more unit**. Use it whenever the forecast bounds are unsupported, including when the first two answers look plausible. Without it withhold the unconditional choice. Stable positive scores and valid comparator bounds remain necessary. Missing answers, failed controls, changing conditions or an incomparable workload require abstention. The [comparison-only planner](../../next_test/) handles a different contract including lost or erroneous reports.

## Input and evidence

* Each row is an implementation. The score is the largest active delay across its declared paths and placements. Each `[a,b]` contributes a fixed term a and wire term b, both integer picoseconds. A positive shared scale multiplies the wire term. Additional local factors can differ. The two radii are symmetric and given in parts per million. The score can take every value between its extreme envelopes by moving all local factors together.
* `shared` gives all rows a common scale. `one-free` allows any one unknown row to depart within the same range. `separate` drops all cross-row ties. These are sets of possible worlds. They imply no probability law. Optional `ranked` limits eligible winners to the first given number of rows, leaving the others as probes.
* Each test `[i,j,a,b,w,c]` uses zero-based row indices, positive weights and effort c. L means b times the cost of i is at most (1+w/1000000) times a times the cost of j. R reverses the comparison with the same factor. Either response is allowed at equality or inside the overlap. Each scheduled test can be used once. In reading mode only endpoints and effort matter. The error on a retained reading must be supplied separately.
* Binary proofs minimize the **worst realized cost ratio** for deterministic policies under a budget. A fixed plan still chooses its final recommendation after seeing the data. There is no optimality claim for randomized expected losses, elapsed seconds, AI authorship or measurement price. The exact search is exponential. It refuses beyond its state limit. A stopped run is not an impossibility proof.
* The [independent reader](check.py) searches for strict counterexamples to every decision without calling the solver. A lower proof gives one adverse answer to every affordable next test and supplies realizable worlds against every recommendation at the end. Those same worlds cover stopping early. Fixed panels face every maximal affordable test set. The [meter reader](read_meter.py) checks squared ratios with multiplicative cycle constraints, including the quoted channel losses and all cheaper plans.
* Across 37 routed tasks the best adaptive binary plan strictly improved on the best fixed binary plan in 31 cases with separate scales, two with one free and none with a shared scale. Against one-step greedy the counts were 23, zero and zero. The reading and adaptive binary limits tied in six separate-scale cases. All other 31 favored retaining readings. The observations are hypothetical stress tests of real path models.

## Historical challenge

The [frozen device decisions](devices.json) used two forecast types and 354 settings of five external oscillators. Every method picked a fastest device every time. A better worst-case guarantee did not produce a measured advantage there.

We then deliberately changed the question to choosing among four operating settings of the same device. This is a post hoc challenge using [previously analyzed data](../../../external/shortlist/). We used every Ridge prediction, with independent ±5% multipliers on the variable part of each normalized predicted score. The nominal score was one billion plus the rounded centered prediction. Tests are exact orderings reconstructed from the archive, with no artificial noise. The model allows either answer within 0.1%. We [published the decisions](https://github.com/nazeeh111/Silicon-Verdict/commit/d4899b41d43c895bb5b165ca6f2fa15829695e01) before this rescore. All earlier outcomes were available. The recorded score is absolute supply current divided by frequency squared. It is a proxy at a common supply within a menu, with no claim of measured total energy.

| Historical menus | Inside the box after common scaling | Adaptive mistakes | Fixed mistakes | Greedy mistakes | Adaptive bound overruns |
|---|---:|---:|---:|---:|---:|
| Reference | 299 / 340 | 2 | 2 | 2 | 2 |
| Donor disagreement | 327 / 340 | 22 | 53 | 34 | 0 |

All choices returned. Both overruns were outside the assumed box, on reference menu 8 device 8 and menu 33 device 7. Their exclusion from the box is knowable with the complete outcomes. On donor-disagreement menus adaptive reduced realized excess relative to fixed in 36 cases and increased it in none. Mean excess there was 0.025362% versus 0.096283%. This panel was deliberately enriched for disagreement. The two groups share devices. The [three-test replay](third.json) selected a minimum every time, as expected with exact orderings. The f² guarantee also covers ambiguous answers. These exercises use external oscillator records, not Silicon Verdict chips.

Measured data are derived from Tim Strobel, [DaRUS 5866 V1](https://doi.org/10.18419/DARUS-5866), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The new outputs are comparisons, error checks and regret summaries. No endorsement is implied.

## Full reproduction

Run from the repository root. Use a new directory for each independent reconstruction. The scoring and audit commands read measurement archives. Issuance steps check every proof. Compare the generated JSON to the checked-in exports with the same names.

~~~sh
python3 -B -m unittest bench.filter.duel.test_duel
python3 -B -m bench.filter.duel.bundle
python3 -B -m bench.filter.duel.page
python3 -B -m bench.filter.duel.study routes build/duel --workers 3
python3 -B -m bench.filter.duel.study devices build/duel --workers 3
python3 -B -m bench.filter.duel.study score build/duel
python3 -B -m bench.filter.duel.challenge build/other --workers 3
python3 -B -m bench.filter.duel.challenge build/other --score
python3 -B -m bench.filter.duel.audit
python3 -B -m bench.filter.duel.audit --guard
python3 -B -m bench.filter.duel.overruns
~~~
