# How eight answers can agree and still be wrong

A shared control can prevent every arithmetic lane from updating. We saw this in two decoded iCE40 UP5K configurations. **Checking agreement alone missed every such error. Checking the operand and its complement caught them all in this experiment.** This is an exact result for a specified digital change to the logic. It does not estimate how often a manufactured device fails.

[Interactive logic explorer](https://nazeeh111.github.io/Silicon-Verdict/shared/) · [Question fixed before inversions](shared-plan.md) · [Separate echo prediction](echo-plan.md) · [Recorded outputs](inversions/) · [Selection](inversions/selection.json) · [Pin prediction](wire-plan.md) · [Serial recordings](serial/)

**Two simultaneous inversions can defeat both echoes.** The [transfer test](pairs/wire.md) found 3,718 cases with eight unanimous wrong bytes, passing status checks and correct echoes. The strict arithmetic check rejected all of them. [Read the study](../../../output/pdf/shared-logic.pdf) · [Source and verification](../../../paper/sites/) · [Try the counterexamples](https://nazeeh111.github.io/Silicon-Verdict/two-faults/).

## Experiment

For each of 65,536 pairs of operand A and old byte Q, evaluate one all-enabled capture from equal preloads. A correct lane writes the low eight bits of 21 A + 25 Q. Flip one lookup table or carry output at a time during that capture. The perturbation applies to **all** uses of that output, including control paths. Include every primitive whose output can reach the data pins of at least two different arithmetic bytes. This gives 34 lookup tables and seven carry outputs in each image. There are 41 interventions per image. The healthy circuit and one isolated final data output serve as controls outside that count.

The [packed evaluator](intervene.py) uses unsigned truth tables. An independent [Verilator test](sequential.py) enumerates the [same stimuli](capture.cc) through the clocked Verilog, with extra simulation ports for the preload and inversion. It scans the source separately to locate shared outputs. Both readers use the same frozen images, bit assignment and controller interpretation. Their agreement cannot validate those common inputs. The two configurations were not randomly sampled and have overlapping logic. Do not combine their counts into failure rates.

| Simulated outcome | Original | Exchange |
|---|---:|---:|
| Gate and input pairs | 2,686,976 | 2,686,976 |
| Interventions that fail on every input | 26 | 26 |
| Interventions that fail only sometimes | 15 | 15 |
| All eight wrong, possibly different | 523,776 | 523,520 |
| All eight equal and wrong | 130,560 | 195,840 |
| Interventions producing those unanimous errors | 2 | 3 |
| Unanimous errors missed by the direct echo alone | 510 | 765 |
| Unanimous errors missed by both echoes | 0 | 0 |

The five interventions with unanimous errors return ten copies of Q over the entire domain. Their outputs reach enables as well as data. For any one Q, the equation 21 A + 25 Q = Q modulo 256 has exactly one solution A because 21 is odd. Thus 65,280 of the 65,536 inputs expose a stale arithmetic answer. A stale echo can agree with A or its eight-bit complement, never both. This explains the two predictions about agreement and echoes. It does not imply that the two controls will detect an arbitrary logic fault.

## One input to detect and three to distinguish

Use the eight arithmetic bytes in address order 6 through 13. A scenario is the fault-free image or a single intervention held fixed over the chosen challenges. Compare the outputs across all inputs before treating two scenarios as distinguishable. This leaves **33 groups in the original image and 31 in the exchange**, including the healthy group. Some interventions are indistinguishable even with every possible input. The image is known. An input set has to work within both configurations.

| Objective | Minimum | Inputs with Q = 0 | Greedy | Consecutive inputs starting at zero |
|---|---:|---|---|---:|
| Detect any shared inversion against the healthy case | 1 | 6 | 6 | 7 |
| Distinguish all separable groups | 3 | 19, 30, 47 | 27, 29, 44 | 29 |

There are 6,592 choices of a single input for detection. A single input cannot identify every group. Greedy maximizes newly separated **group pairs** across both images, breaking ties by A + 256 Q. It also reached the optimum for both joint problems. No gain over that baseline is claimed. The predictions that at least two inputs would be needed for diagnosis and at most four would suffice were both borne out.

For the lower bound, examine just three pairs in the original [scenario table](inversions/four.json). Scenario 0 means healthy. The following are the complete separation conditions over all inputs. Each row uses the remainder of A on division by the listed period and is independent of Q.

| Pair | Period | Separating remainders | Input pairs | Chosen A |
|---|---:|---|---:|---:|
| 7 and 39 | 64 | 28–31, 52–55 | 8,192 | 30 |
| 1 and 2 | 32 | 4, 5, 14–17, 26, 27 | 16,384 | 47 |
| 0 and 1 | 32 | 6, 7, 12, 13, 18, 19, 24, 25 | 16,384 | 19 |

The three sets are disjoint even after lifting the last two rows to period 64. Distinguishing these three pairs alone requires at least three inputs. The saved answers to the chosen three inputs separate all 993 group pairs across the two images. The [independent reader](crosscheck.py) checks all comparisons directly on restored columns. It does not import the optimizer or either circuit evaluator.

## Testing the serial interface

Before the [full-controller run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50662078523), we [froze the ten expected bytes](https://github.com/nazeeh111/Silicon-Verdict/commit/4a0c51bb2a7f8693d11a92c5eab0e5cf19c0dc92) for each of four challenges and each of 43 scenarios per configuration. This simulation starts at power-on, uses normal serial resets, preloads and reads, and changes a single output only during a capture. It uses no internal state-loading ports. Each fresh process performs four transactions, 16 commands and 32 serial exchanges, for 1,184 bytes. We recovered the complete 101,824 bytes from the public run and checked the requests, protected replies and all 344 projections. Every ten-byte prediction matched. These are the same designs tested through a new interface.

The existing measurement driver rejected all 20 unanimous arithmetic errors among the 328 shared-intervention captures. Byte 15 was 0xA9 in eight cases and 0xA8 in twelve, instead of 0xA1. The unexpected-command flag was always set. The low count was correct in only eight. Of the other 308 captures, 297 had arithmetic mismatches and eleven happened to be correct. These mismatches are diagnostic data. None is a measured speed limit.

In a follow-up comparison of the three diagnosis captures, including status with the arithmetic results separated one more group per image, giving 34 and 32. Reading all 16 bytes gave the same counts for those captures. We make no claim of optimality for this larger observation space. A failed guard always disqualifies a performance measurement. Use a complete arithmetic reference, retain transport evidence and abstain on unknown or unstable patterns.

## Reproduction

From the repository root, with Python 3.12 or later, the following commands work offline.

```sh
python3 -B -m fpga.stopped.sites.storage
python3 -B fpga/stopped/sites/crosscheck.py
python3 -B -m fpga.stopped.sites.responses
python3 -B -m fpga.stopped.sites.comparison
python3 -B -m unittest fpga.stopped.sites.test_shared fpga.stopped.sites.test_responses
```

The archived bytes come from Verilator. Each of the 44 unique columns contains 65,536 bytes in A + 256 Q order. Each scenario selects ten columns, including the two echoes. Scenario 42 is the isolated control. To extract every simulated response, independently recompute the circuit, compare a fresh serial run and check Linux provenance, use an empty working directory and the [pinned tools](../../../scripts/ci-toolchain.sh). Only the final check uses GitHub.

```sh
set -eu
d=$(mktemp -d)
python3 -B -m fpga.stopped.sites.storage --extract "$d/raw"
python3 -B -m fpga.stopped.sites.storage --evaluate
for m in four exchange4
do
  python3 -B -m fpga.stopped.sites.sequential "$m" "$d/logic/$m"
  python3 -B -m fpga.stopped.sites.transport "$m" "$d/wire/$m"
  python3 -B -m fpga.stopped.sites.comparison --run "$m" "$d/control"
done
python3 -B -m fpga.stopped.sites.storage --compare "$d/logic"
python3 -B -m fpga.stopped.sites.responses --compare "$d/wire"
python3 -B -m fpga.stopped.sites.comparison --compare "$d/control"
python3 -B -m fpga.stopped.sites.responses --fetch
```

Keep the instrumented circuits in simulation. Do not use these changes to program a device or authorize manufacturing.
