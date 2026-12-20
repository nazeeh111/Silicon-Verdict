# From a static path to a switching test

**The slow clock helped the modeled interval. It did not make the selected arithmetic paths jointly testable.** In none of the 18 layout, corner and polarity combinations did a common input produce all the stated transitions on every bit-7 path at once. This is a result about particular static paths and their settled endpoints. A glitch or a different active path could still affect capture.

[Registered questions](excitation.md) · [Workflow](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50561013579) · [Per-path table](records/support.csv) · [Joint decisions and calibration](records/support.json) · [Raw record identities](records/support/feedback-offset-support.json) · [FPGA rehearsal](../../fpga/offset/)

## Which path could the input drive?

For each of the three delivered panels, hold all lanes enabled with Q broadcast. Enumerate all 256 choices of Q and the 128 possible upper bits of A for each direction. For each path retain only the 32,768 transitions of its direction. The 1×2 panels are the matched pair. The extra 1×1 result uses the surviving primary only. Keep all 16 reference bits and 64 arithmetic endpoints in each view.

| Requirement on the timing report's chosen path | Arithmetic cases with a witness | Bypass cases with a witness |
|---|---:|---:|
| The destination bit changes | 1,152 / 1,152 | 1,152 / 1,152 |
| Every pin changes in the specified direction between settled states | 502 / 1,152 | 1,152 / 1,152 |
| All off-path inputs are also certified stable | 440 / 1,152 | 990 / 1,152 |
| At least one of the 32 reference draws passes the last test | 401 / 1,152 | 834 / 1,152 |
| The planned 204 ↔ 205 example at Q = 2 passes it | 64 / 1,152 | 438 / 1,152 |

Each denominator is 3 layouts × 3 corners × 2 signs × 8 registers × 8 bits. These are repeated, correlated path cases. The logic checker represents the entire input population with bit sets. It validates every settled byte against an independent integer calculation. A separate count follows because multiplying Q by 25 permutes the bytes. For output bit j and period `p = 2^(j+1)`, let `k = 21 mod p`. The low-bit input change adds or subtracts 21. Exactly `65,536 × min(k, p − k) / p` inputs per direction cross one of the two bit boundaries.

At each internal gate the stronger rule requires a single switching input. A stable controlling input can force a gate output to stay put despite changes elsewhere. Reconvergent logic can leave the rule inconclusive. It would be wrong to translate 712 missing certificates into 712 physical failures. The control byte, token, old reference state and held sample mode are assumptions fixed in the [protocol](excitation.md). A real waveform must establish that controls settle before the delayed event.

The simultaneously supported bit-7 **bypass** sets were nonempty on all 18 views. In the wide primary they contained 328 inputs per direction and corner. The wide exchange had 312. The same operation performed independently on the arithmetic branches gave zero in all 18 cases. The registered prediction therefore holds for bit 7. The broader interpretation that every bypass endpoint would have a witness is false. At the worst reported endpoints, including ties for each method, no shared input meets the arithmetic path criterion in any view.

## The calibration word can be out of order

For each tap we used the timing file shipped in the corresponding layout, including launch, cell, interconnect, setup, uncertainty and both clock paths. Retain the minimum and maximum of each library arc's listed triplets for the reported polarity. A timing interval is not a statistical confidence interval. Subtract adjacent thresholds in physical order. Negative means that the later stage has an earlier modeled threshold.

| Stage 113 minus stage 112 in wide primary, ps | Separate envelopes | Matching common terms |
|---|---:|---:|
| Fast rise | [−303, +11] | [−186, −106] |
| Fast fall | [−302, −56] | [−230, −128] |
| Typical rise | [−425, −47] | [−291, −181] |
| Typical fall | [−446, −128] | [−360, −214] |
| Slow rise | [−651, −143] | [−485, −309] |
| Slow fall | [−670, −218] | [−556, −332] |

**The original six-for-six prediction is unresolved under separate bounds.** Five of six lie strictly below zero. A secondary model treats the same instance, pin and edge on a shared physical path as one delay variable on the same event. Combining its signed coefficients before bounding the difference resolves the sixth. For the 270 adjacent comparisons overall, the separate bounds agree with the static sign 263 times, with seven overlaps. The shared calculation agrees 267 times with three overlaps. Neither calculation gives a strict opposite sign. Do not cancel unrelated time entries or assume the same perturbation in separate laboratory trials.

This is a reason to preserve the full tap pattern. Stage 112 also feeds the arithmetic branch. The arrival at the input of a tap flip-flop need not be ordered like the arrival at consecutive outputs of the line. Do not use the number of ones as a physical clock reading without an independent calibration.

## Replay

The first two commands use checked-in evidence. The others fetch public data and rebuild every report in a new directory with the process library. See [the static study](README.md) for the build and archive checks.

```sh
python3 -B -m asic.offset.support
python3 -B -m unittest -v asic.offset.test_excite asic.offset.test_support
python3 -B -m asic.offset.support --fetch
python3 -B -m asic.offset.excite --fetch --out build/offset-replay
```

The nine generated JSON files were identical in the macOS and Linux runs. Compare your copies to `asic/offset/records/support/*-support.json`. A separate implementation can test the counts in `support.csv` without any PDK. No available device data were used.
