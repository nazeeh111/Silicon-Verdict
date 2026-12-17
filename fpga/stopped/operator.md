# Reading a stopped FPGA bank

This is a **functional FPGA prototype**. The images, route figures and byte records are computational. The binary requires external equipment, electrical review of the particular board and a separately authorized operator. Do not apply the simulated pulse spacings or synthetic voltages to hardware.

[Design and known failure](README.md) · [FPGA source](session.v) · [Python protocol](protocol.py) · [Lab interface](driver.py) · [Failure tests](test_driver.py)

## Evidence

| Assignment | Logic cells of 5,280 | Host estimate | Burst estimate | Image SHA-256 prefix | Zero-delay stages |
|---|---:|---:|---:|---|---:|
| [Original](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50002254265) | 1,624 | 32.705 MHz | 45.358 MHz | [da5008df5816](records/four/summary.json) | [4,139](records/four/readback.csv) |
| [Exchanged](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50002287215) | 1,609 | 31.798 MHz | 53.217 MHz | [37f7daf5e398](records/exchange4/summary.json) | [4,139](records/exchange4/readback.csv) |

nextpnr checked both clocks against 12 MHz. The figures refer to separate within-clock path estimates on each routed design. They do not predict the frequency at which a board will first fail. Some data, command and reset signals cross domains. Correct operation depends on an independently established quiet interval. The structural checker traced the two stages on each of 21 monitor inputs, RX and the button. It did not model metastability.

Both builds replayed 1,031 command sequences through the bank and checked sixteen negative controls. Each smaller pin test sent 18 full UART frames through both the RTL and the decoded image, injected a pulse outside the test window, restarted and then tested the 17-edge alias. The images survived a pack, unpack and repack comparison. The [raw original](records/four/uart.json) and [raw exchanged](records/exchange4/uart.json) responses are separately recorded. Neither build has a board measurement.

## Offline commands

Run from the repository root. The first two commands use retained image outputs. The third compares all 8,278 readbacks, two UART traces and the clock and route evidence. Use `--fetch` on the audit to reopen the public archives or `--raw` with the complete bundle. Icarus is needed to replay the historical failure and Yosys for the proofs.

```sh
python3 -B -m fpga.stopped.driver --layout four
python3 -B -m fpga.stopped.driver --layout exchange4
python3 -B -m fpga.stopped.audit
python3 -B -m unittest -v fpga.stopped.test_protocol fpga.stopped.test_driver
python3 -B -m fpga.stopped.proof
python3 -B -m fpga.stopped.alias
```

For a new build use [OSS CAD Suite 2026-10-25](../../scripts/ci-toolchain.sh). Run `python3 -B -m fpga.stopped.build four` and `python3 -B -m fpga.stopped.build exchange4` in a fresh checkout. Retain everything under `build/stopped` and `build/stopped-work`. The [workflow](../../.github/workflows/reproduce.yml) uses the `stopped-board` stage with separate panel inputs. Only the two published Linux image hashes above belong to this experiment. Host builds can have different bytes.

## Software rehearsal with deliberate failures

```sh
python3 -B -m fpga.stopped.fixture build/fixture-board
```

The new folder contains a synthetic plan, three synthetic traces and the full event journal. This example injects errors on lanes 6 and 7. Only lane 7 has the selected bit wrong. Verify the output independently with the two printed hashes.

```sh
python3 -B -m fpga.stopped.driver --replay build/fixture-board \
  --published "$PLAN_HASH" --terminal "$LOG_HASH"
```

For each observation the software requires a correct slow preflight with one, two and three edges, plus the complete final state after the measured pair. Every preload, optional override and counter reset gets its own bank read. A broken control, changed disabled lane, bad echo, wrong edge count or bad reference causes a rejection. A failed active arithmetic byte at a stress point remains an observation. A clean guard must also have correct arithmetic. The clock bracket comes from digitized rising edges. Optional voltage and current come from a synchronized rail waveform over the registered integration window. Report the total rail scope, instrument uncertainty, idle comparison and other active circuitry. The energy field cannot isolate a lane.

## Instrument interface for a later lab

1. Confirm the exact FPGA image, v1.0e board, pinout and bank voltage, generator protection, independently observed waveform and a reviewed operating envelope. Record the setup, instrument calibration and predeclared predictions before applying test stimuli. Verify the absence of any unsolicited clock source. The FPGA cannot disconnect a pulse generator.
2. Use the rehearsal only for field names. For an actual trial, supply the independently established calibration, setup and prediction hashes, a board pseudonym, condition, intended sweep levels, trial packet and selected bit. Set `evidence` to `operator_declared_fpga_burst`. The [shared condition validator](../../bench/feedback/protocol.py) checks the declarations. The acquisition unit is one trial from a frozen sweep. Publish the immutable plan digest independently before testing. Retain enrollment, operator order, device and time records outside the trace as well. Any fixture remains synthetic.
3. Pass `driver.run(plan, published_digest, wire, source, new_folder)` an already reviewed adapter. The `wire` callback takes a request and returns a 29-byte reply. `driver.transact(fd, packet)` supports a dedicated, already configured 115200-baud 8N1 full-duplex file descriptor. Its timeout is a transport guard. An operator must check the FPGA programming log independently. No function in this module loads an image or chooses a port.
4. The lab must implement `source.begin(plan)` returning `ready_low`, `conditions()` returning `utc`, `voltage_mv` and `temperature_c`, `reference()` returning an independent two-pulse clock CSV, `slow(n)` for one through three guarded edges returning `ready_low`, `pair(period_ps)` returning the raw acquisition CSV, and `isolate()` returning `isolated`. The reference is acquired away from the stopped input. Keep the actual clock held low except during the intended burst. Both pulse methods must allow the UART acknowledgement to finish and the drive to settle before the first edge. They must return only after the clock is low, the monitor and readout have settled and the source is inhibited. The lab owns the guard times and independent electrical interlocks.
5. The [reader](../../bench/trace.py) accepts `time_ps,clk_mv` or, for a registered energy acquisition, `time_ps,clk_mv,vdd_mv,current_ua`. Each clock reference uses the two clock columns. Keep all raw files and the plan, journal and independent terminal digest. Partial runs and exclusions remain part of the study. No software flag, digest or label can authenticate physical hardware or replace a witnessed freeze. Do not enter FPGA timing into the ASIC score table.

## Protocol details

Each command uses two eight-byte requests. An arm starts with `B6`, a seal with `B7`. Both carry the layout (`C4` or `C5`), tag, operation, operand, edge count, `D3` and CRC-8/SMBUS. Check the complete arm acknowledgement before allowing the burst. The seal repeats all fields after the external clock has stopped. A response contains `6B`, the first six request bytes, two phase codes, two occupancy counts with the observed token in the high bit, status and its four-bit local pulse code, sixteen data bytes and a CRC. ARM returns zeros in the payload. SEAL sends the first scan only after hardware compares both scans. The second scan is an internal check. It is not a second independently stored measurement.

A complete sequence uses operation `00` for bank reset, `1F` for preload, optionally `10` through `1E` for a private write, `30` to clear the bank counter and `20` through `2F` for a sample with a four-bit method mask. The [reference arithmetic](../../firmware/fourway.py) is independent of the bridge. The additional digital monitor does not detect an analog pulse that no FPGA input sampled. Electrical qualification and an independent monitor remain necessary.
