# A private write that the final scan cannot see

**A single planted address swap changed eight final bytes at selector 291 and zero at 355.** The assignments place Direct and Neural in different lanes in these two blocks. In the second assignment the affected words were replaced by a bypass value before they could be read. A stopped read before arming exposed the error. This is a fault introduced in a simulation adapter. It is no indication of a fabrication defect.

[Original panel](../) · [Registered follow-up](plan.md) · [Predictions before simulation](https://github.com/nazeeh111/Silicon-Verdict/commit/e0cb6782f7ca2a689a1a1d79790cc54d4f813c12) · [Three builds](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50682943791) · [Raw data](records/) · [Standalone checker](certify.py)

**For a new test schedule**, the [20-edit solution](../ordering/) covers these modeled write faults without additional reads. It changes which stored bytes the arithmetic operation consumes. Retain the fixed commands and the 192 added reads for a comparison on the original inputs.

## What to read

Keep the [48 trials per block](../challenge.py). After the status byte reads D0 and before sending C0, hold the clock low. Read the listed Q bytes in increasing address order. Keep the original guards and final scans. The precise schedule consists of the 192 rows with a nonempty `extra_read_trial` in [membership.csv](membership.csv). Trials, byte addresses and offsets start at zero. Only the command column is hexadecimal. The [counts](counts.json) distinguish a dropped intended write from an unwanted copy.

| Block | Destination decisions | Already visible | Extra reads needed | Read all Q before arming |
|---|---:|---:|---:|---:|
| Six small designs together | 384 | 384 | 0 | 2,304 |
| Repeated assignment at 291 | 1,024 | 928 | 96 | 1,536 |
| Reversed assignment at 355 | 1,024 | 928 | 96 | 1,536 |
| Total | 2,432 | 2,240 | **192** | 5,376 |

Of the 192 hidden changes, 187 add a copy and five drop an intended write. The minimum adds no launch, clock edge, input or reset. It uses one twenty-eighth as many pre-capture reads as the full check. The 23,808 final bytes and all three status guards per trial remain mandatory. No elapsed-time saving is inferred.

## Why 192 is exact for this test

The [registered model](plan.md) allows every private command to write its data byte to an arbitrary fixed subset of Q bytes in the same block. Each membership bit says whether destination byte \(d\) receives command \(c\). The correct map is the identity. There is a single private command after each broadcast. Thus its effect at \(d\) can be observed only if the private byte differs from the broadcast value there.

A captured word is held, translated by a known constant modulo \(2^{32}\), or replaced by bypass. Translation and hold are invertible. The final scan therefore recovers **every loaded byte** in an unmasked word, even if several bytes changed together. Bypass discards the entire word. Control reads carry no Q information. The [independent calculation](certify.py) reconstructs all 2,432 bits' opportunities using these facts. The [forward calculation](design.py) separately flips each membership and counts all changed final bytes including carry propagation.

For each of 192 bits, changing that bit alone produces the correct original transcript. No additional read except a pre-capture observation of that destination under the corresponding private command can tell the two maps apart. The 192 necessary observations are disjoint. This also bounds an adaptive test on the branch that sees no error. Conversely, each hidden bit has at least one trial with a different data byte. Reading the destination at its first such trial suffices. This identifies every membership even with simultaneous changes. Every one of the \(2^{192}\) maps consistent with the original healthy transcript gives a distinct supplemented transcript. We do not assign probabilities to these maps.

The minimum applies to the frozen commands and one-byte queries. Changing the test schedule, adding a checksum, probing internal nets, or using new operands changes the optimization. Both the read decoder and the other operations are assumed to work. This model cannot distinguish a common relabeling of read and write addresses, or certify intermittent, timing or analog faults.

## What the hardware description models returned

The [adapter](run.py) swaps commands 84 and 8A at the receiving port of each square when enabled. It operates after the carrier bus. The experiment records that port so a missing intervention cannot count as successful detection. It makes no edits to a routed macro. Each pass uses fresh resets.

| Pass per implementation | Trials | Recorded bytes | 291 errors before / after | 355 errors before / after |
|---|---:|---:|---:|---:|
| Planted swap, original final scan | 96 | 8,640 | — / 8 | — / 0 |
| Healthy, full | 384 | 30,720 | 0 / 0 | 0 / 0 |
| Healthy, minimum | 384 | 25,536 | 0 / 0 | 0 / 0 |
| Planted swap, full | 96 | 11,712 | 8 / 8 | 8 / 0 |
| Planted swap, minimum | 96 | 8,832 | 0 / 8 | 4 / 0 |

At 355 the first diagnostic disagreement came on trial 13. Byte 4 contained **43** instead of **233**. The compact check also caught the change at byte 10 on the same trial and at bytes 4 and 10 on trial 15. At 291 the original scan already detected this swap. The shorter schedule therefore relied on the final scan there. Counts describe bytes, including both final scans, rather than independent trials.

Each [capture](records/routed/captures.bin) concatenates the five rows in the table. Address order is 417, 481, 544, 608, 672, 736, 291 and 355. Planted passes use only the last two. A trial stores the received private command, D0 status, zero or more pre-reads, D1 and D4 status and two final scans of 27 or 43 bytes. Three builds yielded 256,320 bytes, with one common sequence of 85,440 bytes. These are three representations using the same Icarus version and shared stimulus.

## Reproduce and falsify

From the root, run the first command without third-party modules. It independently verifies the minimum, decodes the recordings, checks the placement of every queried byte and uses modular subtraction to recover loaded words. The remaining commands verify the archived job identities, logs, model-specific inputs, predictions and damage tests. The optional public comparison uses the GitHub CLI.

```sh
d=characterization/shuttle27/expanded/writes
x=characterization.shuttle27.expanded.writes
python3 -B "$d/certify.py" "$d"/records/*/captures.bin
python3 -B -m "$x.design"
python3 -B -m "$x.operations"
python3 -B -m "$x.archive"
python3 -B -m unittest -v "$x.test_writes"
python3 -B -m "$x.archive" --fetch
```

For a fresh simulation install the [pinned toolchain and templates](../#reproduce) and use a new work directory. The manual carrier workflow accepts `plan=writes`.

```sh
x=characterization.shuttle27.expanded.writes
for model in ideal cells routed; do
  out="build/tt560/new-writes/$model"
  python3 -Bu -m "$x.run" "$model" "$out" --fetch --native
  python3 -B -m "$x.archive" --compare "$model" "$out"
done
```

The [index](records/index.json) identifies the three Linux jobs. Each receipt lists ordered compiler arguments, selected input hashes, the compiled image hash and size, the two driver hashes, simulator command and outputs. A fresh image can differ by platform and paths. Its local hash is checked against the saved executable for that run. Public and local replays must match all captured bytes and logs. This binds the records to the reported builds without attesting to the integrity of a host. Programming, procurement and submission remain on hold.
