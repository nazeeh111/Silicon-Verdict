# Locating the 64 arithmetic storage bits

**Four transactions identify the storage sites in 19 bank edges on each of two decoded FPGA images.** This is a stopped-clock digital simulation. The test records the 144 bank registers internally after every sealed command. A board operator sees only the pin exchange. The extra probe cannot be obtained by reading the 16 output bytes.

[Initial question](plan.md) · [Counting proof and commands](solution.md) · [Signals on both images](records/) · [Separate input probe](extension.md) · [Complete transition results](results/) · [When eight outputs agree on a wrong result](shared.md)

## Why these inputs matter

Each image has two copies of each of four methods for computing `(21 A + 25 Q) mod 256`. Changing the capture mask can separate different enable groups. It cannot separate two equal copies with the same enable if they receive identical initial states. A private preload writes a byte to just one copy. The first three captures split the untouched copies. One final transaction, with zero capture pulses, separates their bit positions. The last pair of serial messages is still required.

| Series | Transactions | Sealed commands | Bank edges | Arithmetic bits with unique histories |
|---|---:|---:|---:|---:|
| Fixed program | 4 | 20 | 19 | 64 |
| Same inputs without the overrides | 4 | 16 | 15 | 0 |
| Existing masked pin test | 36 | 144 | 180 | 0 |
| Existing functional corpus | 52 | 223 | 263 | 44 |

These are predictions from logical histories. The new program also ran against each image. The other tests have different objectives and the edge counts exclude transport. The reference test begins at power-on, compares 40 request and reply pairs totaling 1,480 bytes per image, and performs separate idle-fault and reset checks. The register stream is 20 samples × 18 bytes. Within each sample the first site in increasing (x, y, slot) order occupies the least significant bit of the first byte. Every arithmetic history is unique among all 144 sampled bits. The sites are [listed by address and bit](records/four/sites.json) for the original image and [again](records/exchange4/sites.json) for the exchange.

A second simulator recorded the [original, removal and weaker programs](alternatives/) on both images. In all six runs the measurements at the originally assigned 64 locations matched the expected histories exactly. The weaker program separates all arithmetic bits from each other in 18 edges but only 40 from all 144 state bits. Removing the third capture from the original program leaves 32 unambiguous locations.

