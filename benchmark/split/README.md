# Which second mapping was worth buying?

Across **88 held-out coefficient pairs**, Signed plus Split had 2.848% mean excess period. Signed plus the earlier Learned proposal with its registered fallback had 4.960%. Split had lower loss on 41 tasks, the same loss on 28 and higher loss on 19. Choosing a partner with a refitted model instead of always keeping Signed alongside Split raised the mean to 4.853%.

These are cost comparisons on a fixed set of routed ASIC timing estimates. The circuits were never fabricated. The experiment changes the shortlist under a two-mapping budget. It cannot isolate the effect of using an AI model.

[Explore the largest miss](https://nazeeh111.github.io/Silicon-Verdict/lab/#view=cost&set=extension&policy=split&reference=learned&task=k75x77) · [Protocol](plan.md) · [Predictions](https://github.com/nazeeh111/Silicon-Verdict/commit/303f80cc1031b95d5c8dc66bcf18812c3a59a225) · [Choices before routing](https://github.com/nazeeh111/Silicon-Verdict/commit/2eb31e8e1d53192b831db28b996b594ccd99d882) · [All periods](records/costs.csv) · [Raw identities](records/receipts.json)

## Design and outcome

Compute the low byte of `xA + yB` for odd coefficients 65 through 95 with `x < y`. The [first 32 tasks](../gain/) informed both the choice of Split as a comparator and a second fit. Keep them out of this test. Split separates `64(A+B)` and uses signed digits for the two residual coefficients. For each two-map rule choose the lower ideal-wire period before seeing either layout. Score the worse typical period across two bus orientations, relative to the best such period among the nine labels. Reversing which mapping receives priority on equal ideal times changed no deployed choice for Signed and Split.

| Selection | Maps | Mean regret | Worst regret | Choices with ideal electrical flags |
|---|---:|---:|---:|---:|
| Signed alone | 1 | 7.648% | 23.924% | 26 |
| Split alone | 1 | 6.286% | 25.569% | 2 |
| Signed and Joint | 2 | 6.484% | 23.924% | 20 |
| Signed and Analytic | 2 | 5.272% | 23.324% | 24 |
| Signed and original correction | 2 | 5.714% | 23.324% | 23 |
| Signed and Learned with fallback | 2 | 4.960% | 22.555% | 17 |
| **Signed and Split** | **2** | **2.848%** | **21.613%** | **14** |
| Split and adaptive partner | 2 | 4.853% | 23.086% | 13 |
| Lowest ideal period of all nine | 9 | 0.308% | 8.346% | 20 |

The [primary contrast](records/result.json), Split minus Learned, was **−2.112 percentage points**. Across 10,000 paired resamples the descriptive 95% interval was [−3.456, −0.829]. Leave-one-task-out means ranged from −2.278 to −1.877 points. Both selected source and mapped graph changed on 61 tasks. Those are dependent comparisons on a finite grid. The resampling distribution cannot support extrapolation to other designs or processes.

The predeclared adaptive rule learns how much a second program can save over Split using the preceding 32 tasks. It proposed Analytic 68 times, Learned 11 times, Signed six times and Joint three times. Relative to always pairing Split with Signed it had **+2.005 points** of mean loss [0.789, 3.283]. It was better on 14, worse on 31 and tied on 43. It changed 46 RTL selections, 45 mapped graphs. On `67A + 75B` its chosen Analytic circuit required 2,592.253 ps while the fixed pair's choice required 2,192.396 ps.

## Trace a failed decision

On `75A + 77B` the ideal-wire estimates favored Split over Signed by only 3.839 ps. The routed values were 2,412.327 and 2,385.006 ps. The other policy included Learned, which mapped to the same graph as Binary at 2,147.987 ps. Split therefore paid 264.340 ps relative to Learned, a loss of 12.306 percentage points on this task.

A [post hoc decomposition](records/decomposition.json) asks two questions separately. Did the shortlist contain a good design? Did the ideal-wire selector deploy the better one? Write the best of all nine as `O`, the best offered as `M` and the deployed cost as `D`. Both terms use the same denominator.

```text
100 (D − O) / O = 100 (M − O) / O + 100 (D − M) / O
```

| Rule | Loss from shortlist | Loss within shortlist | Nine-way best absent | Slower member selected |
|---|---:|---:|---:|---:|
| Signed and Split | 2.718 pp | 0.130 pp | 39 | 5 |
| Signed and Learned with fallback | 4.878 pp | 0.083 pp | 55 | 4 |
| Split and adaptive partner | 4.742 pp | 0.112 pp | 48 | 9 |

On 47 tasks Learned supplied distinct RTL. The primary mean difference there was −0.612 points (21 lower, 12 equal, 14 higher). On 41 tasks the Learned source duplicated Signed, so the registered rule bought Joint. The difference there was −3.832 points (20 lower, 16 equal, five higher). Thirteen second mappings in the Learned policy reproduced the first graph even after source-level deduplication. The primary rule was fixed before these subgroup checks. Do not read the full mean as a comparison of two distinct new proposals in every case.

## Stages and dependence

The two batches each contain 44 tasks. The 792 entries have 706 distinct source hashes and 685 distinct mapped graphs. Each has a SAT check with a wrong-answer control, all 65,536 byte pairs, three FPGA route estimates and two ASIC layouts. All 1,584 ASIC orientations had a usable target. Keep the initial electrical flags on 273 of 792 ideal mappings. They describe a separate stage. Among pairs strictly ordered in both columns, 531 of 2,451 unit-delay rankings, 551 of 2,512 depth rankings, 807 of 2,948 FPGA route rankings and 165 of 3,013 ideal-wire ASIC rankings disagreed with the two-orientation target. The two physical orientations disagreed in 144 of 3,014 strictly ordered pairs. These are overlapping pairs of labels within tasks.

## Reproduce

Use Python 3.12+ at the repository root. The first two scripts use separate implementations of choice, eligibility and cost calculations. The third uses exact fractions to recompute both loss components from all routed periods. The final command needs Git history and fetches and checks the archived native outputs. Use `--raw` when the Git objects are already available.

```sh
python3 benchmark/split/independent.py
python3 benchmark/split/policy_cost.py
python3 benchmark/split/decomposition.py
python3 benchmark/split/policy_cost.py --fetch
```

The [registration](records/programs.json), [training record](records/training.json) and two original decision files ([north](records/north/partners.json) and [south](records/south/partners.json)) remain fixed. The public workflow uses stages `budget-north-prepare` and `budget-south-prepare` followed by `left` and `right` in place of `prepare`. A rerun on these functions tests reproducibility. New prospective claims require new functions and a separate freeze.
