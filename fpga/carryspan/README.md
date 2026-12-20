# A serial rehearsal for the 32-bit carry experiment

**FPGA simulation only.** The two UP5K images implement a functional alias of the [four-lane carry instrument](../../asic/carryspan/). A single 12 MHz clock controls all state. The delay stages are wires in this version. Its 16 tap bits check readout and contain no information about ASIC delays. Nothing here establishes that a board was present or programmed.

[Linux build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50599404244) · [immutable records](https://github.com/nazeeh111/Silicon-Verdict/tree/886cbdb496c9873d0cb33f2d04e59dd72629f05c/audit/offset-reports) · [controller](session.v) · [frame reader](../../firmware/carryspan.py) · [operator script](acquire.py)

| Layout and image | Logic cells of 5,280 | Mapped registers | nextpnr estimate | Session / pin replies |
|---|---:|---:|---:|---:|
| [Primary](records/carryspan/controller.bin) | 1,526 | 492 | 15.168 MHz | 544 / 10 |
| [Exchanged](records/carryflipspan/controller.bin) | 1,536 | 492 | 15.038 MHz | 544 / 10 |

These values describe the controller, including UART, packet buffer, lanes and register interface. The two routings use seed 17 and the same [six pins](../offset/offset.pcf) for iCEBreaker v1.0e, UP5K SG48. One clock constraint and a check of the two pad synchronizers do not establish board margin. A separate lab must verify the board revision, routing, power, clock and reset behavior before running anything.

## Try the readout without equipment

From the repository root, the demo reads **actual simulator replies** from the unpacked bitstream. The independent reader reconstructs the expected answers from arithmetic, verifies all register bytes, and rejects a changed reply even when its checksum is recalculated.

```sh
python3 -B -m fpga.carryspan.acquire demo carryspan
python3 -B -m fpga.carryspan.check
python3 -B -m unittest -v fpga.carryspan.test_frames fpga.carryspan.test_acquire
python3 -B -m firmware.carryspan carryspan --reply 5ae66c0000000000ffffff7fffffff7fffffff7fffffff7f000f0000008000000080000000800000008000000000a50fffffad02d40e
```

The last command checks the [operator example](../../asic/carryspan/interface.md). Each initial Q is 7FFFFFFF. Adding a rising carry with A zero produces 80000000 in every lane. Compare the examples at sequence 256 and 400 in the demo. They start with FFFFFFFF and 7FFFFFFF respectively and exercise the opposite directions of bit 31. Settings select a method regardless of its position in the byte stream.

To repeat the build with the pinned [OSS CAD Suite](../../scripts/ci-toolchain.sh) on the path, use an absent build directory. The shared collector directory retains its historical name.

```sh
python3 -B -m fpga.carryspan.build --base build/replay-span
python3 -B -m fpga.carryspan.check --local build/replay-span/offset-reports
python3 -B -m fpga.carryspan.check --fetch
```

The build lints the RTL, plays 104 operand pairs at both carry polarities in arithmetic and bypass, then tests 128 combinations of private Q writes, masks, tags, held carries and bypass. It injects nine session faults or resets. At the pins it transmits nine selected requests at 102, 104 and 106 clock cycles per bit, checks malformed traffic and repeats a request after reset. Repacking must reproduce every bitstream byte. Decoding the routed image to Verilog and rerunning the pin test must reproduce all ten RTL replies. This is a functional check. It does not time the serial line or qualify oscillator tolerance.

## Signed schedule replay

The same frozen bitstreams were decoded again and driven with every request from the 32-bit [signed test schedules](../../asic/carryspan/signed.md). The [primary run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50609219688) returned 164 scheduled replies, and the [exchanged run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50609238102) returned 126. Each also repeated one command after reset and exercised five control cases. Every byte matched the ASIC register oracle. The UART prototype uses individual lane writes even when all words are identical. It cannot measure the speed of an ASIC broadcast.

Run `python3 -B -m fpga.carryspan.read_signed` for the saved transcripts or add `--fetch` for the GitHub archives. To regenerate one trace from the exact stored image, use `python3 -B -m fpga.carryspan.signed carryspan --out build/signed-pins` with a fresh working directory. The [pin test](pins_tb.sv) runs against decoded Verilog. No physical UART or board supplies these results.

## Packet and status

Use 115200 baud, eight data bits, no parity and one stop bit. Each word is little-endian. Send one 27-byte request, then wait for a complete 54-byte response. Byte positions below are zero based.

| Position | Request | Response |
|---|---|---|
| 0 | A5 | 5A |
| 1 | E6 primary or E7 exchange | Same layout |
| 2–3 | Sequence number | Echo |
| 4–7 | Shared A | Echo |
| 8–23 | Four private Q words in lane order | Echo |
| 24 | Initial carry in bit zero, other bits zero | Echo |
| 25 | Mask and settings | Echo |
| 26 | Checksum | First register |
| 26–52 | — | All 27 registers, address 00 through 1A |
| 53 | — | Checksum |

Both checksums are CRC-8 with polynomial 07, no reflection, zero initial and final XOR, covering all preceding bytes. After each accepted packet the controller clears the core, loads all words, writes carry and settings, then holds C1 for four edges. The token is the low sequence byte XOR C1. The extra count must be 02 and the status D4. A bad header, wrong layout, invalid carry field, framing error, bad checksum, overlapping request or stalled partial frame latches a fault. The red LED indicates fault and green indicates ready. Stop on the first error. Preserve the raw file, reset the controller and use a new run identifier.

## When a board becomes available

1. Identify a board and the exact image. Use the Linux image above for the manifest below. Verify its SHA-256 against [the reader](check.py) and record the actual programming report. Never infer the programmed image from a response alone.
2. Generate a fresh plan with a pseudonym. Publish the exact plan, its printed SHA-256, image hash, planned conditions and acceptance criteria in a dated GitHub commit **before testing**. Preserve the commit URL. The reader checks the checksum but cannot prove when a file was published.
3. After equipment access and local setup are confirmed, select the actual UART explicitly. Substitute the independently recorded plan hash and port below. The only command that opens a device is `capture`. It neither programs a board nor orders anything.
4. Keep every attempted raw file and any device and setup records, including failures. The checker rejects a partial run, surplus replies, reordered frames and changed content. POSIX pseudo-terminal tests have a separate loopback label. Captured bytes remain operator declarations until independently corroborated.

```sh
python3 -B -m fpga.carryspan.acquire plan carryspan --board labA01 plan.json
# Publish and independently record the plan digest before the next step.
python3 -B -m fpga.carryspan.acquire capture plan.json --sha256 "$PLAN_SHA" run01.jsonl --port "$SERIAL_PORT"
python3 -B -m fpga.carryspan.acquire replay plan.json --sha256 "$PLAN_SHA" run01.jsonl
```

The two layouts require separate plans and runs. Timing, failure thresholds, energy and silicon ranking require independent instruments and a different freeze. A successful protocol session cannot supply them.
