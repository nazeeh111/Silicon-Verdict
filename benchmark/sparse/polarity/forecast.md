# What the selectors decided before routing

**The primary prediction cannot win.** The [registered agreement rule](plan.md) chose the identical source as the fastest mapped candidate on all 16 tasks. Any common set of timing outcomes therefore gives both policies the same loss on every complete task. There is no empirical gain to estimate for this contrast. The absence of a switch does not establish that either choice is optimal or that the policies agree elsewhere.

[Registration](https://github.com/nazeeh111/Silicon-Verdict/commit/10158221ae0d9c6ff67f6123b8e2ef8dd6830a3a) · [Source population](https://github.com/nazeeh111/Silicon-Verdict/commit/070fcc4c2c9e00833c2f314d4c8bb37c92970e68) · [All choices](choices.csv) · [Fit coefficients](fit.json) · [Ties and differences from Direct](predictions.json) · [Freeze manifest](freeze.json)

## A failure visible before placement

The correction trained on the original 32 arithmetic tasks agrees with the mapped choice everywhere. The correction trained separately on 64 filters changes just one choice. On `p0v6` it selects Weave over Folded. Since the two corrections disagree there, Agreement retains Folded. The pooled rule also duplicates the mapped choice. No target placement was needed to establish these facts.

| Selector | Different source from mapped | Different map from mapped |
|---|---:|---:|
| Agreement | 0 | 0 |
| Arithmetic | 0 | 0 |
| Filter | 1 | 1 |
| Pooled | 0 | 0 |
| Previous winner for the related input | 6 | 6 |
| Six conventional controls | 5 | 5 |
| Direct | 10 | 10 |
| Least mapped area | 13 | 13 |
| Earliest settling tick | 12 | 12 |

These comparisons still leave the routed cost of picking the wrong source unresolved. Retain all placements and both pin assignments, including the 15 tasks where both fits agree. No policy was changed after seeing its predictions. The primary direction in the [machine freeze](predictions.json) records the initial hypothesis. The strict improvement criterion in the protocol treats equality as failure.

## Inputs and checks

The new functions differ from earlier ones by complementing the fourth six-bit sample. They remain related digital kernels. The 192 labels give 160 distinct source files and 157 distinct maps counted within tasks. Three substitutions have identical code in each task, so there is no separate estimate of the Trace policy's benefit. The two prior language-model proposals are reused unchanged except for the input polarity.

The source and mapped checks each cover all 16,777,216 binary words per distinct source. Initial register content and the later input are unspecified. A residual unknown invalidates a logical output. The separate 4,096-word simulations and the 65,536-transition settling measurement answer different questions. Settling ticks have no physical time scale. The [pair sample](choices.csv) contains 48 hash-ordered controls and 47 further disagreements from 720 within-task pairs.

| Public mapping run | Exact reports | Source files |
|---|---|---:|
| [First four pairs](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52029933843) | [Full archive](https://github.com/nazeeh111/Silicon-Verdict/tree/e64d546271e6d5a5c69441505be603089a29c957/audit/sparse/records) | 80 |
| [Last four pairs](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52029954667) | [Full archive](https://github.com/nazeeh111/Silicon-Verdict/tree/d72dafc56816743d977c058ac75e30aa483be30d/audit/sparse/records) | 80 |

The prediction uses exact rational arithmetic. Values printed relative to Direct are rounded to femtoseconds only for reporting. The [standalone checker](audit.py) uses unordered pair differences to verify the normal equations for all six settings and all three fits. A positive ridge coefficient makes the stationary solution unique. Its ballot check re-evaluates every tie, the disagreement sample and the agreement fallback. The raw reader checks the CI source identity, file inventory, tools and hashes, then reads the RTL, mapped graph, proof records and endpoint reports again.

From the repository root with Python 3.12 or later, the first five commands are offline. The sixth retrieves the two pinned Git objects if absent. Omit `--fetch` once they are present.

~~~sh
python3 -Bu -m benchmark.sparse.polarity.frame
python3 -Bu -m benchmark.sparse.polarity.evidence
python3 -Bu -m benchmark.sparse.polarity.forecast
python3 -IB benchmark/sparse/polarity/audit.py
python3 -Bu -m unittest -v benchmark.sparse.polarity.test_frame benchmark.sparse.polarity.test_policy
python3 -Bu -m benchmark.sparse.polarity.evidence --raw --fetch
~~~

No board, fabricated chip, energy measurement or external trial underlies this comparison. The manufacturing decision remains **HOLD**.
