# Correcting the ranking did not change the reference decisions

The fitted selector and the uncorrected area–period product made the **same 12 choices**. Both picked a lowest-cost program 11 times. A simpler rule minimizing the mapped period alone picked a minimum nine times, yet its mean cost penalty was smaller. This is a result about predicted circuit performance in a fixed benchmark. It supplies no board, measured energy or silicon result.

[Prediction commit](https://github.com/nazeeh111/Silicon-Verdict/tree/430f1699b764e878e717960e24d2eb1eefe2d31c/benchmark/trace) · [Forecast table](forecast.md) · [Each of 456 choices](decisions.csv) · [Each of 522 layouts](layouts.csv) · [Pair and regret counts](scores.json) · [Raw evidence index](targets.json)

## The cost of one decision

On 23-bit controlled addition and subtraction, the direct product and its fitted correction selected Skip 8. Both incurred **9.708% excess** over Stagger. The time-only choice was the neural proposal at 0.255% excess. All other product decisions in the reference arm attained a minimum. Thus the cost of that one mistake, divided by 12, explains the entire reference mean. A winner count treats every error equally. A cost ratio distinguishes a near tie from a substantial loss.

For each implementation take the slower required period across three cell views, multiply by placed cell area and retain the larger product across left and right pin assignments. Each operand in a product comes from the same layout. Regret divides the selected cost by the lowest observed cost for that task, then subtracts one. The table gives means of task-level regret in percent. The three arms serve different purposes. We do not pool them.

| Selection rule | Reference, 12 | Stress, 6 | Remainder, 6 | Reference minima |
|---|---:|---:|---:|---:|
| Direct synthesis | 41.5551 | 74.5783 | 50.7020 | 4 |
| Neural proposal | 40.0471 | 64.7611 | 47.9613 | 0 |
| Fixed Skip 8 | 3.4358 | 4.3870 | 6.4165 | 5 |
| Unit-delay simulation | 9.0597 | 5.2746 | 4.6781 | 4 |
| Mapped period | 0.4626 | 0.0126 | 0.4793 | 9 |
| Mapped product | 0.8090 | 0.0000 | 1.6696 | 11 |
| Fitted product | 0.8090 | 0.0126 | 0.0000 | 11 |

This was a transfer of the released carry proposal into new widths and a different library. The source's original acceptance test and its fallback are outside this comparison. The separate [historical question](forecast.md#historical-question) asks whether the published 32-bit carry-in area lead transfers. That design saved 0.066% over direct inference but lost its unique lead. No causal effect of using AI can be inferred.

## Two changes and a sampling check

Only two choices changed in the full prospective set, both from Skip 8 to KS. On the stress task sub-51, Skip 8 attained the minimum and KS cost 0.07585% more. On the remainder task addsub-39, KS attained the minimum and Skip 8 cost 10.01769% more. Neither result can change the preassigned reference estimate.

There are six ways to take two of four widths within one operation. We evaluated all 46,656 combinations across six operations, keeping the trained weights and costs fixed. In 23,328 panels the fitted choice cost less, in 11,664 it cost more, and in 11,664 it tied. The observed panel is a tie. The range of mean changes runs from −0.83481 to +0.00633 percentage points, rounded outwards. This distribution describes selection within these 24 tasks. Neither the reference sample nor the alternate panels represent a population of manufactured dies.

## Pair reversals

Each pair of distinct programs within one task contributes exactly once. Opposite means a strict preference in each direction, and a tie means either or both differences vanish. The cost endpoint is the larger of the two layout products.

| Reference comparison | Opposite | Same | Tied |
|---|---:|---:|---:|
| Settling ticks and cost | 158 | 419 | 36 |
| Generic depth and cost | 167 | 402 | 44 |
| Inverse FPGA frequency and cost | 131 | 413 | 69 |
| Mapped period and cost | 31 | 571 | 11 |
| Mapped product and cost | 32 | 570 | 11 |
| Fitted product and cost | 31 | 574 | 8 |
| Left and right layout products | 37 | 568 | 8 |

The fitted rule has one fewer strictly reversed pair in the aggregate and a different number of ties. It did not change the selected reference programs. This is why the benchmark reports both endpoints.

## Engineering checks

Of 522 held-out orientations, 503 passed every registered engineering check. Eighteen had antenna violations and one exceeded the 20 ns setup budget. Those 19 remain in the numerical report. The [raw records](targets.json) cover every proposal with no selective removal. The registration required a complete clean task for a qualified decision. A full engineering-qualified estimate is therefore withheld. The following diagnostic keeps only tasks where **every** tested program and both orientations passed.

| Eligible subset | Tasks | Mapped period | Mapped product | Fitted product |
|---|---:|---:|---:|---:|
| Reference | 10 | 0.5552% | 0.9708% | 0.9708% |
| Stress | 4 | 0.0190% | 0.0000% | 0.0190% |
| Remainder | 5 | 0.0000% | 2.0035% | 0.0000% |

The [antenna](diode.md) and [setup](margin.md) studies are separate engineering responses to observed failures. No repaired result enters the original training, prediction, primary loss or eligible subset. Router and library checks on isolated designs do not certify a shuttle.

## Reproduce and challenge

Use Python 3.12 or newer at the repository root. The first three commands work offline. The last two require the main Git history and read the pinned public evidence. No external tools are executed from the recovered files.

```sh
python3 -B -m benchmark.trace.seal
python3 -B -m benchmark.trace.assess
python3 -B benchmark/trace/crosscheck.py
python3 -B -m benchmark.trace.preflight --fetch
python3 -B -m benchmark.trace.assess --fetch
```

The [clean input replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50530887151) rebuilt the fitted model and forecast. The forecast was public before the first target run. Each target commit descends from the activation commit and carries the same prediction and roster bytes. The [first clean target replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50534453468) returned the same observations but a different score digest. Reordering two flag lists in cin-53 and cin-69 was sufficient to reproduce the discrepancy. We sorted unordered reporting lists, preserved the frozen decision order and added a permutation regression. The [second clean replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50535059681) then agreed with both digests. The standalone checker independently recalculates all choices and pair counts and obtains the sampling distribution by convolving six discrete distributions.
