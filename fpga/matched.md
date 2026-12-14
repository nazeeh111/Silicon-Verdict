# The same six programs in two positions

**These are iCEBreaker UP5K builds and digital simulations. No FPGA has been tested.** Each of the [two chip designs](../asic/deployment/plan.md) has four physical lane assignments per arithmetic comparison. The [FPGA harness](matched.py) runs the same source with a serial bridge and a continuous 12 MHz clock. Both assignments must return the same values. Only a test of the actual layout can address differences in silicon timing.

[Bridge](snapshot.v) · [Firmware](../firmware/matched.py) · [Independent host](matched_audit.py) · [Issue for replications](https://github.com/nazeeh111/Silicon-Verdict/issues/1) · [Linux build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49279546194)

| Assignment | Host | Logic cells / 5,280 | nextpnr MHz | IceTime MHz | Packed image |
|---|---|---:|---:|---:|---|
| Base | [Linux x64](matched-evidence/linux-x64/base/summary.json) | 1,626 | 21.215 | 20.91 | [Binary](matched-evidence/linux-x64/base/silicon-verdict-matched-base.bin) |
| Exchange | [Linux x64](matched-evidence/linux-x64/exchange/summary.json) | 1,636 | 21.492 | 21.16 | [Binary](matched-evidence/linux-x64/exchange/silicon-verdict-matched-exchange.bin) |
| Base | [macOS arm64](matched-evidence/darwin-arm64/base/summary.json) | 1,626 | 22.031 | 21.82 | [Binary](matched-evidence/darwin-arm64/base/silicon-verdict-matched-base.bin) |
| Exchange | [macOS arm64](matched-evidence/darwin-arm64/exchange/summary.json) | 1,636 | 22.167 | 21.28 | [Binary](matched-evidence/darwin-arm64/exchange/silicon-verdict-matched-exchange.bin) |

These frequency estimates cover the whole FPGA implementation. Each build repacks its decoded bitstream, compares 43 request and reply pairs in RTL and decoded simulation, and checks six invalid requests. A separate forced scan mismatch tests the error flag. The first 28 requests use seven input pairs and zero through three updates. The remaining 15 change one initial byte before two updates. Each transaction runs a 38-cycle command and read sequence. The bridge captures status first, then compares two scans under a running clock.

## Follow one capture

The first byte is the command marker. The next two are the tag and mode. Here the request specifies two updates with A = 205 and a preload of 2. The other operand bytes repeat that pair. Each packet ends with its own CRC-8. The [eleventh transaction](matched-evidence/linux-x64/base/frames.jsonl#L11) in the Linux simulation is

```text
D3 0A 42 CD 02 CD 02 E3
5C 0A 42 CD 02 CD 02  CD 02  6C 6C 6C 6C  C0 C0 C0 C0  AE AE AE AE  02 A3  80
```

The twelve arithmetic lanes apply Q ← (xA + yQ) mod 256. The three coefficient pairs (39,45), (37,45) and (53,59) produce 108, 192 and 174 twice per method. The other four bytes are the A echo, two exclusive-or references and the edge monitor. The checker uses a closed form independent of the iterative firmware.

## Reproduce

The first two commands need only Python 3.12 or later. The last two rebuild and inspect the images with OSS CAD Suite 2026-10-25. Use a clean output path. No command here programs a board.

```sh
python3 fpga/matched_audit.py
python3 fpga/test_matched.py -v
python3 fpga/matched.py all
python3 fpga/matched.py all --verify build/fpga-matched
```

For a separately authorized lab run, confirm the specific image digest and board wiring before using the [board procedure](snapshot.md). Pick the host and assignment of the image actually loaded. At 115200 baud, 8N1, keep reception active during the request. Supply a new file and a public device pseudonym. The host logs each raw reply before evaluating it.

```sh
python3 fpga/matched_audit.py --host linux-x64 --panel base --port "$PORT" --device "$PSEUDONYM" --output build/board-01.jsonl
python3 fpga/matched_audit.py --host linux-x64 --panel base --replay build/board-01.jsonl
```

A replay verifies a declaration and its arithmetic. It cannot authenticate the source of the bytes. Include an independent build log, board identification, actual oscillator observation, photograph or instrument trace and any failed attempts in a replication. The ASIC [stopped-clock procedure](../firmware/matched.py) requires a separate fixture and two stable reads.

[Run the full routed-test menu](catalog/) to inspect both serial replies at three rates on each packed image. These additional tests include every command selected for the two DSP layouts.
