# When a timing tie hides a preference

**The primary comparison was null.** In the 256 random cases, the original and lead rules each made zero choices opposite to the 59 uniform conditional timing orders. The other 197 cases had mixed local directions. Changing the tie rule did affect how much time a choice cost at individual placements and corners. All results here concern modeled path requirements on two existing layouts.

[Protocol](plan.md) · [Commit before timing](https://github.com/nazeeh111/Silicon-Verdict/commit/2f9b141f30d854b86812ca959559f8cac98cf8b7) · [Frozen commands](sealed.json.gz) · [Run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49473108797) · [Every comparison](records/orders.csv) · [Results](records/result.json) · [Second count](records/recount.json)

## Which decision changed?

For each eligible command, compare both neighboring copies on two layouts at three library points. Each of those twelve comparisons gives a difference in required period. A uniform order requires twelve strict differences of a single sign. The original midpoint estimator took the smaller of each method's worst local lead and the common clearance over controls. When clearance limits both scores, both methods can receive the same score. The original rule breaks that tie by label order. The follow-up first compares the unclipped leads, keeping the same clipped margin as the qualification score. The control test stays in force.

| Random sample | Commands | Uniform | Clipped ties | Choices changed | Original cost (ps) | Lead cost (ps) |
|---|---:|---:|---:|---:|---:|---:|
| Product | 128 | 16 | 2 | 0 | 92.26 | 92.26 |
| Filter | 128 | 43 | 74 | 46 | 70.33 | 40.14 |
| Pooled | 256 | 59 | 76 | 46 | 81.295 | 66.198 |
| One per set of 24 timing queries | 233 | 55 | 68 | 41 | 82.441 | 68.308 |

Cost averages the selected method's excess period over the faster local method, including zeros, across all twelve comparisons per command. The lead rule lowered this local cost on 40 random commands, left 210 unchanged and raised it on six. The largest per-command mean increase was 22.859 ps. All 46 changed choices had mixed observed directions. No command with a changed choice created a new forecast above the 50 ps qualification threshold.

**Label sensitivity.** Of the 76 midpoint ties, 72 had mixed directions and four favored method 0 uniformly. Choosing method 1 on every tie instead would have missed those four. There were 55 strict predictions with a uniform outcome and no strict reversals. All 6,036 unique OpenSTA requests returned the specified chain, leaving the primary difference in opposite-to-uniform counts bounded by [0, 0] for this sample. This bound concerns missing responses. It is not a confidence interval on future commands.

Only four random midpoint forecasts passed the predicted screen. Those four also passed when checked against the conditional delays. Fourteen selected orientations passed on those delays without requiring a positive forecast. The previously fitted correction admitted 12 forecasts, seven of which also cleared the response screen. The conservative interval forecast admitted zero. The original and lead rules made zero opposite choices under both additional estimators. A low error count alone is compatible with few usable tests.

## Sampling and limits

The two seeded draws select uniformly without replacement conditional on the registered activation, side-input and prior-use criteria. Keep the two families equally weighted here. The [draw ledger](summary.json) covers 10,006 product and 2,002 filter attempts. The first 128 supported cases in each are the random groups. A separate inclusion rule looks for decisions that disagree. It found 32 filter challenges and **no** product challenge within the prescribed limit of 1,024 supported product cases. The 32 challenges had no uniform winner. Their local mean cost changed from 128.355 to 57.461 ps. They cannot estimate prevalence. Repeated path sets share evidence, and a new command on a familiar layout tests a different question from transfer to a new design.

## Recheck the conclusions

A standalone Python reader uses neither the timing runner nor its scoring functions. It hashes the register and execution receipt, reconstructs all twelve local choices from the response map, and checks the 864 CSV rows, including the two secondary estimators. For the full archive use a Git checkout with history, Python 3.12 or later and the pinned device libraries.

```sh
python3 asic/orders/recount.py
python3 -m unittest asic.orders.test_orders
python3 -m asic.orders.population
python3 -m asic.orders.score
python3 -m asic.orders.query --fetch
```

[Earlier census](../census/) · [Dual-function hardware](../mixed/) · [Stopped-clock readout](../../bench/mixed/)
