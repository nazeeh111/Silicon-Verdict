# Bring-up and timing measurements

The endpoint is an **observed passing period for specified transitions**. A slow GPIO test checks arithmetic and wiring. A calibrated two-edge burst tests one launch and capture. Neither a command frequency nor a serial timestamp measures the period delivered to the chip.

No fabricated chip, carrier revision, instrument calibration or qualified operating envelope accompanies this checkout.

For the newer two-tile layouts, use the [compiler and multiplier capture kit](panels/). It exercises all 602 registered test vectors, checks clock traces and stopped reads independently, and retains partial records on failure. The [DSP reader](feedback/) handles the earlier feedback circuit. Read the general equipment guidance below before considering a physical campaign.

## Exercise the chain without hardware

Use Python 3.10+ from the repository root. The host code uses the standard library. The bus replay additionally needs Icarus Verilog and `vvp` in `PATH`.

```sh
python3 -m unittest discover -s bench -t . -p 'test_*.py'
python3 -m bench.rtl
python3 -m bench rehearse build/bench/demo
python3 -m bench summarize build/bench/demo/run --frozen build/bench/demo/prediction.json
python3 -m bench energy build/bench/demo/run --frozen build/bench/demo/prediction.json
```

Choose a new directory for each rehearsal. The example generates **fixtures** with deliberate mismatches, uncertainty and censoring. All outputs carry `fixture`. Its time, voltage, current and calibration values are arbitrary. Never use them on a device. The RTL replay records commands from the actual [MicroPython module](../firmware/sv_board.py), sends them through [the Verilog top](../src/project.v), then checks every byte with an independent host oracle. It covers 16 transitions × 17 address modes × 54 bytes. The transport test runs on a virtual terminal with a simulated device and a second process. Physical USB, instruments and firmware runtime still require commissioning.

## Qualify the setup

