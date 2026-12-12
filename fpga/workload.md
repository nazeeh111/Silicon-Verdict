# Cross-check the 33 directed transitions

The [routed experiment](../characterization/routed.md) selected 33 distinct operand transitions for 96 output bits. Use those exact transitions to check what the FPGA controller sends, receives and stores before allocating any lab time. This is a functional test at the controller clock. The FPGA has different logic cells, wires and clock distribution. Its response time cannot validate a predicted ASIC delay.

## Replay

From the repository root run the following in a checkout with [OSS CAD Suite](README.md#rebuild) on PATH.

```sh
python3 fpga/workload.py --simulate --emit
python3 fpga/workload.py
python3 fpga/test_workload.py -v
git diff --exit-code -- fpga/transition-frames.jsonl
```

The first command decodes the existing configuration with IceStorm, builds two independent Icarus simulations using the UART bench, compares their serial transcripts and compares them byte for byte against the [record](transition-frames.jsonl). No programmer, board or vendor account is required. Use `--record` only to deliberately refresh the evidence after reviewing an intentional revision. The second command is a Python-only check. The [clean simulation run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48947591392) emitted the 33 request/reply pairs and the transcript SHA-256, `c68baddc995f86adbd6e38e973a038afae13371c1cbf4586800f592f77c6f3be`.

The frozen transition file binds the operand order and the primed and final lane oracles. Tag 0 through tag 32 each carry mode 0x10 and four operand bytes. The RTL monitor checks the core command sequence for all 16 readout passes. Each reply carries 15 arithmetic or control bytes and an edge count of 8. The independent integer checker requires 528 matching returned bytes per implementation, including 33 counts. No per-bit delays are simulated. The board returns the final value from each of 16 separate passes, so the 528 bytes do not describe simultaneous observations.

The test suite alters one input while preserving a valid arithmetic result and checksum, corrupts a response with a repaired checksum, reorders and removes records, swaps evidence types and modifies source digests. A private pseudo-terminal test feeds the captured simulator replies through the same host code as a laboratory run. Its temporary files are discarded. These controls verify the recorder and parser only.

## After board access and programming authorization

Follow [bring-up](README.md#bring-up-after-board-access) first. Substitute an explicit serial path and board identifier. Use a new, private file on every run.

```sh
python3 fpga/workload.py --port "$PORT" --device-id "$BOARD" --out build/board-directed.jsonl
python3 fpga/workload.py --check-board build/board-directed.jsonl
```

Stop on any discrepancy. Preserve the original bytes and identify the responsible layer before repeating. Record programming method, bitstream digest, reset history, board revision, power and temperature separately. The checker can reject inconsistent evidence and a different claimed image. It cannot authenticate a device or a serial log. A clean replay remains separate from physical ASIC measurements and the prospective die study.
