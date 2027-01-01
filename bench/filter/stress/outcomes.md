# When another placement cannot help

**Eight choices and two proofs of impossibility used 64 timing reports.** All ten decisions required the smallest number of reports possible for their conclusions. The 56 deferred reports confirmed every decision. The nominal order with the same robust stopping test also needed 64. The main result here is the ability to prove when to stop, including when a better outcome has become impossible.

[Run your own RTL](usage.md) · [Model and derivation](README.md) · [Initial reports](first.json) · [Completed reports](rest.json) · [All policy replays](live-results.json)

## What was known when

1. The [registered protocol](https://github.com/nazeeh111/Silicon-Verdict/commit/1b4f943035e96eb89d38ab8ffbc2c1dfe1d94ebf) chose four previously mapped filters with no placement reports and six new switchable filters selected by a deterministic shuffle. The four reserve tasks had been screened on synthesis properties. Their outcomes should stay separate from the six new functions.
2. The [pre-placement record](https://github.com/nazeeh111/Silicon-Verdict/commit/087b5c55a1e6adc0f6f1281c890b27ad5488d1db) fixed four netlists per task, all seeds and priorities, and [clarified how a blocked rival could still matter](details.md). On each new task all four designs agreed with an independent integer computation at every one of 2,097,152 inputs. The checker also verified 120 individual disagreement bits across the 24 new source and mapped designs. The reserve recheck covered all 16 existing maps.
3. The queue requested a single placement at a time within each task. The [published stop](https://github.com/nazeeh111/Silicon-Verdict/commit/9573e85c7542fd2cb89b7335fce0c831fedd31d2) came before the first deferred job. It contains the placement reports, connected pins, packed LUTs, timing graphs and ordered witnesses. The independent reader used 459 scalar checks at this point.
4. Each unrequested placement was then executed once. All 120 jobs were paid for. The complete replay required 870 scalar checks. All counters here are placement jobs. No elapsed-time gain, chip performance, physical power advantage or population rate is estimated.

## The two cases to inspect first

On each task a lower worst period across seeds 17, 53 and 97 is preferable. All designs share a data-wire multiplier ranging from 0.8 to 1.2. Each data link can also move independently by 1% of that scaled delay. The criterion is exact optimality everywhere, including ties. This is a declared **model** of uncertainty.

| Reserve filter | Winner at nominal timing | Reports at stop | Exact decision | Best fixed option after audit | Worst excess of that option |
|---|---|---:|---|---|---:|
| 9–27 | Direct | 6 | Direct | Direct | 0 |
| 11–15 | Delta | 8 | Impossible | Delta | 1.046897% |
| 13–25 | Direct | 6 | Direct | Direct | 0 |
| 17–29 | Direct | 8 | Impossible | Direct | 1.090587% |

**11–15.** At nominal timing Delta's 29,197 ps beats Direct's 29,421 ps. At a shared multiplier of 0.8, slow wires for Delta give 3,248,297/125 ps at seed 97 while even the largest Direct period on its fast side is 3,214,643/125 ps at seed 53. The resulting fractional loss is 33,654/3,214,643. With uncertainty in the opposite direction at multiplier 1.2, Direct can lose to Delta. One observed seed each also rules out Fold and Butterfly. These are different allowed scenarios. The claim is that **no one fixed design works in every scenario**.

**17–29.** Direct leads at nominal timing by 386 ps over Delta. At 1.2 it can instead lose by a fraction 41,033/3,762,469. At 0.8 Delta can lose to Direct. Again only Direct and Delta needed complete rows. The first seed of each other design sufficed.

One way to change those decisions would be to establish much tighter local variation, with the same shared range. The maximum safe local radii are 35/138,116 (about 0.02534%) for Delta on 11–15 and 79/48,933 (about 0.16145%) for Direct on 17–29. A separate option is to permit the stated worst excess. Neither change is assumed in the exact decisions. No such local calibration has been physically established.

## Switchable coefficients

In the second group, one input bit exchanges the two coefficients on every evaluation. The two conventional designs use a direct sum or exchange inputs before multiplication. The two alternatives are arithmetic rewrites of the same function. The coefficient assignment was fixed before synthesis. These data cannot attribute an effect to a model's identity or to a design's author.

| Filter | Choice | Reports | Largest nominal period | Limiting rival at 1% local |
|---|---|---:|---:|---|
| 7–31 | Delta | 6 | 28,085 ps | Fold |
| 7–21 | Delta | 6 | 30,852 ps | Fold |
| 21–27 | Butterfly | 6 | 31,051 ps | Fold |
| 3–11 | Delta | 6 | 29,635 ps | Butterfly |
| 17–19 | Delta | 6 | 26,033 ps | Fold |
| 29–31 | Butterfly | 6 | 29,938 ps | Delta |

In each case fewer than six reports would leave either a missing placement in the chosen design or an entirely unobserved rival. An impossibility certificate needs at least two complete rows because a design cannot block itself. Together with one job on each remaining row, the floor is eight. This argument assumes strictly positive unrestricted missing costs. A stronger independent bound on unfinished placements could change the counts.

## Matched comparisons

All strategies see the same ordered seeds and reported envelopes. Only the first column after the group ran prospectively. The next four columns change the order of requests while retaining both robust stopping conditions. All but full enumeration may stop early.

| Group | Adaptive | Declared first | Fewest LUTs | Least depth | Nominal order | Full enumeration |
|---|---:|---:|---:|---:|---:|---:|
| Reserve | 28 | 28 | 32 | 28 | 28 | 48 |
| Switchable | 36 | 61 | 36 | 57 | 36 | 72 |

A separate scalar-only procedure uses nominal ordering **and** a nominal stopping test. It took 25 reports on the reserve and 36 on the switchable tasks. All ten choices were optimal at nominal timing. Two of the four reserve choices could lose within the specified variation. Fewer LUTs identified the correct option without testing in all six switchable cases, but would incur up to 8.715% excess on the reserve. Starting with the first-listed Direct design on switchable 17–19 without testing can cost about 22.535%. Full precision, per-control queries and losses appear in [the decision file](live-results.json).

## Verify offline

From this directory with Python 3.12 or newer, run

~~~sh
python3 -IB freeze_queue.py
python3 -IB read_queue.py
python3 -IB read_queue.py --audit
python3 -IB score.py
python3 -IB check_scores.py
python3 -IB test_order.py -v
~~~

The first command replays the logic proofs. The next two recompute the graphs, the requests made at every prefix, the exact excesses and the minimum evidence, first without and then with the audit. The fourth reconstructs the policy tables. The fifth independently checks all 70 policy and scalar comparisons. The [test of the actual runner](test_timing.py) also needs the EDA programs. It simulates a pause after two jobs, rejects seven damaged copies and verifies that the remaining selection and audit never replace earlier reports.

To rebuild the new designs, use `python3 -IB switch.py maps PATH` and `python3 -IB switch.py truth PATH` for the same new private directory. The reserve uses [the original filter maps](../README.md). Only use the registered queue runner with matching software, mapping and pin digests. Supply the SHA-256 of [queue.json](queue.json) independently. An unattended placement can fail. Keep its directory, including logs. Do not count a missing or invalid route as fast or slow. For alternative environments and arbitrary trusted Verilog use the [ordinary queue](usage.md) and record it as a new experiment.
