# One-clock serial rehearsal on iCEBreaker

The [IHP instrument](../../asic/offset/) launches and captures on consecutive edges. This controller tests whether those operations and the full readout can run on a single FPGA clock. A functional alias in [the core](../../asic/offset/top.v.in) connects the taps to the launch register. No physical delay is represented in this branch. None of the records here came from an FPGA board.

[Controller](session.v) · [Command compiler](../../firmware/offset.py) · [Linux tool run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50561781413) · [Verified workflow records](records/offset-board.json)

## Simulated images

| Assignment | Logic cells / 5,280 | Target | Route estimate | Readbacks |
|---|---:|---:|---:|---|
| [Primary](records/offsetwide/summary.json) | 940 | 12 MHz | 30.551 MHz | [Serial frames](records/offsetwide/frames.json) |
| [Exchange](records/offsetswapwide/summary.json) | 933 | 12 MHz | 29.216 MHz | [Serial frames](records/offsetswapwide/frames.json) |

These estimates are for the complete FPGA controller. They do not measure candidate performance. The mapped design has one clock domain. The [pin constraints](offset.pcf) address the iCEBreaker v1.0e, UP5K SG48. RX and button inputs each pass through two flip-flops. The builder checks that the first synchronizer output has only one user and every register clock comes from the oscillator. The two LEDs are active low. The red light reports a retained fault. Green means the receiver can accept another request.

Each assignment exercises 194 commands at the byte interface with all 16 masks, both polarities, arithmetic, bypass and suppressed-change trials. Eight controls check invalid packets, framing, timeout, overlap and reset. At the pins, a separate bench changes bit length and tests ten complete replies and five adverse conditions. The packed image must survive unpack and repack without a changed byte. A fresh Verilog description decoded from the packed configuration must reproduce all ten pin replies, including a frame after reset.

## Cross-host comparison

The same source and seed 17 also produced [two local macOS arm64 builds](mac/). The assigned cell counts matched at 940 and 933. The local clock estimates were 30.259 and 29.330 MHz respectively. **Both bitstreams differed.** The recorded responses matched exactly across systems, including all 194 byte-level sessions per assignment and all ten serial responses per decoded configuration. This is a comparison of the exercised behavior. It does not prove equivalence of all possible input histories, or allocate the image differences to any particular tool.

The [cross-host check](crosshost.py) reads both sets of artifacts, recomputes the response frames, checks the image digests and compares routing estimates at the same 12 MHz target. The Mac artifacts are local build products, without an independent hosted run receipt. The published Mac routing reports shorten 13 absolute Yosys source references per file to share-relative paths. Each summary retains the original hashes. No image, frame or timing value changed in this step.

## Frame contract

The modeled receiver uses 12 MHz, 104 clocks per bit, nominal 115,200 baud, 8 data bits, no parity, one stop bit and least significant bit first. The last byte of each packet is the remainder of the preceding bytes, high bit first, with generator `0x107`, zero initial remainder and zero final XOR. This detects some link errors. It cannot establish the origin of the response.

| Byte index | 7-byte request | 23-byte reply |
|---|---|---|
| 0 | A5 | 5A |
| 1 | E4 primary or E5 exchange | Same assignment |
| 2 | Sequence number | Same sequence |
| 3–5 | A, Q, settings | Echo of all three |
| 6 | CRC | Start of 16 register bytes in address order through byte 21 |
| 22 | — | CRC |

Each accepted frame resets the test core and writes the operands. The controller arms, launches, captures and holds for two additional clocks. The [register map](../../asic/offset/operator.md) specifies the byte order. The expected token is the sequence byte XOR C1 and the extra count is two. An invalid header, wrong assignment, damaged checksum, UART framing error, overlap or a stalled partial packet sets a retained fault. A reset is then needed. The host reader rejects changed words even after a checksum is recalculated. Preserve every response and reject duplicate or missing sequence numbers.

## Replay without a board

```sh
python3 -B -m fpga.offset.check
python3 -B -m fpga.offset.crosshost
python3 -B -m unittest fpga.offset.test_offset -v
python3 -B -m firmware.offset offsetwide --reply 5ae401cc020f0303030303030303ffffcdcc0f02c0b414
```

The last line verifies a known answer to `a5e401cc020f88`. The eight candidate bytes must each be 03. A genuine hardware trace would need independent capture and authorization. The included firmware performs no I/O.

For a fresh image, install [the pinned OSS CAD Suite](../../README.md#reproduce). Choose a new directory.

```sh
python3 -B -m fpga.offset.build --base build/new-offset
python3 -B -m fpga.offset.check --local build/new-offset/offset-reports
```

The second command compares the evidence and reports any host-specific image change separately. The Linux artifacts and their hashes are pinned. No image is approved for programming. Before a later physical trial, confirm the board revision, pin map, oscillator and I/O conditions, an independent operator, the exact bitstream and a sealed test plan. A successful FPGA run can only qualify the serial logic. Keep it out of ASIC timing and energy analysis.
