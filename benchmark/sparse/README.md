# What a minimum-cost compressor tells us about timing

[Four-tap holdout](fir/) · The frozen timing correction raised mean worst-case loss by 7.348 ps on 64 filters. Includes every change, the 61 pre-routing fanout warnings and independent checks of both studies.

[Four-term holdout](accumulate/) · Frozen choices, all 380 placements, an independent check of the losses and sharp error bounds.

[Try a timing decision](https://nazeeh111.github.io/Silicon-Verdict/sparse/) · [Step through the gates](https://nazeeh111.github.io/Silicon-Verdict/sparse/#truth) · [Frozen choices](https://github.com/nazeeh111/Silicon-Verdict/tree/286916f9d083c032363b11b45c665cae8e3f66d3/benchmark/sparse) · [Timing ledger](records/timing.csv) · [Decision loss](records/decisions.csv) · [All pairs](records/pairs.csv)

On one task, the learned policy found a circuit of cost **74**, the lowest possible. The compatibility heuristic needed **88**. Repeated across eight bit positions and implemented in IHP SG13 CMOS5L, the cheaper solution required **98.652 ps more** in the first audited timing comparison. The difference includes registers, a final addition and the clock network. [Inspect the exact two sources](https://nazeeh111.github.io/Silicon-Verdict/sparse/#layout?task=p1m2&method=sparse&series=first&corner=tt&side=both&audit=connected).

This is one example selected after inspecting the results. All periods below are static timing estimates. There are no board or chip measurements here.

## Search and controls

We ran the [released Trace-RTL-1B sparse model](https://github.com/nazeeh111/Trace-RTL-1B/releases/tag/trace-sparse-v1) on two clean Linux workers. It selects an expert in a Boolean program search. The release has 1,000,503,121 parameters and uses 1,287,121 per decision. We checked all 38 weight files. This model and the [small carry pilot](../trace/) are separate releases from a project with the same repository owner.

A compressor takes three one-bit terms. For product count `p` the first `p` terms each use a pair of independent bits combined with AND. A three-bit phase mask complements selected terms. The two output bits give their sum. The first valid search run supplies the primary proposals. Unsolved tasks remain in the denominator. [See the execution log, machine differences and records](execution.md).

| Beam search | Solved / 32 | Minimum / 32 | Changed first program on rerun |
| --- | ---: | ---: | ---: |
| Trained sparse routing | 24 | 24 | 6 / 24 |
| Base network alone | 24 | 18 | 8 / 24 |
| Shifted expert index | 24 | 20 | 10 / 24 |
| Compatibility rule | 32 | 0 | 8 / 32 |

[The exact minimum](minimum.md) is `64 + 10p` for signed ANDs at 10, XORs at 17 and free inversions. A hand-written propagate/generate circuit reaches every minimum. The three learned variants miss all eight plain-adder masks. All 104 first costs repeated. Thirty-two instruction lists changed. The [second set of programs](repeat.md) gets its own results throughout.

Repeating some truth rows [rescued all eight full adders](weights.md) without changing which circuits were legal. We then fixed this intervention before testing it on **all 257 other eligible three-input classes**. It found 128 minima against 137 for uniform replication, gaining 12 and losing 21. [See the complete test and the independent lower bounds](orbits/). Whether a case appeared in upstream training is unknown.

## Which circuit would we choose?

The [protocol](plan.md) repeats the program across eight columns and adds the low and shifted high words. All input bytes are independent. A product here means bitwise AND. The four controls are ordinary inferred addition, propagate/generate, majority carry and a split carry equation. We verify the ten-bit sum, including after mapping and routing, and require a perturbed circuit to fail. The two runs supply 198 original and 18 additional distinct source jobs.

We select the shortest ideal mapped typical period among the four controls, then repeat with Sparse available. A tie prefers a control. A search miss adds no option. Separate policies use each other proposal or all labels. We compare the larger typical required period of two mirrored input placements. Each design must pass both orientations and all three cell corners. Regret is the excess period as a percentage of the best available routed period across all methods on that task. A known period with excluded competitors gives only a lower bound.

**The original parser qualifies zero of 216 jobs.** It reports clock balancing cells with unconnected outputs as annotation failures. The [post-inspection audit](clock-loads.md) accepts only a specifically verified open output whose input load is present and connected through layout and extraction. It qualifies 150 jobs. All 132 layouts with three products still fail the electrical limit. Their clock root drives 16 loads against a limit of eight. These results and the missing comparisons are preserved.

### First inference run with the conditional audit

| Decision rule | Exact tasks / 32 | Best including ties | Mean regret on those tasks | Worst |
| --- | ---: | ---: | ---: | ---: |
| Controls | 24 | 14 | 2.083% | 11.928% |
| Add Sparse | 24 | 14 | 2.059% | 11.928% |
| Add base network | 24 | 14 | 1.942% | 11.928% |
| Add shifted routing | 24 | 14 | 2.059% | 11.928% |
| Add compatibility | 24 | 18 | 0.436% | 3.532% |
| All by mapped period | 24 | 18 | 0.318% | 2.661% |
| All by unit-delay settling | 24 | 8 | 3.760% | 11.817% |

The two decisions changed by adding Sparse are `p1m2` (23.894 ps shorter) and `p1m4` (13.773 ps longer). Both fall inside the 50 ps band from allowing ±25 ps per candidate. On the 16 tasks with a Sparse and compatibility solution and a resolved comparison, the cheaper Sparse circuit has the longer estimated period nine times. These are conditional counts on a small, structured panel.

| Label pairs | Total | Same strict order | Opposite | Tied in at least one stage | Unresolved |
| --- | ---: | ---: | ---: | ---: | ---: |
| All | 752 | 394 | 85 | 49 | 224 |
| Hash draw | 96 | 49 | 13 | 10 | 24 |
| Stress | 71 | 45 | 3 | 0 | 23 |

The rows compare ideal mapped period with routed period. No opposite order exceeds the band at both stages. The hash draw takes three pairs per task. The separate stress selection prioritizes pairs where unit-delay settling and mapped timing disagree. Some tasks have fewer than three such pairs left. Stress enrichment did not establish a higher reversal rate. The second inference run gives 81 opposite orders and 224 unresolved. [All secondary views](records/scores.json) keep CPU runs, pin orientations, cell corners, ties and exclusions distinct. Methods can repeat the same program. Label pairs, jobs and masks are dependent.

[The clock-tree follow-up](fanout/) rerouted all 216 jobs under one new rule. All 432 new layouts passed. Among 355 distinct source pairs strictly ordered under both clock configurations, 42 reversed. The original exclusions and the original selection rule remain unchanged.

## Replay from a clean checkout

Run at the repository root with Python 3.12 or later and Node 24. These commands read compact results. Neither a weight download nor a layout installation is required.

```sh
python3 -B -m benchmark.sparse.issue
python3 -B -m benchmark.sparse.optimum
python3 -B -m benchmark.sparse.row_audit
python3 -B -m benchmark.sparse.orbits.judge --lower
python3 -B -m benchmark.sparse.measure
python3 -B -m benchmark.sparse.viewer
node test/sparse.cjs
```

The [browser checks](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51907530180) exercise the timing and logic views, keyboard navigation and exports from a clean checkout and the public deployment. A user can download a Verilog implementation, a CSV with the current decision or a Boolean program with both truth bytes. [Source of the browser projection](viewer.py).

To compare with the original reports, use `python3 -B -m benchmark.sparse.routes --raw --fetch`. This retrieves the evidence commits. Use the [execution instructions](execution.md) for new inference. Secure each result separately and keep existing receipts unchanged.
