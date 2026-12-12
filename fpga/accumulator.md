# iCEBreaker feedback controller

[Linux bitstream](accumulator-evidence/silicon-verdict-accumulator.bin) · [Linux build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49024051069) · [Second host](../data/accumulator-macos) · [Decoded frames](accumulator-evidence/frames.jsonl)

The [one-tile design](../asic/accumulator/) uses a byte as both operand storage and result storage. This demonstration uses its actual RTL on the iCEBreaker v1.0e pinout in the [board guide](README.md). It checks known states on an ordinary 12 MHz clock. The FPGA routing estimate and functional serial replay cannot measure the lead of a short external edge on an ASIC.

The [bridge](accumulator.py) resets and repeats a five-edge schedule per returned byte. The final read sees registered data before the next rising edge changes status. It accepts D3 hex, a tag, a mode, four data bytes A0 B0 A1 B1 and the CRC-8 byte. The reply starts with 5C hex, repeats the tag, mode and data, then returns the 15 accumulators, the monitor and a CRC-8 byte. The polynomial is `x^8 + x^2 + x + 1`. A reboot, truncated transmission or wrong reply invalidates the trial.

| Mode | What is sampled | Monitor |
|---:|---|---:|
| 19 | Preload B0 only | 0xA0 |
| 20 | Capture A0 once | 0xA1 |
| 21 | Capture A1 once | 0xA1 |
| 22 | Capture A0 then use that result as B for A1 | 0xA3 |
| 23 | Capture A0 then supply an extra read-mode edge | 0xA9 |
| 32–46 | Overwrite lane `mode − 32` with B1 before capturing A1 | 0xA1 |

Use Python 3.12+ at the repository root. The last command also needs the pinned OSS CAD Suite 2026-10-25.

```sh
python3 fpga/feedback_audit.py
python3 fpga/test_feedback.py -v
python3 fpga/accumulator.py --build
```

The four earlier logical stimuli are run at both endpoints, followed by three control cases and fifteen individual writes. Both hosts generated 26 identical frames at RTL and on the decoded bitstream. The two images differ. Both used 1,020 of 5,280 logic cells. IceTime estimated 28.47 MHz on the Linux image and 29.08 MHz on the macOS image. The build lints the design, checks the synchronizers and repacks the decoded configuration. The independent parser divides each full frame by the CRC polynomial and recomputes arithmetic from the bytes. Its regression checks every single returned byte position with a deliberately altered value and a recomputed valid CRC.

Only after equipment access, wiring and image verification, follow [board bring-up](README.md#bring-up-after-board-access) with the published **Linux accumulator** binary in place of the pilot. Do not use the other mode sets. The commands below record an operator-declared transcript in a new file and check it independently. They do not program the FPGA or establish that a log came from a physical board.

```sh
python3 fpga/accumulator.py --port "$PORT" --device board01 --out capture.jsonl
python3 fpga/feedback_audit.py --log capture.jsonl --device board01
```

No board was attached during this release. Preserve the programmed binary digest, board revision, reset procedure, bench notes and raw trace for an external review.
