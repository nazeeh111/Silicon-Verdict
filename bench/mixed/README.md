# Two functions on one clock

**No physical captures have been made.** This is the stopped-clock reader for the mixed and swapped IHP macros. Two copies each of Prefix, Wallace, Learned and Signed share one command. Multiplication and filtering require separate period grids. Both functions remain enabled during each timing sweep. A fast filter sweep can cause product errors. Retain those bytes without counting them as filter target failures.

## Run without hardware

Use Python 3.12 or later from the repository or unpacked `operator` directory. All outputs go to new directories. On a fresh checkout run

```sh
python3 -m unittest bench.mixed.test_mixed
python3 -m bench.mixed menu mixed filter
python3 -m bench.mixed exercise mixed filter example
python3 -m bench.mixed exercise swapped product other --timing-only
python3 -m bench.mixed compile example/plan.json example/procedure.txt \
  "$(cat example/pin.txt)" > compiled.jsonl
cmp compiled.jsonl example/commands.jsonl
python3 -m bench.mixed replay example/plan.json example/procedure.txt \
  "$(cat example/pin.txt)" example/raw "$(cat example/digest.txt)" > result.json
cmp result.json example/analysis.json
```

The two examples inject agreement, reversal and copy disagreement. The voltage, temperature, currents, timestamps, periods and replies are artificial. None specifies a device operating point. Add `--all` to rehearse every registered case for one family. The catalogue binds both layouts to their GDS and netlist. Each has 137 product and 169 filter forecasts. Eighteen entries refer to nine paired commands. The other 288 represent two 128-case probability samples and 32 additional filter disagreements. Do not pool the latter into the probability samples.

The scan driver runs four independent preloads per trial. For each preload it resets, broadcasts the operands, sets the stationary mask and reference, arms, and reads all 16 bytes twice. The first three checks then use one, two and three slow updates respectively. Read each resulting state twice. Only the fourth preload is followed by the two-edge pulse pair. With the clock stopped low read the result twice, including the mask, reference register and edge counter. This yields 38 slow edges, two test edges and 256 byte reads per trial. A separate model checks the product recurrence and the closed form of the affine recurrence, including disabled lanes. Each pair holds both input buses and reset stable with the design selected. The readout is outside the timed interval.

`wires.py` compiles the passive recipes for Icarus and tests the delivered RTL and standard-cell model at settled logic timing. A successful run must also reject missing and extra clocks and a corrupted expected byte. `readback.py` checks the logged scans, receipt and complete stream. Use `--fetch` on the wires command at the repository root to materialize the public tool inputs. In a standalone kit use the supplied design and models.

```sh
python3 -m bench.mixed.wires mixed build/wires/mixed
python3 -m bench.mixed.readback mixed --replay build/wires/mixed
```

## Before any hardware experiment

