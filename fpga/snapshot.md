# One burst, two scans

[Linux CI run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49226409170) · [Archived outputs](https://github.com/nazeeh111/Silicon-Verdict/tree/653e9f6dda572016dd3752e2d7c3c97c93069ff1) · [SV5 protocol](../asic/recurrence/plan.md) · [Bridge](snapshot.v) · [Independent checker](snapshot_audit.py)

Each iCEBreaker build embeds the exact macro RTL for its panel. One request drives **one burst across all fifteen lanes** on a single 12 MHz clock. The bridge reads status before the first scan edge sets EXTRA, then reads every byte. It repeats the scan and checks all data and the expected extra-edge flag. A discrepancy sets the error LED and bit 3 in the transmitted status. The clock keeps ticking. The ASIC procedure instead reads a stopped clock and requires the same unflagged status twice.

**No board has been tested.** The table gives estimates for the complete FPGA design with its serial bridge. None measures a device period or predicts an ASIC frequency.

| Source and host | Logic cells / 5,280 | nextpnr MHz | IceTime MHz | Simulated packets |
|---|---:|---:|---:|---:|
| [One-tile RTL · Linux x64](snapshot-evidence/linux-x64/legacy/summary.json) | 1,365 | 23.165 | 22.84 | 43 |
| [One-tile RTL · Apple Silicon](snapshot-evidence/darwin-arm64/legacy/summary.json) | 1,365 | 22.611 | 21.57 | 43 |
| [Two-tile DSP · Linux x64](snapshot-evidence/linux-x64/dsp/summary.json) | 1,568 | 22.475 | 21.93 | 39 |
| [Two-tile DSP · Apple Silicon](snapshot-evidence/darwin-arm64/dsp/summary.json) | 1,568 | 21.796 | 21.19 | 39 |

The two tool distributions produced different bitstreams with the same seed. Each bitstream packed, decoded and repacked exactly. RTL and decoded-netlist simulation returned the same complete bytes on both hosts. For each panel there are four modes for every original SV5 stimulus and three sentinel pairs, plus 15 addressed overrides. The later, expanded panel does not replace this corpus. Six invalid requests are rejected in each regression. RTL simulation also forces a readback error. The [socket test](test_snapshot.py) checks host behavior without a physical port, including replies with a recomputed CRC and incorrect data.

The [serial trace and formal test](scope/) show when the reply starts. Receive continuously during transmission and retain early reply bytes.

## Replay without hardware

From the project root, Python 3.12 or newer suffices for the first two commands. The third rebuilds both images with the pinned OSS CAD Suite in PATH. No command programs anything.

```sh
python3 fpga/snapshot_audit.py
python3 fpga/test_snapshot.py -v
python3 fpga/snapshot.py all
```

The two Linux images are [legacy](snapshot-evidence/linux-x64/legacy/silicon-verdict-sv5-legacy.bin) and [DSP](snapshot-evidence/linux-x64/dsp/silicon-verdict-sv5-dsp.bin). `--host` below always names the build that produced the image, regardless of the computer receiving bytes. Use `darwin-arm64` for the two corresponding local builds. The target and pin assignments are in [the board guide](README.md) and [PCF](icebreaker.pcf).

## Record a declared board demonstration

Use full-duplex UART with separate transmit and receive wires. Keep the receiver enabled before sending the first request. The [pin simulations](scope/README.md) show that a reply can start during the last request stop bit. Discarding buffered input after transmission can lose a valid reply. The supplied host clears input once at startup, before the first request. It keeps receiving through each write.

Only after an operator has identified the exact board, checked its connections and loaded the intended image, supply the serial port explicitly. Substitute a pseudonym and a new output file. A timeout or unexpected byte stops the run after the received bytes have been saved.

```sh
python3 fpga/snapshot_audit.py --host linux-x64 --panel dsp --device board01 \
  --port "$PORT" --output board01.jsonl
python3 fpga/snapshot_audit.py --host linux-x64 --panel dsp --replay board01.jsonl
```

At 115200 8N1 send `D3 tag mode A B A override CRC`. The last byte is CRC-8 with polynomial 0x07, initial value zero and no reflection. Modes 64 through 67 request zero through three captures. Set override to B. Modes 80 through 94 replace one preload B at address mode minus 80 and request two captures. Replies have `5C`, the six echoed fields, fifteen data bytes, status and CRC. The low count of a valid status is 0, 1, 3 or 7. A status of 0xA7 is an intentional third-edge control only. Replayed serial observations are operator-declared FPGA data. A byte match cannot prove their origin. Never use this log as a silicon timing or energy observation.
