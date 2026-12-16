# A complete byte comparison on iCEBreaker

This prototype implements the [two one-tile assignments](../asic/fourway/). The binary files implement an internal test on the iCEBreaker UP5K at 12 MHz. The UART has no external clock or power controls. Both images were synthesized, placed, routed, packed, unpacked, repacked and decoded into logic for a second serial simulation. **No physical board was involved.** Raw readbacks on this page are simulated. They can test framing and function. They provide no measured frequency, energy, voltage or thermal result.

## Watch the exchange offline

Run these commands at the repository root with Python 3.12 or later. They need no serial device or special libraries.

```sh
python3 fpga/four_serial.py four
python3 fpga/four_serial.py exchange4
python3 fpga/four_audit.py
python3 -m unittest firmware.test_fourway
python3 fpga/test_four_serial.py
```

The first two commands read every complete response reconstructed from simulation of the decoded images, verify them against an independent Python oracle and print examples. `python3 firmware/fourway.py four --sample 6` generates the corresponding request and expected state without a bitstream. These evidence types remain separate. A socket-pair test drives the actual host transfer code with deliberately split reads from prerecorded responses.

| Linux build | Packed binary | Logic cells | nextpnr estimate | icetime estimate |
|---|---|---:|---:|---:|
| [Primary](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49772505293) | [four](four-evidence/linux-x64/four/silicon-verdict-fourway.bin) | 1,513 | 22.36 MHz | 21.81 MHz |
| [Exchanged](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49772576582) | [exchange4](four-evidence/linux-x64/exchange4/silicon-verdict-fourway.bin) | 1,509 | 21.75 MHz | 21.88 MHz |

The two timing engines give opposite nominal order at these small differences. Neither predicts a lane-level winner. The wrapper, UART and clock tree all participate in the FPGA implementation. Each directory contains the archive receipt, serial transcripts, routing and timing reports and a source hash list. Use `python3 fpga/four_audit.py --fetch` to compare every retained file against its pinned public evidence branch. Regenerate with `python3 fpga/fourway.py four` and repeat with `exchange4` using the [recorded tools](four-evidence/linux-x64/four/summary.json). Outputs go under `build/fpga-fourway/`. The verification uses a new output directory for a fresh build. A different toolchain may change the file hashes.

## Packet and checks

The reference protocol uses 115200 baud, eight data bits, no parity, one stop bit, one command in flight. Every command starts with E7, then a tag, pulse count 0 through 3, enable mask 0 through 15, slot, replacement byte, assignment C4 or C5, guard C9, Q, A, guard 5A and CRC-8. Slot FF with value zero leaves every preload unchanged. Slots 0 through 14 replace one preload immediately before arming. CRC polynomial 07, initial value zero, no reflection or final xor. An invalid request leaves the transmitter silent.

A reply starts with 7E and echoes bytes 1 through 10 of the request. It appends all 16 bytes in increasing address order and a CRC. Status bit 3 is an error. The bridge performs seven writes, four arm or capture cycles and two full sweeps. The repeated writes exercise several decoded addresses. The first return of status is captured before the continuously ticking clock raises the unexpected-command flag. The second status must include that flag and preserve the other bits. Every other repeat must match. A forced read corruption checks the fault route before synthesis. Nine malformed requests must be rejected in each simulation. The 52 accepted requests cover all masks, all individually writable slots and all four edge counts. The complete-state oracle also checks 1,920 override combinations in software, with a separately derived closed form.

For A = 205 and preload 2, two edges with all methods enabled must return `CD 02 0B 40 02 32 1C 1C 1C 1C 1C 1C 1C 1C 02 A3`. The ASIC uses those same state semantics with a stopped read. See its [datasheet](../asic/fourway/datasheet.md). Do not use the FPGA UART timing for an external two-pulse experiment.

## Optional operator capture

After an authorized lab has verified its board, wiring, UART device and loaded image, set `PORT` to its POSIX UART path and `UNIT` to a pseudonym. Use the matching assignment. An output must be new. The reader records each raw reply before checking it and stops on the first malformed transaction. Partial files remain for diagnosis.

```sh
python3 fpga/four_serial.py four --port "$PORT" --device "$UNIT" --output first-board.jsonl
python3 fpga/four_serial.py four --replay first-board.jsonl
```

Host files are operator declarations. A valid trace does not authenticate a device, prove the flashed image or establish timing. Keep the board identifier, programming log, binary checksum and independent laboratory observations in the replication record. Only share scrubbed material through the [public replication thread](https://github.com/nazeeh111/Silicon-Verdict/issues/1).
