# Predictions for a fourth summand

The [protocol](https://github.com/nazeeh111/Silicon-Verdict/blob/616966248061d17c3fbe1a05a6553cb5558f184c/benchmark/sparse/accumulate/plan.md) fixed the correction, scores and exclusions before any new circuit generation. This page records the inputs and decisions **before requesting any placement**. All quantities are circuit model predictions or earlier simulations.

[Exact file identities](freeze.json) · [24 decisions and pair lists](choices.csv) · [Fitted coefficients and validation votes](fit.json) · [Detailed forecasts and map records](predictions.json) · [190 source identities](frame.json)

## What was selected

The [mapping run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51926078949) used the [source and verification implementation](https://github.com/nazeeh111/Silicon-Verdict/tree/29fd01b2cedae37a3b9b44f7fb33c7387ce81b65/benchmark/sparse/accumulate). [Raw proof and timing records](https://github.com/nazeeh111/Silicon-Verdict/tree/0622bbb50bcdb6693904bea7a3424d7343156dd7/audit/sparse/records) preserve the 190 jobs. Of 240 possible labels, 24 lack a compressor proposal and 26 reuse source text. Counting distinct mapped netlist files within each task leaves 173. The selection unit is a source. No repeated instance is an independent device.

For each method the new four-term design adds one more byte at the reduction. Eight masks turn individual terms into their eight-bit complements. Each group has zero, one or two byte pairs entering bitwise ANDs. The added byte stays unsigned. The extra input and its carry path distinguish this task from the three-term calibration example. Source reuse across tasks limits any generalization claim.

The ideal period and fitted minimax decisions differ on four tasks.

| Task | Mapped | Fitted |
| --- | --- | --- |
| `a0m3` | Generate | Majority |
| `a1m0` | Compatibility heuristic | Split |
| `a2m4` | Balanced | Majority |
| `a2m7` | Balanced | Split |

There are 72 reference pairs. Among 153 strict disagreements between the order by unit delay and the order by mapped period outside those reference pairs, the locked rule selected 72 stress pairs.

## How to read the correction

Fit only the original 198 distinct three-term implementations. Each candidate's target in a context is the routed period minus the ideal mapped period, centered on the task mean. A training task contributes the same total weight regardless of the number of distinct proposals. A separate linear correction is estimated at each of six contexts. Choose the implementation with the least worst predicted excess over the fastest circuit in each context. The [independent test](test_learn.py) checks the fitted normal equations using all pairwise differences instead of centered observations.

The penalty selected by leaving out one complete product count at a time is 1/256. The following totals are **training-set cross-validation** over the 32 earlier tasks, in ps. They do not evaluate the new choices.

| Penalty | No product | One | Two | Three | Sum |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1/4096 | 25.398 | 59.384 | 377.462 | 109.882 | 572.126 |
| 1/256 | 25.398 | 59.384 | 301.233 | 22.478 | 408.493 |
| 1/16 | 47.155 | 59.384 | 229.637 | 104.131 | 440.307 |
| 1 | 47.155 | 165.793 | 229.637 | 104.131 | 546.716 |
| Mapped limit | 47.155 | 165.793 | 229.637 | 104.131 | 546.716 |

Forecast differences in `predictions.json` are relative to the direct implementation of the same task, in fs, rounded to the nearest integer for display. Preserve the exact rational slopes to reproduce a choice. `fit.json` gives the feature and context order. The [second reader](test_forecast.py) cross-checks the choices by comparing every candidate against every other circuit in each context.

## Reproduce before routing

Run from the repository root with Python 3.12 or later. The default replay is offline. The last command also fetches the pinned mapping evidence if needed and recomputes timing, circuit, stimulus and proof checks, including the 65,536-transition transport model. The altered top-bit proof must fail at RTL and after mapping.

~~~sh
python3 -B -m benchmark.sparse.accumulate.frame --show a2m5-twolevel
python3 -B -m benchmark.sparse.accumulate.learn
python3 -B -m benchmark.sparse.accumulate.forecast
python3 -B -m unittest discover -s benchmark/sparse/accumulate -t . -v
python3 -Bu -m benchmark.sparse.accumulate.forecast --raw --fetch
~~~

The SHA-256 of `freeze.json` is `cead20d4c4c6ee3e2b319f315a083e6cb1014e9a168c4eab154e4215a14fbd96`. It binds the decision files, implementation and prior registration. No fitted rule was exposed to a measured chip or board.
