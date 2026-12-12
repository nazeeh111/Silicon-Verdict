# Functional demonstration of the one-bit perturbation

This image targets the [same iCEBreaker and pin assignment](README.md) as the pilot. It tests the published [one-bit ordering experiment](../characterization/toggle/transfer.md) under two steady input settings. It cannot measure sub-cycle input lead, metastability, calibration error or ASIC ordering.

The input wrapper holds the 12 MHz board clock on a single clock network. Each lane reply comes from a new replay. Reset, write four operand bytes, launch the first pair twice in broadcast, then hold all eight UIO bits high. The seventh active edge captures either the primed function or the function with the low bit of A inverted. A subsequent read observes that captured byte. The core output passes through UART outside the candidate path.

Modes 17 and 18 respectively hold UI0 low and high at capture. The original pilot refuses these modes. The probe refuses pilot modes. The four stimulus pairs are tested in both modes. Two additional pairs deliberately have inconsistent stored alternatives. A simple mux accidentally selecting the second word would fail these tests. Each 24-byte reply has an independently checked byte oracle, sequence tag, echoed inputs, CRC and active-edge count of 7. A good result is twelve correct replies at the simulated interface.

## Rebuild without a device

From the project root with OSS CAD Suite 2026-10-25 in PATH, run

```sh
python3 fpga/probe.py --build
```

The script regenerates the exact input-toggle core, stages a mode-specific bridge and testbench, lints and synthesizes the design, inspects reset and receive synchronizers, routes with a fixed placement seed and runs two timing estimators. It packs the configuration, unpacks and repacks it, then checks the UART at RTL and on the netlist decoded from the binary. During the RTL test it observes every command pin at the active edges. Invalid mode and damaged CRC requests must produce no reply. All local build products stay in `build/fpga-probe/`.

## Operator procedure

For a real test, confirm the v1.0e board, jumper configuration and recovery procedure in the [board guide](README.md#bring-up-after-board-access). Approval for hardware access and programming is separate. The application never programs a device. Record the programmed image identity, instrument and supply details, operator, reset history and observed serial port before acquiring a new log. Use a board pseudonym.

```sh
python3 fpga/probe.py --verify
python3 fpga/probe.py --port "$PORT" --device "$BOARD" --out build/board-probe.jsonl
```

Preserve the initial log, including any incomplete or erroneous transaction. A successful serial round trip cannot authenticate the claimed board or stand in for a calibrated external pulse. The separate [ASIC measurement protocol](../bench/toggle.md) uses actual simultaneous select and clock samples.

## Published image

The [Linux build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48972624197) produced the [configuration](probe-evidence/silicon-verdict-probe.bin) and [serial transcript](probe-evidence/frames.jsonl). The [five-file archive](https://github.com/nazeeh111/Silicon-Verdict/tree/d1e2f799c3d785d1249557317c5c30dc3e96fdcd) and [receipt](probe-evidence/summary.json) identify the exact hardware inputs. The tool estimates apply to the complete wrapper, including serial logic. It uses 1,135 of 5,280 logic cells. nextpnr reports 40.43 MHz and IceTime 40.71 MHz under a 12 MHz target. Both endpoints are estimates. The board has not been programmed in this study.

## Cross-host replay and serial log integrity

The [macOS arm64 record](../data/probe-macos/summary.json) uses the same seed, clock, pin contract, 1,135 logic cells, RTL and compiler inputs. Its binary differs. The timing tools estimate 40.56 and 40.30 MHz respectively. All twelve simulated exchanges agree byte for byte with the Linux record. This is a functional comparison within the same project.

Run `python3 fpga/probe_audit.py` offline to compare both sets of artifacts to the arithmetic oracle. For a log from the operator procedure above use

```sh
python3 fpga/probe_audit.py --log build/board-probe.jsonl --device "$BOARD"
```

The recorder assumes the Linux image named above. Check that image against the actual programming log independently. The verifier rejects missing or additional frames, changed device labels, malformed replies, bad ordering, and incorrect answers even with a valid CRC. A report confirms the content of a log. It cannot verify the board, operator, running bitstream, time or origin of those bytes.
