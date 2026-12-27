# What two complementary tests can and cannot detect

Across eight routed adder blocks the observed bytes matched the [frozen predictions](forecast.md) for **46,080 simulated single-bit faults**. Each selected register was distinguishable from a correct write on exactly one of the two inputs. Applying the old target list to two new placements missed **174 of 2,286** nominations from their own timing analyses.

[Plan](plan.md) · [Freeze commit](https://github.com/nazeeh111/Silicon-Verdict/tree/89fecfadfda97737bedf1e3918eaf74b70c4126c/bench/carrytile/complement) · [Per-layout counts](records/results.json) · [All 9,504 lane and corner rows](records/maxima.csv.z) · [Subsequent full-bit check](all-bits.md)

## Can both designs be checked on one input?

The [same-trial explorer](https://nazeeh111.github.io/Silicon-Verdict/contrast/) lets you hold both nominated registers and inspect the readout. With the previous inputs only 2,696 of 4,536 eligible comparisons expose both registers together in each branch. A [minimum schedule](simultaneous.md) fitted to the eight known layouts needs 190 complementary pairs for full coverage. A schedule covering every pair of possible positions needs 374. Both numbers assume the same resets, controls and byte-distance floor. See the [raw gate observations and replay](simultaneous-gates.md).

## A concrete test

On a falling carry with 31 low propagate bits, both settings below produce the arithmetic result `7FFFFFFF`. Only one can reveal a retained bit 31. All values in the table are hexadecimal. Each response is the low 32 bits of A + Q + final carry. The bypass broadcasts the final carry, here zero.

| Input | A | Stored Q | Arithmetic target bits exposed | Bypass target bits exposed |
| --- | --- | --- | --- | --- |
| First | E10F0F0F | 9EF0F0F0 | 31, 30, 29 | 31 |
| Complement | 1EF0F0F0 | 610F0F0F | None | 30, 29 |

Return to `python3 -B -m bench.carrytile.complement.vectors --example 253` to inspect the two pulse programs. The second arithmetic trial could read the correct values at **all three** target bits even if those bits never captured. It cannot serve as an independent confirmation of a write on the first trial.

The [algebraic proof](contract.v) relates the two input settings. Complement both operands. Through the first stop in the carry chain the correct sum bits and their transition directions agree. The previously stored bits are opposite. Above that stop the sum bits can differ. For the copy control, every expected bit agrees. A fault that persists across both settings is observable for every changing sum bit and every copy bit. A late edge can fail on just one setting. Interpreting that trial still requires its own before-and-after contrast and an independent clock record.

## Actual gate readout

Each layout performed 1,584 fresh transactions including arithmetic, bypass, inhibited controls and both initial carries. Every ordinary transaction has a stopped scan before and after the two firing edges. Each scan reads 27 addresses forward and backward. We then forced individual register outputs back to the preloaded values, repeated the scan, released the force and read again. The perturbation is a functional injection at the output of a storage element. The input signals and clock are simulated.

| Per layout, both lanes | First input | Its complement | Covered by the pair |
| --- | ---: | ---: | ---: |
| Arithmetic, 1,440 nominated positions | 732 | 708 | 1,440 |
| Bypass, same 1,440 positions | 680 | 760 | 1,440 |

The eight executions each used 5,760 injections and 793,152 stopped read bytes. Exactly 23,040 injections gave a visible contrast out of 46,080. All 6,345,216 stopped read bytes matched. The two inputs cost twice the commands of a single setting. The [raw files](records/readouts/) store coincident readbacks once, losslessly compressed with zlib. Each of the eight files of each kind has its own digest in a job manifest.

## Did the targets move?

The original six blocks compare Direct, Neural and Skip 8 in pairs and exchange their order. The additional pair changes the placement target for Direct and Skip 8. We froze the same **720 input and bit pairs** for all eight blocks. Each bit in that list was tested in both lanes and branches even if a particular implementation had a different maximum. On each assignment we independently ask which of its reported static timing paths are eligible given the operand words, launch polarity and strict side-input condition.

| Population | Lane and corner slots | No eligible path | Nominated | In frozen list | Outside list |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Six original blocks](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51978773395) | 7,128 | 243 | 6,885 | 6,885 | 0 |
| [Two newer placements](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51978731647) | 2,376 | 90 | 2,286 | 2,112 | 174 |

Multiple nominations can refer to one input and bit pair. The newer placements nominated 501 distinct pairs, 57 outside the old 720. At the fast corner in the new Direct-first block, family zero with a rising carry and ten low ones selects bits 7 and 5. Neither was in that input's original mask. The two rows had eligible setup estimates of 31.107306 and 30.646490 ns. The test selection changed even though the arithmetic contract did not. The omitted positions received no credit for fault detection in this experiment.

A separate four-edge probe recorded the original and changed port values after launch. On the original layouts, all 93,489 strict hits among 228,096 path comparisons were retained on each input. On the two new layouts, all 30,747 were retained among 76,032 comparisons per input. No paired direction or sampled side-stability classification changed. Individual logic values did change, including 1,000,408 of the 7,531,920 sampled values on the original six blocks under the second setting. Stable samples do not rule out intermediate changes. No arrival time or energy measurement follows.

## What happened when we tested every changing bit?

After counting the misses above, we [specified](all-bits.md) and [froze](https://github.com/nazeeh111/Silicon-Verdict/tree/77ac6e8d888d469f685a2a40b09efc549182d02a/bench/carrytile/complement) a second simulation. The 1,584 bus transactions stayed fixed on each layout. The simulator now forced each changing arithmetic bit and every active bypass bit, irrespective of any timing estimate. The additional work was entirely in the simulator.

| Layouts | Simulated injections | Visible changes | Old nominations now checked | Previously omitted |
| --- | ---: | ---: | ---: | ---: |
| [Original six](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51981699334) | 232,704 | 116,352 | 6,885 | 0 |
| [Two new placements](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51981638125) | 77,568 | 38,784 | 2,286 | 174 |

Each of the 155,136 pairs of injections produced a visible difference on exactly one input. Among the 174 earlier omissions, the first setting exposed 67 in arithmetic and 110 in bypass. The complement exposed the other 107 and 64 respectively. Each number counts nominations, so several rows may refer to the same register and input. The 333 views with no strict candidate still have none.

The [independent reader](full_report.py) checked all 34,877,952 read bytes, including the reverse scans and the releases. It projected the earlier 4,976,640 forced and released bytes from the larger experiment and matched them exactly. The expanded sweep costs 6.73 times as many injections. Its complete coverage is a follow-up on known omissions. The original transfer result remains 2,112 out of 2,286.

[Detailed totals](records/all-bits/results.json) · [Original six raw files](https://github.com/nazeeh111/Silicon-Verdict/tree/79284398c86c43b07d05ce83151a8b97e8913669/audit/carryline-reports) · [Transfer raw files](https://github.com/nazeeh111/Silicon-Verdict/tree/f2feac979a409e1f66387e9bbf385947ba86b0cc/audit/carryline-reports)

## Rehearse measurement without a board

Run the [402-event complementary capture](../measurement.md#test-complementary-preloads) to see which apparently correct reads have no contrast. The software checks the input order against frozen commands, reports each selected bit on both inputs and withholds ranks when a retained bit can look correct. The fixture uses artificial traces and keeps both the device and fabrication decisions on hold.

## Reproduction

The [six-block archive](https://github.com/nazeeh111/Silicon-Verdict/tree/6af364bdb2ad833abb53eed85eacf955c74875b7/audit/carryline-reports) and [transfer archive](https://github.com/nazeeh111/Silicon-Verdict/tree/e4747dcfc3995189ac23736a1061d60c09b9b832/audit/carryline-reports) are pinned to the [same simulator driver](https://github.com/nazeeh111/Silicon-Verdict/tree/7edc8387603ec518ddfd90dc2ecdee3c42782db6/bench/carrytile/complement). Use Python 3.12 or later in the repository root. The first five commands work offline. The last two check the raw archives in disposable Git object databases. The first online command also verifies the cell libraries and physical register names.

~~~sh
python3 -IB bench/carrytile/complement/check.py
python3 -Bu -m bench.carrytile.complement.archive
python3 -Bu -m bench.carrytile.complement.report
python3 -Bu -m unittest discover -s bench/carrytile/complement -t . -v
python3 -Bu -m bench.carrytile.complement.full_report
python3 -Bu -m scripts.temporary_replay complement-gates
python3 -Bu -m scripts.temporary_replay complement-sweep
~~~

For a fresh functional simulation use the `tile-complement-six` and `tile-complement-transfer` stages for the first test and `tile-all-six` and `tile-all-transfer` for the larger one in the [manual workflow](../../../.github/workflows/reproduce.yml). To export the programs and predictions without device I/O run `python3 -B -m bench.carrytile.complement.vectors --export build/complement-inputs` with a new destination. The .z files contain zlib streams. For the complete table run `python3 -c 'from pathlib import Path; import zlib; print(zlib.decompress(Path("bench/carrytile/complement/records/maxima.csv.z").read_bytes()).decode())'`.

All eight results are **functional gate simulations**. Keep physical testing on hold pending [the device and measurement checks](../../../docs/continuation.md).
