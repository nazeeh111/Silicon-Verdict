# Can a correct controller label hide a different bank?

**Yes. Both wrong-bank controls returned their stated controller labels.** The arithmetic first disagreed at response 136 in each case. Checking just the all-enabled test or the first three partial masks would have missed both substitutions.

[Protocol before pin simulation](plan.md) · [Full decision table](records/summary.json) · [Verified Linux run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50648911147) · [Original arithmetic challenge](../../../bench/fourway/identity/) · [FPGA bench](../operator.md)

The platform has two independently routed iCEBreaker configurations for a four-method arithmetic bank. Each method appears twice. This test reads the 16-byte snapshot after each command. For a control, we swap the underlying RTL bank and leave the controller, layout byte, packet sender, count witnesses and reset behavior unchanged. We generate no changed bitstream. For the two decoded cases, unpack the pre-existing image, repack and require a byte match, then use the logic decoded from that image for pin simulation. These are digital simulations. No hardware was programmed or measured.

## What came back

Each row contains 288 request and response pairs. Every scheduled pass uses 180 bank edges plus the fault controls. The three lengths in the preflight and the final two-edge exposure are reset and preloaded separately. The serial pins also ran the earlier idle activity and 17-edge reset alias tests.

| Presented controller | Implementation | Effective bank | First wrong response | Wrong lanes, summed over captures | Original data |
|---|---|---|---:|---:|---|
| C4 | RTL | Original | None | 0 | [Bytes](records/four-source/uart.bin) · [Receipt](records/four-source/run.json) |
| C4 | Decoded | Original | None | 0 | [Bytes](records/four-decoded/uart.bin) · [Receipt](records/four-decoded/run.json) |
| C4 | Wrong bank, RTL | Exchanged | 136 | 128 | [Bytes](records/four-crossed/uart.bin) · [Receipt](records/four-crossed/run.json) |
| C5 | RTL | Exchanged | None | 0 | [Bytes](records/exchange4-source/uart.bin) · [Receipt](records/exchange4-source/run.json) |
| C5 | Decoded | Exchanged | None | 0 | [Bytes](records/exchange4-decoded/uart.bin) · [Receipt](records/exchange4-decoded/run.json) |
| C5 | Wrong bank, RTL | Original | 136 | 128 | [Bytes](records/exchange4-crossed/uart.bin) · [Receipt](records/exchange4-crossed/run.json) |

Original and exchanged assignments interchange 0 with 1 and 2 with 3. In hexadecimal, masks F, 3, 3 and C select both members or neither member of each such pair. Mask 5 is the first to separate them. Four masks separate both pairs, each with four exposures. This gives 16 changed snapshots of eight arithmetic bytes each. The two controllers each produced the same serial data from the original RTL and its corresponding packed image.

The independent [reader](reader.py) checks sequence, CRC, operation, echo, phase, step stamp, reset behavior, pulse thermometer, all scan bytes and monitors. It **infers the bank from 64 payload bytes** on the last exposures of the eight partial masks alone. Removing all the other payloads in a reader test preserves the inference. The acceptance check still needs every response, including every control.

A coherent swapped bank gets a correct diagnosis and fails the declared assignment check. A correct assignment cannot establish which equivalent circuit is behind the same enable. The [separate formal example](../../../bench/fourway/identity/) proves that limitation.

## File format and limitations

Each 10,656-byte file concatenates 288 records, an eight-byte request and 29-byte reply in transmission order. Even zero-based records request ARM, odd records request SEAL. Bytes 12–27 of each reply (zero-based) are zero in ARM and a snapshot in SEAL. The [serial interface](../operator.md) checks two scans before sending one snapshot. We compare 72 such register states, 1,152 bytes per simulation, against each corresponding pair of predicted reads from the ASIC test. No duplication of a transmitted byte counts as independent evidence. The full six-file download is 63,936 bytes.

The [first replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50647007029) passed the pin checks but GitHub truncated each combined notice at 4,096 characters. Its six complete byte payloads agree as two controller-specific multisets. We use only the [second run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50648911147), with a compact receipt and two separately checked fragments per outcome, to attribute the records. The first local importer checked all six and wrote the archive, then failed while removing an empty staging directory. The new importer validates in memory and writes only to a fresh destination. A second save is refused.

## Reproduce

Use Python 3.12 or newer from the repository root. The first two commands require only the standard library. The third optionally checks the pinned job annotations with GitHub CLI while they remain available.

~~~sh
python3 -B -m fpga.stopped.challenge.evidence
python3 -B -m unittest -v fpga.stopped.challenge.test_reader fpga.stopped.challenge.test_linux
python3 -B -m fpga.stopped.challenge.linux --fetch
~~~

For a fresh digital replay install the [pinned OSS CAD Suite](../../../scripts/ci-toolchain.sh). Choose a fresh output directory. This exercise makes no serial-port connections.

~~~sh
work=build/pin-challenge
for mode in four exchange4; do
  for kind in source crossed decoded; do
    name="$mode-$kind"
    python3 -Bu -m fpga.stopped.challenge.run "$name" "$work/$name"
    python3 -B -m fpga.stopped.challenge.evidence --one "$name" "$work/$name"
  done
done
python3 -B -m fpga.stopped.challenge.evidence --compare "$work"
~~~

For a separate event scheduler, run the following with Verilator, a C++ compiler and a temporary directory whose path contains no spaces. The checker compares exactly the same pin responses and controls. Verilator's two-state handling cannot replace four-state checks for unknown values.

~~~sh
for mode in four exchange4; do
  python3 -B -m fpga.stopped.challenge.second "$mode" "$work/$mode-verilator" --from-netlist "$work/$mode-decoded/post.v"
done
~~~