The [lower bound](solution.md) requires equality of the logical and decoded update rules under the stipulated commands. In particular, the input echo at address 0 provides a fifth bit competing for four codes. It suffices to exhibit one such competing register. The [functional check of the echoes](echo-plan.md) witnesses this separately. It does not help assign any arithmetic bit. The same 19-edge optimum holds if every settled post-edge value is added. Two capture edges still create at most two varying observations. In contrast, if arithmetic bits have to differ only from each other, [18 suffice](solution.md#where-the-bound-changes). We have no optimum for serial time or for labeling with structural information.

## Check an update independently of the four inputs

The [first job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50654539196) recorded only the sealed state and wire history. The [second](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50655832229) added a passive sample of the registered controller inputs at each ARM acknowledgment. Both jobs unpacked and repacked the original images and decoded their logic. The local copies of the decoded files have exactly the hashes reported on Linux. After allowing for the added probe lines and the source line number of the finish statement, every original log line matches. Archive readers check the repository, jobs, byte counts, hashes and receipts when fetching. Keeping the samples here allows replay after the jobs expire.

Each arithmetic operation is tested at an **assumed active command boundary**. Use the operand and six low command bits identified by their histories, hold the identified active bit high, and keep the six constantly low inputs together at zero. The upper two command bits and four address bits are indistinguishable in this probe. Their equal values agree with the [controller](../session.v) while armed. The other token signal does not feed an arithmetic update. The association is conditional on that interpretation. There is no general proof here that arbitrary serial sequences produce these values on a device.

For reset, the 15 addressed writes, broadcast, all 16 capture masks and the counter arm, test every combination of one incoming byte and one old byte in every lane. For reset and counter arm, we even allow nonzero operands that the serial interface would reject. One packed bit vector holds the 65,536 answers for a single output bit. No other bank register feeds a byte's data, enable or reset. The byte-by-byte support check is essential to this enumeration. The total is **35,651,584** conditional byte updates over both images. The two echoes are checked separately and excluded from this count.

| Image | Data LUTs | Data carries | Distinct data positions | Shared LUTs | Shared carries | Shared positions |
|---|---:|---:|---:|---:|---:|---:|
| Original | 362 | 61 | 365 | 34 | 7 | 37 |
| Exchange | 358 | 61 | 358 | 34 | 7 | 34 |

A data primitive is upstream of an arithmetic D pin before a register boundary. A shared one reaches at least two distinct bytes. A LUT and a carry primitive can occupy the same physical position. Count each (type, x, y, slot) once for the primitive totals and each (x, y, slot) once for the position totals. Structural depth counts primitive stages, with a wire alias costing zero. The graph also records enable and reset paths separately. Sharing alone does not establish timing, energy, or simultaneous errors. Those are separate questions. See the [predeclared intervention](shared-plan.md).

## Separate symbolic check

Both [Linux proofs](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50658015992) and both local Yosys runs found no counterexample at the conditional command boundary. Flipping the data input of bit zero at address 6 made a broadcast of 1 from zero state write 0 there. All seven other lanes correctly stored 1. The first attempted local control, which permanently disabled that bit, let the optimizer remove its driver. The structural check rejected the circuit before SAT. The retained control preserves the wire and inverts the D signal. [Raw local logs](solver/) include both proof outcomes for each image. The verifier regenerates the monitors and checks the outcome and the exact negative-control witness. Only a fresh solver invocation repeats the proof.

## Replay

Run at the repository root using Python 3.12 or later. No board, developer account or network is required for the first six commands.

```sh
python3 -B -m fpga.stopped.sites.check
python3 -B -m fpga.stopped.sites.archive
python3 -B -m fpga.stopped.sites.audit
python3 -B -m fpga.stopped.sites.solver
python3 -B -m fpga.stopped.sites.comparison --logical
python3 -B -m unittest fpga.stopped.sites.test_sites fpga.stopped.sites.test_control fpga.stopped.sites.test_archive fpga.stopped.sites.test_review
python3 -B -m fpga.stopped.sites.audit --graph exchange4 > graph.json
python3 -B -m fpga.stopped.sites.archive --fetch
python3 -B -m fpga.stopped.sites.solver --fetch
```

The last two commands use the GitHub CLI to cross-check the public records. For a fresh decode and simulation use the [pinned Linux toolchain](../../../scripts/ci-toolchain.sh) on PATH. Use a fresh working directory. The Yosys command independently checks the next stored word from the sequential Verilog. Removing all power-on assignments allows arbitrary independent old bytes. One deliberately inverted data input must produce a counterexample. The two sequential frames model a single simultaneous update, with only the BURST register results tested in the second frame. This says nothing about clock crossings or achievable operating frequency.

```sh
set -eu
d=$(mktemp -d)
for m in four exchange4
do
  python3 -B -m fpga.stopped.sites.simulate "$m" "$d/bank/$m"
  python3 -B -m fpga.stopped.sites.simulate "$m" "$d/active/$m" --controller
  python3 -B -m fpga.stopped.sites.proof "$m" "$d/sat/$m"
done
python3 -B -m fpga.stopped.sites.check --compare "$d/bank"
python3 -B -m fpga.stopped.sites.archive --compare "$d/active"
python3 -B -m fpga.stopped.sites.solver --compare "$d/sat"
```

The image hashes pin the input to the logic reader. Decoding a packed image does not demonstrate that a programmed device implements the same transition or that a particular source expression survived synthesis. Programming, laboratory validation and release for fabrication remain on hold.