1. Obtain a finalized integrated die and independent access, instrument and electrical qualification. Obtain specific authorization separately. A plan, kit or hash grants none. Confirm the exact command path, pulse widths, reference clock, channel loading, stable controls, safe environment limits, calibration validity, probe bandwidth, alias rejection and maximum drift. Characterize the package and input path between probe and die. The clock uncertainty must include that path.
2. Use `example/settings.json` only as a format guide. Replace every artificial value. Select a sorted, distinct subset from one family. Identify lab, lot, sample, run and condition permanently. Include a calibration record and a conservative lower period limit. Keep the identity of an unavailable or failed run in the study roster. Freeze the roster, commands, exclusions, conditions, replicate structure, period grids and analysis before reading any device. Do not interpolate an unobserved failure boundary.
3. Alongside the future plan create `integration/` containing the exact `integrated.gds`, `timing.rpt`, `interface.txt` and `calibration.txt`. Save a separate written `procedure.txt`. The timing report must cover extracted final geometry, clock delivery, controls including mask registers, local pairs, uncertainty, and all three nominal library corners for the named condition. Keep foundry-restricted files in the authorized environment. Share commitments and legally distributable records.
4. Run `python3 -m bench.mixed basis settings.json integration > basis.json`. In `integration/predictions.json` use exactly two fields. Put the entire basis object under `basis`. Put one entry per selected case under `comparisons`. Each entry contains the method name `winner` and the object `corners`, with keys `ff`, `tt` and `ss`. Each corner lists `lanes_fs`, four positive integer periods in the exact case lane order (two copies per method), and `control_fs`, the largest applicable control period. Use conservative bounds for pad uncertainty and the pulse source. The smaller of both local leads and both preferred-lane clearances over the control and instrument limit must exceed 50,000 fs at every corner. A failed screen withholds the verdict and regret. The 50 ps sensitivity exercise does not establish actual measurement precision.
5. Run `python3 -m bench.mixed bind settings.json procedure.txt plan.json --integrated`. Publish the returned SHA-256, predictions and procedure commitment independently **before** physical acquisition. Omit `--integrated` only for artificial fixtures. The plan binds software as well as data. Use its exact checkout at replay. Compare `compile` output with a separately reviewed passive wiring program.
6. After authorization only, an external instrument adapter calls `bench.mixed.reader.collect(rig, lock, procedure, pin, raw)`. Supply paths as `pathlib.Path` objects, the externally published digest as `pin` and an unused directory as `raw`. The CLI does not open any device. The operator must validate wiring and fail-safe isolation independently.

To compare assignments that share a die, use the [crossover roster](../crossover/README.md). It binds the two layouts to their common integrated GDS, assigns run order and preserves missing outcomes separately for each lot and condition.

## Instrument contract

A rig exposes `source="operator_declaration"`, `isolated()`, `environment()`, `calibrate(period_ps)` and `adapter(event)`. Return measured millivolts, degrees Celsius and whole-second UTC in ISO format ending in Z from `environment()`. Return independently measured reference waveform bytes from `calibrate` with the DUT isolated. The adapter created for a test implements the following operations.

| Operation | Required effect |
|---|---|
| `begin()` | Take exclusive ownership, select the DUT and confirm clock low with `ready_low`. |
| `slow(release, cmd, value)` | Apply reset release level, uio command and ui value. Pulse once slowly and return low. |
| `read(address)` | Read an unsigned byte with no clock edge. |
| `pair(cmd, value, period_ps)` | Hold both inputs, apply two rising edges and return the actual waveform as ASCII CSV bytes. |
| `isolate()` | Stop, disconnect, confirm `isolated` even after an exception. |

The time series begins and ends low. Its columns are `time_ps,clk_mv`. When rail monitoring is declared, every non-reference trace also has `vdd_mv,current_ua`. A separate reference brackets the run. Every event records time and environment immediately before and after it. A wrong count, unstable scan, changed idle register, control failure, clipped pulse, extra edge, invalid rail, drift or incomplete archive invalidates the run. Keep failed attempts intact. Publish a final digest for successful captures, retain the full chain and CSV files, then replay with both independently supplied commitments. A hash cannot authenticate an instrument or a sample. No archive is automatically admitted to learning.

## Read a result

Within each repeat the period and stimulus order is deterministic from a frozen seed. Guards precede and follow the sweep. Each lane retains the interval between the largest failed lower period bound and the smallest passed upper bound. Overlapping levels, censoring, repeat disagreement and nonmonotonic results remain unresolved. Compare adjacent copies separately and then the slower copy of each method. Regret is bounded by the positive part of the forecast winner's period minus its competitor's period. Word failures and any other changed byte remain separate diagnostics.

If power is enabled, each repeat also includes a randomized triplet at the slow guard period. Use the same input, mask, preload, clock envelope and integration window with no method, first method and second method enabled. The full state must pass for all three. Subtract clocked idle from each active integral with both uncertainty bounds. Retain negative differences. The result includes **two copies** plus switching in the surrounding circuitry and the measured rail. It is neither a cell energy nor a calibrated per-operation estimate. Use `--timing-only` without suitable equipment.
