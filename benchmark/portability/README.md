# SV4 · Can an FPGA choice survive ASIC routing?

**The learned correction changed predictions but left all twelve decisions unchanged.** Both the corrected and uncorrected ASIC rules picked a best circuit on ten new filters. Their two misses cost 7.833 ps and 12.003 ps. This comparison establishes no benefit from learning. These are timing estimates for isolated registered blocks. No board or chip was measured.

[Interactive comparison](https://nazeeh111.github.io/Silicon-Verdict/portability/) · [Plan](plan.md) · [Public forecast](https://github.com/nazeeh111/Silicon-Verdict/commit/a0d7a2b16a9352af3ef661ace4dcfc6826b2b63e) · [Evaluation](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49041839723) · [Raw reports and netlists](https://github.com/nazeeh111/Silicon-Verdict/tree/2c00836c2e1bef3a9e024aef4abaf733fbf9943c/audit/sv4/records)

## What a choice cost

We tested four equivalent programs for each of twelve withheld byte filters. The cost is the larger of two typical-library periods after exchanging the sides of the input and output buses. We subtract the best period for that filter and divide by that best period. Each function has equal weight. Lower is better.

| Frozen rule | Best of four | Mean excess | Worst excess |
|---|---:|---:|---:|
| Pre-placement ASIC | 10/12 | 0.081% | 0.579% |
| Learned correction | 10/12 | 0.081% | 0.579% |
| Fewest textbook operations | 10/12 | 0.330% | 3.560% |
| Minimum generic depth | 10/12 | 0.535% | 5.843% |
| Median FPGA period | 8/12 | 1.188% | 9.724% |
| Always Signed | 8/12 | 1.488% | 9.724% |
| Always Direct | 0/12 | 17.660% | 35.561% |

[All twelve rules](records/summary.json) include the other two fixed circuits, simulation, LUT count and a hash draw. Signed had the lowest mean loss among fixed circuits. Skew is a fixed candidate here. There was no new model inference.

The primary difference in mean excess period was exactly zero on every task. For FPGA minus always Signed, the mean was −0.300 percentage points. The descriptive 95% interval was [−0.899, 0] and the leave-one-function-out range was [−0.327, 0]. Only **21a + 25b** changed. FPGA chose Binary, improving on Signed by 69.307 ps, while Skew was another 68.588 ps faster in the ASIC model. The intervals resample twelve whole functions 10,000 times. Neither contrast supports a general improvement claim.

## When rankings change

On **19a + 25b**, Signed beat Binary in the FPGA estimate (15.017 vs 16.566 ns). Binary beat Signed in the extracted ASIC model (1.970888 vs 2.162544 ns). Both pin configurations and all three cell libraries support the latter ordering. The FPGA choice incurred 9.724% excess period here.

| Comparison with extracted ASIC | Training, strict pairs | Test, strict pairs | Test, both margins over 1% | Test, fixed Direct sample |
|---|---:|---:|---:|---:|
| FPGA median | 20/70 | 15/72 | 12/64 | 2/12 |
| Pre-placement ASIC | 0/70 | 7/72 | 2/66 | 2/12 |

Each cell counts reversals over eligible comparisons. Two training pairs tied. Of the 15 FPGA reversals, 14 persisted across all six ASIC views and nine exceeded 1% in the FPGA and every view. Changing the pins alone reversed one of 72 test orders at typical conditions. It did not clear 1% on both sides. Pairs reuse circuits. The 72 pairs, multiple seeds and cell libraries do not supply independent replications.

## Did the correction improve the estimates?

This [exploratory check](diagnostics.json) was added after scoring. It uses the frozen ratios without refitting. For each candidate other than Signed, divide its period by Signed’s period for the same filter. Take the absolute natural logarithm of the forecast ratio divided by the routed ratio. A value of zero means an exact prediction. This measures prediction error separately from the cost of choosing the wrong design.

The correction brought **15 of 36 ratios** closer and reduced mean absolute log error on **3 of 12 filters**. Overall error rose from 0.019688 to 0.021017. Root mean square log error rose from 0.022303 to 0.024669. Removing any one filter still left a positive increase in mean absolute error, ranging from 0.000610 to 0.002574. The correction reversed none of the 72 strict pre-placement orders. Evaluating against each pin and library combination individually also gave higher mean absolute error with the correction. These are correlated sensitivity checks on the same functions.

## Electrical qualifications

The [training](records/train.json) and [test](records/physical.json) cohorts each contain 48 programs and 96 placements. Every placement passed the declared timing screen, with eight setup and hold endpoints, nominal extracted wires, 100 ps setup and 30 ps hold uncertainty. All 17,010 held-out signal nets were accounted for. Only the supply ports were outside the timing checks. The [individual limit reports](records/limits.json) show 33 fanout violations on 14 training programs and 23 on 12 new programs before placement. There were no reported slew or capacitance violations. All 576 post-route limit reports were empty.

The router reported zero detailed-route and antenna violations, but DRT-0349 skipped LEF58 enclosure rules without CUTCLASS. RCX-0514 flagged a deprecated argument. These comparisons are diagnostic. No foundry checks, integrated die, area benefit or physical speed claim follows from them.

## Reproduce

From the repository root with Python 3.12 or later, run the following offline checks.

```sh
python3 benchmark/portability/selftest.py -v
python3 benchmark/portability/binding.py
python3 benchmark/portability/outcome.py
python3 benchmark/portability/audit.py
python3 benchmark/portability/limits.py
python3 benchmark/portability/export.py --check
python3 benchmark/portability/diagnostics.py
python3 benchmark/portability/test_diagnostics.py -v
```

The original scorer regenerates the three CSVs and summary byte for byte. The independent audit starts from eight endpoint slacks and three FPGA seeds, recomputes the 144 decisions and checks both intervals using integer resampling. In [decisions.csv](records/decisions.csv), `regret` is a **fraction**. Multiply by 100 for percent. In the summary, `switches` counts choices different from **Direct**, including 12 for always Signed. In [periods.csv](records/periods.csv) the FPGA column is in ps and ASIC times are in fs. [Pair deltas](records/pairs.csv) are first minus second in the respective column units. Positive time differences favor the second method.

To recover all three original evidence trees, run `python3 benchmark/portability/binding.py --fetch`, then `python3 benchmark/portability/limits.py --raw`. Use `binding.py --raw` thereafter. The [training](records/training-run.json), [preparation](records/prep-run.json) and [evaluation](records/evaluation-run.json) receipts pin the archives. The evaluation rebuilt the FPGA table and mapped features byte for byte before placement. To reroute, select `port-evaluate` in the [clean build workflow](../../.github/workflows/reproduce.yml). It verifies the lock before routing and compares the regenerated panel and scores with the committed files.
