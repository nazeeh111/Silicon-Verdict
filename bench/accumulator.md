# Direct input measurement on the one-tile accumulator

A [control-only pilot](scout/) can select one of several predeclared grids without reading post-edge arithmetic data. It has a separate file format, assumptions and repeat-level checks.

**HOLD.** No instrument, FPGA board or device has been tested. This acquisition path is for the [direct-input AREA 0 macro](../asic/accumulator/) after its clock repair. A signed lead is the capture-clock crossing minus the UI0 crossing, referred to identified measurement planes. A smaller required lead is better. The result includes the shared A network, arithmetic, feedback mux, capture setup and clock. It does not give a clock frequency. The two-tile XOR-injection protocol is incompatible.

## Before running a sweep

The [input commitment](../asic/accumulator/lock.json) fixes four choices, their target bits, directions and the exact GDS hash. Two filter choices share one falling transition. This commitment does not select an instrument or authorize a run. Obtain the integration DRC decision, post-fill stream and extraction, design identity of the delivered devices, a reviewed procedure, controller, safe level range, physical calibration data and approval. Bind the final geometry and its own predictions to a new commit before observing the device if any logic, layout, fill, routing or clock changes. Preserve the current forecast.

Validate clock and data from a single timing source on a surrogate at the actual planes. Check polarity, path delays in both directions, guards, swings, skew, jitter, absence of extra edges and distribution of step errors. Include package and board path uncertainty before interpreting measurements at the macro. A timer on the programming computer cannot establish these intervals. The controller must own all digital inputs. Other drivers must be disconnected or high impedance. Qualified staff are responsible for rail, environmental and electrical limits, isolation and supervision.

An adapter for [the controller](../firmware/accumulator.py) provides five blocking methods. The compiled stream is an offline interchange record, never instructions for an unqualified automatic hookup.

| Operation | Contract |
|---|---|
| `begin()` | Confirm exclusive ownership and stopped clock low, return `ready_low`. |
| `slow(released, command, ui)` | Drive enable high and the supplied signals, deliver a slow synchronous edge and return low. Reset is active when `released` is false. |
| `read(address)` | Select a lane with command zero while stopped. Return a settled unsigned byte without a clock. |
| `capture(47, a, c, lead_ps)` | Hold control 0x2f, enable high and reset released. Change exactly UI0 from a to c and deliver one clock pulse. Return simultaneous raw samples of that signal and clock. Hold UI stable through the recovery guard. |
| `isolate()` | Return to the approved isolated state, including after any exception. Return `isolated` on success. |

The adapter resets, preloads B, arms the monitor and checks every byte before allowing a single capture. Read addresses 0 through 15 twice after firing. Status changes from 0xA0 to 0xA1. A pulse outside the active command or an additional sample can invalidate a trial. Retain all failed, aborted and partial records. The monitor catches digital symptoms and cannot certify an analog edge.

## Offline exercise

From a checkout with the recorded evidence and Python 3.12+ run

```sh
python3 -m bench.accumulator_demo
python3 -m bench.accumulator_demo --demo build/feedback-example
python3 -m unittest bench.test_accumulator -v
```

To restore the registered GDS build in a shallow clone and repeat the firmware replay, put the pinned Icarus Verilog on PATH and run

```sh
python3 characterization/library.py --fetch
python3 -m bench.accumulator_demo --fetch --simulate build/feedback-gates
```

The [288 recorded bytes](../asic/accumulator/feedback-bus.json) come from the real firmware sequence on two **functional simulations**, RTL and uncut IHP cells. Each of three transitions runs twice, once with data before clock and once with clock before data. Identical outcomes across the two simulators include preload, readback and duplicate readback. A corrupted status is rejected. The separate example builds 300 events. Every waveform and injected target error in that example is artificial.

## Resolution

The [recorded schedules](../asic/accumulator/schedule.json) apply the [same interval rule](reach.md) to a different endpoint. The largest control ceiling is 1,221.615 ps and the smallest target is 1,010.524 ps. One absolute grid cannot bracket all modeled corners even at zero additional uncertainty. For a 25 ps per-path radius and a 10 ps delivery bound, the three-corner relative grid has 14 levels at the largest feasible additional integer anchor error of 54 ps. At 55 ps the first failed interval allows only 532 to 551 ps, shorter than the required 21 ps separation. The shared-shift assumption requires independent validation. The reference path cannot be estimated by fitting the arithmetic failures.

Use the synthetic settings only to exercise the file format. For a verified experiment provide pseudonyms, approved condition and tolerances, environmental uncertainties, integer signed grid in ps, two distinct bracketing delays, repeats, seed and a calibration object per required input direction. Require at least two repeats and capture valid pre/post references for each polarity. `early` means the clock is earlier, so the old arithmetic value must be read. `late` must yield the new value. For a qualified run omit `--fixture`. Keep an independent public digest of the signed-off plan and the exact procedure. These commands operate solely on files.

```sh
python3 -m bench.accumulator bind settings.json procedure.pdf plan.json
python3 -m bench.accumulator compile plan.json > operations.jsonl
python3 -m bench.accumulator replay plan.json raw.jsonl procedure.pdf --published "$PUBLISHED_SHA256"
```

The raw stream starts with `header(freeze, published_digest)` from [the reducer](accumulator.py). Every following row is a UTF-8 JSON object terminated by LF, with the exact `event` array, a UTC timestamp and `samples` containing rows of time in ps, UI0 in mV and clock in mV. Include `dut` from the controller plus measured `voltage_mv` and `temperature_c` for every data event. Keep the untouched waveforms, operator logs, probe calibrations, procedure, instrument export and file hashes.

A falling-edge sample uses that polarity's actual voltage threshold and delays. The software reflects only the UI trace and its threshold and limits, then checks the ordinary rising clock separately. A direction mismatch, missing event, nonconforming guard, control error or unstable duplicate invalidates a run. Overlap between intervals, censoring, nonmonotonicity and disagreement between copies remain unresolved. Report the two signed input brackets, whole-byte failure counts, per-bit error counts, exclusions and the excess lead of the chosen implementation in ps. Never use these events as training rows for the two-pulse period model. Laboratory identity remains operator-declared until independently verified.
