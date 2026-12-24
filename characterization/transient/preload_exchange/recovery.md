# Recovering the five expired runs

The first [primary typical run](primary.md) was archived before its temporary artifact expired. The five other runs also completed successfully. GitHub kept each of their raw artifacts for three days. By the time we [requested their archive](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51586477108) the service returned no artifacts. No voltage samples from these five first executions were recovered.

We preserved [the original console summaries](first-executions.json), including the deck hash, row count, DC fallback indicator and six delays in femtoseconds ordered by physical result bit 29, 30, 31, 61, 62 and 63. These are the last crossings relative to the falling source midpoint. We saw these summary values before repeating the runs. The [registered question](plan.md), source files, model pins, time grids, input settings and analysis remained unchanged. A separate [workflow edit](https://github.com/nazeeh111/Silicon-Verdict/commit/a0e5841f0ffc32091dcb398368f560b24a891bd7) extended the temporary artifact lifetime for these studies.

| Placement | View | Original console log | Repeat for raw voltages |
|---|---|---|---|
| carryfliptile | tt | [50711131790](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50711131790) | [51586913203](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51586913203) |
| carrytile | ff | [50711139078](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50711139078) | [51586921421](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51586921421) |
| carryfliptile | ff | [50711154946](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50711154946) | [51586928543](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51586928543) |
| carrytile | ss | [50711169206](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50711169206) | [51586942554](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51586942554) |
| carryfliptile | ss | [50711175853](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50711175853) | [51586957483](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51586957483) |

We rebuilt all 40 netlists and compared each one byte for byte by digest to the original request. All 40 repeated transients matched the recorded request hashes, sample counts and startup flags, as well as all 240 rounded endpoint delays. To audit those comparisons, run `python3 -Bm characterization.transient.preload_exchange.recovery`. This checks all six rounded arrival values, each trace's row count, the circuit digest and the fallback indicator. Matching summaries cannot prove identical voltage files. Only the archived repeats enter the voltage study. The repeats supply no additional independent observations.

A separate [retained-bit intervention](../../../bench/carrytile/targets/plan.md) was planned before testing the new modular operands. Those 24 new simulations reuse the named endpoints, ideal source waveform, models and grid. Compared to the original source commands, the only numerical changes are the sixteen A positions and the same sixteen positions in each Q bank. Their full extra carry is intentionally dropped by the 32-bit device. The original timing question and the retained-bit analysis have different inputs and are reported separately.
