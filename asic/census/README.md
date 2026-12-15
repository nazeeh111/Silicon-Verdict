# Predicting useful on-chip test inputs

**Static timing on two routed ASIC layouts. No hardware measurements.** We asked which inputs are worth trying first when the same arithmetic can be built two ways. The test needs a common transition, enough predicted separation between the arithmetic paths, and a working control circuit.

[Plan](plan.md) · [Frozen forecasts](selection.json) · [OpenSTA job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49420027398) · [Individual queries](records/response.json) · [All predictions and losses](records/orders.csv) · [Scores](records/scores.json)

## The prediction that lost

The corrected model identified **20 qualifying transitions in 24 tries**. A midpoint rule identified **22**. Both started with the same SDF delay intervals. The correction fitted seven coefficients per library to the differences between the pilot intervals' midpoints and the results of directed timing queries. The test favored the simpler strategy on the registered objective.

| Filter methods | Held-out requests | Distinct sets of 24 queries | Potentially qualifying | Midpoint successes | Corrected successes |
|---|---:|---:|---:|---:|---:|
| Learned and Analytic | 1,376 | 383 | 121 | 8/8 | 8/8 |
| Learned and Signed | 1,226 | 352 | 64 | 6/8 | 4/8 |
| Digits and Signed | 1,034 | 332 | 48 | 8/8 | 8/8 |
| **Total** | **3,636** | **1,067** | **233** | **22/24** | **20/24** |

The interval, low, high and hash-ordered strategies found 17, 19, 22 and 0 successes in the same budgets. The first choice per filter succeeded for both primary strategies. Counting the best margin among eight tries asks a different question. The correction attained 74.667 ps on Learned versus Signed and the midpoint reached 69.120 ps. Both missed the best available 88.031 ps.

The 24 midpoint trials use only ten distinct sets of queries. Its 22 successes represent nine such sets. For the correction, 24 trials represent eleven sets and 20 successes represent eight. Keeping just the first request per identical set in ranked order and moving down the list to fill the budget gives 20 versus 19 successes. This [supplemental calculation](records/dependence.json) preserves the original denominator in the registered score. Even different sets can share individual paths, copies or entire layouts.

## A control limit can erase an ordering

For one command, let L₀ be the smallest period of the second method minus the corresponding first method across twelve local pairs. Take L₁ from the reverse subtraction. H is the smallest clearance of any of the 24 predicted periods over its control ceiling. The original direction score is min(Lᵢ,H). If H is below both leads, the two scores are identical even with very different arithmetic paths. The original code picks the first method on a tie.

Of 3,636 held-out requests, 1,751 have the same strictly faster method across all twelve observed pairs. The other 1,885 do not. The midpoint decisions for those 1,751 include **508 opposite choices**. Every one came from a tie after applying the shared ceiling. Among the 1,052 requests with both a strict midpoint score and a uniform observed order there were zero opposite choices. With the correction the corresponding figures are 120 tie-dependent misses and zero misses on 1,505 strict comparisons. A reported change from 508 to 120 would conflate resolution of ties with correction of directional timing errors.

[After seeing these results](records/ties.json) we compared the unclipped leads on ties while retaining H for the clearance screen. Midpoint opposite choices fell to zero in the same 1,751 examples, while choosing the second label on every tie gave 191. Across **all** 43,632 individual held-out pairings, average excess required period over the faster local choice was 73.375 ps under the original midpoint preference and 17.052 ps under the lead rule. The remaining loss includes conflicting local orders. The count of inputs with an achievable margin above 50 ps stayed at 233. This diagnostic cannot make an input physically observable or retroactively improve a prediction. The [separate test on further commands](../orders/plan.md) asks whether the finding transfers.

## How to audit the comparison

A request fixes a filter, starting word and observed output bit. A distinct timing input means an assignment and the SHA-256 of an entire OpenSTA query. One request consumes four lanes in each of two assignments at three cell corners. We checked exact path, wire, clock and polarity agreement for 15,054 inputs. The 600 unique earlier queries repeated exactly. Of the original 4,265 requests, 56 share a pilot word and 573 more share timing inputs. Both groups remain outside the 3,636 primary requests. This measures a choice on new paths of already known designs.

* The [registered protocol](https://github.com/nazeeh111/Silicon-Verdict/commit/b273c77a2aea18cfbd6644454a085fae9cf986eb) and the [forecast commit](https://github.com/nazeeh111/Silicon-Verdict/commit/a1adce8d1640b390a6b253d451df9432b4c6c2bf) precede the timing run. No failure is replaced. The forecasts include all commands in the finite frame.
* A success requires a lead strictly greater than 50 ps in both assignments, both local pairs and all three libraries, and more than 50 ps over controls. This compares models of setup timing. It supplies no guarantee about pulse delivery or process variation.
* [pressure.py](pressure.py) reconstructs the budgets, the training exclusions and all 21,325 decision rows from the forecast and the individual replies independently of the scoring implementation. [ties.py](ties.py) checks four tie policies and one-per-query-set counts.

Run in the repository root with Python 3.12. The first group works from checked-in data.

```sh
python3 -m asic.census.pressure
python3 -m asic.census.ties
python3 -m asic.census.judge
python3 -m unittest asic.census.test_forecast asic.census.test_judge asic.census.test_ties
```

For a full reconstruction with the original evidence branches and library files, use a full-history clone and network access for the first pass.

```sh
python3 -m asic.census.control --fetch
python3 -m asic.census.inputs --fetch --raw
python3 -m asic.census.forecast
python3 -m asic.census.obtain --fetch
```

Each request's five rows in [orders.csv](records/orders.csv) appear in fixed interval, midpoint, low, high and corrected order. `passes` tests the observed margin for the chosen orientation. `joint` additionally requires the forecast to have cleared the threshold. The final column keeps twelve nonnegative local penalties in fs. The population, script and order checksums make it possible to locate an individual discrepancy without relying on a plot.
