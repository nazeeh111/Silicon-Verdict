# Four-tap selections before routing

The [public freeze](https://github.com/nazeeh111/Silicon-Verdict/tree/dd5dc5d0aa30ea2dba0dafffe2994a4ec00a0f23/benchmark/sparse/fir) contains **64 tasks, 640 distinct Verilog sources and 627 distinct mapped files** counted within task. The [first decisions](choices.csv) and all exact coefficients are fixed. No filter placement was run when these predictions were made.

[Study plan](plan.md) · [Frame](frame.json) · [Coefficients](fit.json) · [Predictions and ties](predictions.json) · [Digests](freeze.json) · [Four archives](maps.json) · [Independent report replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51967585064)

## What differs in advance

The original fit changes **11 of 64** mapped choices in six magnitude families. Each change selects different mapped bytes. The tasks are `f0v6`, `f1v5`, `f1v7`, `f2v0`, `f2v4`, `f2v7`, `f3v0`, `f4v4`, `f4v6`, `f7v3` and `f7v6`. The primary prediction is a lower mean of worst-case loss for this fit. Only these changes can contribute. There are 19 tasks with a tie for the minimum mapped period and 19 with a tie for the fitted criterion. The registered tie order is binding.

The updated fit changes nine choices from mapping. The conservative rule changes the same nine and chooses the same source as the updated fit throughout. Their eventual losses must be equal. This is a property of the decisions, independent of the routing results.

| Pre-placement rule | Direct | Balanced | Folded | Digits | CSA | Majority | Coupled | Weave | Compatibility | Sparse |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Mapped period | 19 | 2 | 6 | 15 | 9 | 0 | 2 | 10 | 0 | 1 |
| Original fit | 20 | 3 | 7 | 14 | 8 | 0 | 1 | 5 | 0 | 6 |
| Updated fit | 19 | 3 | 7 | 14 | 8 | 0 | 4 | 7 | 0 | 2 |
| Unit-delay settling | 10 | 0 | 0 | 19 | 13 | 0 | 0 | 22 | 0 | 0 |

The counts refer to selected sources after resolving ties. For this subproblem the first sparse, model-off and shuffled searches returned the same Verilog. We retain all 768 proposal labels and run one job per text. A Sparse choice cannot be attributed uniquely to a trained model. The compatibility search supplied a different graph. There is no competition result or participant endorsement here.

Of the 2,880 source pairs, 192 make up the score-independent reference sample. Outside it, 493 pairs have strictly opposite rankings between transport simulation and mapping. The rule selecting at most three of those pairs per task picked 186. The remaining comparisons stay in the full census.

## Evidence before placement

[Map A](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51964933994) · [Map B](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51965707138) · [Map C](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51965772477) · [Map D](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51965839346) · [Compact archived reconstruction](https://github.com/nazeeh111/Silicon-Verdict/tree/3e36716b55e9fafdcaff747b9fa97c1692d9631a/audit/sparse/records)

All 640 sources and mapped designs passed their recorded proof and simulation checks. Every source had 4,096 mixed Icarus inputs and the same 65,536 complementary transitions in the unit-delay transport model. Mapped period uses the worst of ten capture endpoints in the typical library. It is an estimate with ideal wires. No routed, FPGA or chip observation enters any decision.

**Complete proof.** Two direct SAT feasibility comparisons with 15-second solver limits timed out. The final checker [exports an AND/inverter graph](proof.py) from each design and [enumerates the full 24-bit domain](domain.py) in 256 chunks. At the first rising edge all input bits are free Boolean variables. Earlier state is arbitrary. At the second edge the input is unknown. After two edges every output must be determined by the first word alone. Unknown dependencies cause rejection. Each graph uses the real Boolean cell models for the registered designs with reset inactive. A separate signed dot product with the specified bias is evaluated through two 4,096-entry partial sums. The checker compares ten output columns at every word. The certificate depends on the correctness of Yosys translation and the supplied cell functions.

SAT at the all-zero word additionally checks that the recorded result passes and that flipping the top bit produces a counterexample. This smaller control by itself leaves all other inputs untested. The [tests](test_frame.py) also check a defect visible at only the last word, unexpected clocks and state leakage. [An independent reader](test_forecast.py) recomputes all nine choices from the setup and hold tables and compares each candidate against each competitor in every setting.

## Reproduction

Use Python 3.12 or later from the root. For the last command, retrieve each public archive into a temporary Git database, check the exact reports and discard the database. The other commands use the compact records. There is no payment, submission or device access.

~~~sh
python3 -B -m benchmark.sparse.fir.frame --show f7v5-sparse
python3 -B -m benchmark.sparse.fir.forecast
python3 -B -m unittest discover -s benchmark/sparse/fir -t . -v
python3 -Bu -m scripts.temporary_replay filter-maps
~~~

The [Linux driver](run.sh) uses the pinned image and the same byte-oriented pin fixture as the prior study. On a clean workspace with the toolchain from the [manual workflow](../../../.github/workflows/reproduce.yml), pass `map-a` through `map-d` for the four mapping sets. For the eight placement sets, use the [routed port reader](routed-ports.md) with `place.sh` and arguments `a` through `h`. Each stage needs its own empty build directory.

SHA-256 of the freeze is `c49bf6db51a23c71b87a44ad0e760de58932548ee1bdf9bc4fed626b87fb3f45`. The prediction file is `1ae9f89119cb75fe74d57514ba963819444fc02c6850d07072d33f332314caa4`. Both digests are checked before routing.
