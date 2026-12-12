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

## Full serial sequence and tag rollover

The [extended transcript](extended-frames.jsonl) includes the [383 original pairs](../manufacturing/predictions/workload.json) followed by the four [additional single-bit trials](../characterization/exercise/supplement.json) in the published order. The first 33 request/reply pairs equal the separate directed transcript exactly. Count those only once. The 387-pair schedule is for checking the interface. It leaves the registered test frame unchanged.

```sh
python3 fpga/workload.py --extended
python3 fpga/workload.py --extended --simulate
python3 fpga/test_workload.py -v
```

The [RTL and decoded-image run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48963892117) agreed on all 387 requests, or 6,192 returned lane and monitor bytes per implementation. The 8-bit tag passes from 255 back to 0. A second cycle of tags cannot by itself detect replay. The negative tests exchange two valid equal-tag frames and remove 256 frames. The schedule checker catches both. Its stimulus commitment is the SHA-256 of four bytes per pair, in A0, B0, A1, B1 order. The transcript has SHA-256 `77d3e8c5c151d55e8b9c6cf86f4fef68b53b4baff5376c3e177b22f6c76714f2`.

The FPGA runs the original logic at its controller clock. A trial selected from another ASIC layout checks the corresponding operand transaction only. The FPGA cannot reproduce those other gate placements or isolate their critical paths.

## Compact diagnostic

The [minimum diagnostic](../characterization/exercise/README.md#a-separate-minimum-for-bring-up) uses eleven single-bit operand changes. It checks communication and arithmetic on a deliberate subset. It does not estimate delay or stand in for the full experiment. A [clean Linux replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48966518583) agreed for the RTL and decoded image on all eleven frames and the [published transcript](diagnostic-frames.jsonl), SHA-256 `127128270f4932ee2e6b7a1f7d9d56f8c089eb710c0981b736d83b085f07c549`. The stimulus digest is bound to the proof file. A truncated prefix from another valid run fails this check.

```sh
python3 fpga/workload.py --diagnostic
python3 fpga/workload.py --diagnostic --simulate --emit
```

Use the first command to verify the record without external tools. The second requires the same pinned toolchain as the directed simulation.

## After board access and programming authorization

Follow [bring-up](README.md#bring-up-after-board-access) first. Substitute an explicit serial path and board identifier. Use a new, private file on every run.

```sh
python3 fpga/workload.py --port "$PORT" --device-id "$BOARD" --out build/board-directed.jsonl
python3 fpga/workload.py --check-board build/board-directed.jsonl
```

For a different schedule, add `--diagnostic` or `--extended` to both commands and use a fresh file for each run. Stop on any discrepancy. Preserve the original bytes and identify the responsible layer before repeating. Record programming method, bitstream digest, reset history, board revision, power and temperature separately. The checker can reject inconsistent evidence and a different claimed image. It cannot authenticate a device or a serial log. A clean replay remains separate from physical ASIC measurements and the prospective die study.
