# Which circuit should get the first layout?

**A software result on previously unseen coefficient pairs.** The learned compiler reduced mean excess modeled period relative to the analytic rule by 4.95 percentage points in the ordinary sample. A selector that first mapped all nine candidates did better than either compiler. The experiment uses extracted timing estimates. There are no device measurements in these records.

[Predeclared study](plan.md) · [Scoring rules](analysis.md) · [Prompts and local model](generation.md) · [Task table](records/outcomes.csv) · [Choices](records/choices.csv) · [Pair counts](records/rankings.csv) · [Full results](records/observed.json) · [Electrical and source audit](records/conditions.json)

## Decision and cost

Compute the low byte of xA + yB. A and B are independent unsigned bytes. The 50 training functions use an earlier coefficient range. The new frame contains the 120 unordered odd coefficient pairs between 33 and 63. The ordinary 24 come first in a fixed hash order. The other eight were selected for large disagreement between compiler estimates. Keep them separate. Each candidate's cost is the larger typical setup requirement from two opposite bus placements in IHP CMOS5L. Regret is 100 × (chosen cost / smallest cost among the nine − 1).

The two compilers search the same 1,263-entry menu, including duplicates. Analytic tracks carry and operation depth. Learned applies a ridge correction fitted on 150 historical contrasts against Signed. Neither needs timing or synthesis observations on a new task. Digits uses local Qwen3-0.6B scores to choose among legal signed-digit continuations. The generator, arithmetic, tie rules and compiler designs are supplied separately. These are different information and search budgets. This single trajectory cannot rank model families.

| Selection | Ordinary mean regret | Best or tied / 24 | Stress mean regret | Best or tied / 8 |
|---|---:|---:|---:|---:|
| Signed | 5.66% | 11 | 0.63% | 6 |
| Analytic | 7.91% | 8 | 15.66% | 0 |
| Learned | 2.95% | 17 | 0.98% | 6 |
| Digits | 23.51% | 0 | 15.74% | 1 |
| Last simulated transition | 4.55% | 10 | 5.07% | 3 |
| FPGA route estimate | 6.28% | 14 | 2.62% | 4 |
| Ideal ASIC mapping | 0.17% | 22 | 0.13% | 7 |

The [complete ledger](records/choices.csv) also includes Direct, Binary, Shared, Joint, Skew, logic depth and LUT count. The routed outcomes cover all 288 labels. **121 ideal-wire predictions carry electrical flags**, 84 of 216 ordinary and 37 of 72 stress. Five of 24 ordinary mapped winners and one of eight stress winners have flags. No task meets the stricter all-nine ideal condition. The registered outcome depends on the routed checks, which passed in both orientations. Retaining flagged forecasts was specified before mapping.

Every routing log reports seven skipped LEF58 enclosure entries affecting Cont, Via1, Via2, Via3 and TopVia1, and an extraction option deprecation. See [actual diagnostic counts](records/commands.json). Zero reported detailed-routing and antenna violations does not establish clearance of the skipped rules or foundry signoff. The standalone fixtures cannot be submitted as chips.

## What changed on the ordinary tasks?

| Learned minus reference | Mean difference, pp | Paired 95% range, pp | Wins / ties / losses |
|---|---:|---:|---:|
| Analytic, primary | −4.95 | [−9.12, −0.89] | 15 / 3 / 6 |
| Signed | −2.71 | [−5.38, −0.70] | 8 / 16 / 0 |
| Ideal ASIC mapping | +2.78 | [+0.92, +4.88] | 2 / 15 / 7 |

The primary mean difference in raw period is −88.762 ps. Dropping one task at a time moves the mean regret difference between −5.68 and −4.20 points. The worst learned choice cost 15.40% extra. The ranges use 10,000 paired resamples of whole tasks. They describe sensitivity to the task mix. They say nothing about lot or die variation.

All 16 ties against Signed have **identical RTL**. When these are excluded the learned absolute error in predicted log period ratio to Signed rises from 0.01541 to 0.04623. Fifteen choices also coincide by source with the mapped selector. The stress tasks have seven identical sources against Signed and one loss. Learned therefore trails Signed there by 0.351 percentage points. The [two-source follow-up](../budget/plan.md) addresses how often the learned choice changes the design under a matched mapping budget.

## Ranking reversals

Count all 36 unordered label pairs per task. A strict comparison has no ties at either stage. The denominators therefore differ. There are 188 distinct sources and 187 distinct ASIC maps within ordinary tasks, 64 of each in the stress group. Repeated programs and layouts do not add independent tasks.

| Prediction versus extracted target | Ordinary strict reversals | Stress strict reversals |
|---|---:|---:|
| Simulated settling | 119 / 747 | 55 / 248 |
| Mapped logic depth | 131 / 722 | 55 / 247 |
| LUT count | 259 / 812 | 77 / 276 |
| FPGA period | 186 / 824 | 60 / 279 |
| Ideal ASIC period | 20 / 829 | 14 / 280 |
| Left versus right bus placement | 17 / 829 | 13 / 280 |

The last line compares the two layouts directly. Only one ordinary strict pair differs between the right placement and the maximum of the two. That concordance is partly mechanical because the maximum is calculated from the same two placements.

## Reproduce and inspect

Use Python 3.12 or later from the repository root. The first four checks use local data. The last two retrieve and bind all 1,152 job records, including the original gate input files. Each invocation checks stored outputs. A full-history Git checkout keeps the issuing revisions for the archive comparisons.

```sh
python3 benchmark/unmapped/assess.py
python3 benchmark/unmapped/conditions.py
python3 benchmark/unmapped/responses.py
python3 -m unittest discover -s benchmark/unmapped -v
python3 benchmark/unmapped/assess.py --fetch
python3 benchmark/unmapped/recipe_guard.py --fetch
```

[The source lock](https://github.com/nazeeh111/Silicon-Verdict/commit/0e207060c422266be5602023ebc0779365f2b3a5) is the head of [preparation](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49274180838). [The next lock](https://github.com/nazeeh111/Silicon-Verdict/commit/751edff160ccab89e322e36165bbaea1c9a249ef) precedes both the [left](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49277200487) and [right](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49277205898) placement runs. [Recorded chronology](records/timeline.json) gives the original commit and workflow dates. A [third lock](https://github.com/nazeeh111/Silicon-Verdict/commit/3bc1634b0df1037f7dd3ae2e4545e65f1777a588) makes the six isolated period forecasts public before [the macro comparison](../../asic/deployment/plan.md).

For a fresh engineering run use the `rewrite-prepare`, `rewrite-left` and `rewrite-right` stages in [the build workflow](../../.github/workflows/reproduce.yml), in that order, on a public fork. A preparation difference invalidates a literal repeat of that forecast. File a new run separately. The original ASIC capture retained the full route log and excerpts of the other tool logs. [The stricter reader](recipe_guard.py) also compares the mapping, reference and solver scripts and rejects a changed copy of each routed script and reference on all 576 layouts. The budget extension retains the complete new logs.

A fresh same-family review of the archived program and tool records reproduced the published scoring tables. Its conclusion is provisional with warnings about provenance, aliases, routing scope and simulation-only evidence. It supplies no independent laboratory result.