1. Match the shuttle ROM, selected project, package marking, GDS digest, lot, unique device ID, carrier schematic and SDK revision. Collect photographs and identity records. Back up the original configuration. Verify recovery and the operator's permission for the specific hardware before changing it.
2. Use the released **IHP carrier** documentation to identify the project clock, return, rail sense points and safe electrical limits. The [Tiny Tapeout clock page](https://www.tinytapeout.com/specs/clock/) quotes a SKY130 pad. Its package pin and frequency estimate cannot qualify this build. The [Analog Discovery guide](https://www.tinytapeout.com/guides/analog-discovery/) illustrates loading and supply isolation on other hardware. Do not transfer its jumper locations or supply settings. If the external path or isolatable rail cannot be verified, omit that experiment.
3. With power off, arrange a compatible pulse source, common reference, hardware output inhibit and calibrated scope at the nearest verified clock test point. Ensure only one driver can reach the clock, including during boot, reset and unplug. Keep external outputs isolated during project selection. Leave input switches off, control buttons untouched, PMOD drivers disconnected and the USB console exclusive. Review the [board guide](https://tinytapeout.com/guides/get-started-demoboard/) and [SDK v3](https://github.com/TinyTapeout/tt-micropython-firmware). Check the [clock stop implementation](https://github.com/TinyTapeout/tt-micropython-firmware/blob/main/src/ttboard/demoboard.py) and [pin direction](https://github.com/TinyTapeout/tt-micropython-firmware/blob/main/src/ttboard/pins/pins.py) against the installed revision.
4. Independently verify pulse width, high and low levels, ringing, return to low, overshoot, rise/fall time, load, path skew, probe delay and residual uncertainty over the allowed range. Characterize reference-plane to pad distortion and temperature drift. Qualify bandwidth, sampling, clipping margins, thresholds and trigger completeness. Archive timebase and vertical calibration records following [NIST Handbook 143, Annex C](https://nvlpubs.nist.gov/nistpubs/hb/2023/NIST.HB.143-2023.pdf). The software checks recorded traces after the event. Use hardware limits and supervision to protect equipment.
5. Freeze and independently timestamp the [physical experiment](../docs/study.md), actual vector list, placement map, GDS and predictions, setup files, calibration evidence and analysis revision before connecting any device. A hash alone does not prove time, origin, authorization or authenticity. Use a witnessed release and retain the original files separately.

### First power and slow test

Use the compatible TT v3 SDK. Configure the project with automatic clocking off and RP2 UIO initially released. Keep the external generator disconnected. Copy only `firmware/sv_board.py` to the board with its normal file transfer tool after verifying the target and backup. In the board REPL run

```python
from ttboard.demoboard import DemoBoard
import sv_board
tt = DemoBoard.get()
tt.shuttle.tt_um_silicon_verdict.enable()
tt.clock_project_stop()
sample = sv_board.smoke(tt)
```

Save the printed JSON object by itself. Run `python3 -m bench smoke-check sample.json`. Repeat after reset and a permitted power cycle. The default transition goes from (0, 0) to (255, 2). The final sixteen bytes must be

```text
ff fd 01 01 01 01 01 01 07 07 07 07 07 07 fd 08
```

Check a one-bit mutation of a **copy** of the JSON is rejected. For isolated switching repeat with `sv_board.smoke(tt, lane=2)`. Only lane 2 and the edge count should be nonzero. Preserve failed reads and scope captures. The checker accepts only `smoke_only` and never adds these bytes to a timing archive.

### Acquire a qualified sweep

Use [the profile and adapter contract](protocol.md) to prepare one setup per die and condition. The concrete manual adapter supports operator-controlled instruments through a terminal. An automated replacement must implement the same protocol and be reviewed and hashed before use. The timing program cannot set supply or chamber conditions. Stabilize the approved environment independently, then log measured rail and sensor values for each burst. Randomize condition order across chips, repeat nominal after excursions, and record lots. Use a distinct condition ID for a nominal return. A board sensor reading cannot establish junction temperature.

```sh
python3 -m bench check --plan plan.json --setup setup.json --frozen predictions.json
```

Before enabling any external source, call `sv_board.serve(tt)` in the board REPL. Verify `SV1 WAIT tt_um_silicon_verdict`, transfer the same USB CDC port to the host without rebooting, and confirm RP2 clock release and an idle-low line electrically. An isolated console with independent USB CDC access also works. If the board reboots, stop and re-establish clock ownership. Use a POSIX host. Set `PORT` to the positively identified device and `SETUP_SHA256` to the independently published digest.

```sh
python3 -m bench capture build/bench/die01-nominal \
  --plan plan.json --setup setup.json --frozen predictions.json \
  --procedure approved-procedure.pdf --bridge bench/manual_adapter.py \
  --port "$PORT" --setup-sha256 "$SETUP_SHA256" --timeout 300
python3 -m bench summarize build/bench/die01-nominal --frozen predictions.json > boundaries.csv
```

The external driver owns **all** edges in this mode. Confirm isolation on exit. On communication failure inhibit the generator in hardware, keep external signals isolated, preserve files and inspect the controller state before releasing pins or resetting. A partial run is never resumed or silently merged. Use a new directory and retain the reason for repeating. Restore the board's original configuration with the source disconnected.

## Interpret the archive

Each broadcast trial starts with one synchronous reset edge. Load A0, B0, A1, B1, then apply prime twice. The pre-read must match A0 and B0 with count 6. Hold command 6 through exactly two positive edges. Stop low. Read all 16 bytes, four operand echoes, the bytes 0x53 and 0x56, then all 16 bytes again. No clock is needed for reading. The final count must be 8. Echo and duplicate XOR controls, setup, diagnostics and repeat reads must agree. A control failure invalidates the comparison even if other lanes appear to fail earlier.

For each of lanes 2–13, `trials` counts scheduled grid exposures, `errors` counts direct output mismatches on that grid, and `invalid_trials` counts invalid timing or slow-control trials. Zero observed errors across every vector and repeat at a level defines empirical pass. Require disjoint measured level intervals. Even a reversal hidden by pooling different vectors makes the result nonmonotonic. Intervals include sample and instrument uncertainty. They carry no confidence level or guarantee against rare failures.

| Status | Interpretation |
|---|---|
| `bracketed` | Largest lower bound of a failed trial at the last failing level, and largest upper bound among trials at the next all-pass level |
| `left_censored` | All grid levels pass. Only an upper bound on required period is available |
| `right_censored` | Every grid level fails. Only a lower grid bound is reported |
| `nonmonotonic` | For the same lane and vector, a failed trial has a lower bound above the upper bound of a pass, including within-level repeats |
| `unresolved` | Level intervals overlap, including the slow guard |
| `invalid` | At least one control or readback check failed |

For the primary ranking use only non-overlapping bracketed observations from matched runs. Disclose all exclusions. Preserve paired devices and independent copies. Resample whole dies, keeping all transitions together.

### Optional differential rail energy

Only enable energy lanes after validating isolated rail access, simultaneous sensing, trigger alignment, current calibration, bandwidth, recharge window, baseline stability, clipping and a sensitivity floor. Use a separately frozen plan if this would put primary timing observations at risk.

```sh
python3 -m bench energy build/bench/die01-nominal --frozen predictions.json > energy.csv
```

Each adjacent randomized pair uses one selected lane at the slow guard. Replay A0 and B0 for the quiet burst. Use A1 and B1 for the active burst. The window covers two edges and includes recharge. The reducer integrates sampled rail voltage × current with trapezoids and subtracts quiet energy. The worst-case half-width is twice the qualified single-window allowance. Preserve negative and sub-resolution contrasts. The difference includes control, launch, capture, mux, output loading and supply effects. It cannot identify intrinsic candidate energy. No estimate is emitted for absent instrumentation.
