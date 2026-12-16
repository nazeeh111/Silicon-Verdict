# Read a one-tile device experiment

The executable protocol covers 818 input and bit pairs supported on both layouts, the previous bit-1 target and 32 unfiltered reference words. It distinguishes a correct bit, a correct byte, failed controls and a lost timing comparison. The 851 entries are a catalogue, with many overlapping inputs. They do not establish a sample of independent chips. All examples are software rehearsals.

## Run without equipment

Use the repository root, or `operator/` inside a review kit. Python 3.12 or newer suffices. Pick a fresh directory for each run.

```sh
python3 -m unittest bench.fourway.test_rig
python3 -m bench.fourway exercise four exercise
python3 -m bench.fourway exercise exchange4 other --timing-only
python3 -m bench.fourway replay exercise/plan.json exercise/procedure.txt "$(cat exercise/pin.txt)" exercise/raw "$(cat exercise/digest.txt)"
```

The first example injects a different bit and byte order under a synthetic clock and rail. It writes 116 events. The timing-only example writes 71. Tests reject a third edge, wrong preload, failed monitor, unstable read, changed trace, stale prediction and altered terminal digest. The software checks are independent of whether an instrument is available.

To drive the same controller through both Verilog versions, install Icarus Verilog and run `python3 -m bench.fourway.wires four bus-check`. Use the layout in the kit. The driver deduplicates identical command packets. Each trial still includes 16 full scans (256 reads), six slow captures across three distinct preflight trials and a fresh pair. Wrong preflight data, a missing pulse and an extra pulse must all be rejected. The delays in `wires.sv` only let the logic settle. The unfiltered references undergo every mask including clocked idle.

## Register an operator declaration

1. Obtain the reviewed final layout, matching interface, timing certificate and independent calibration. Document release approval separately. A public prediction and appropriate approvals must precede hardware testing. The software never grants operating authority. The package contains none of the required final integration records.
2. Create a new run directory with `settings.json` and `procedure.txt`. Generate an example with `exercise` only to see the schema. Replace all fixture settings with the approved device, environment, tolerance, calibration, sweep, guard and event-order seed. Use lab, lot and board pseudonyms. Include a planned inventory with missing runs retained. Call `python3 -m bench.fourway menu` for case names. Preserve the planned separation between reference inputs and selected probes.
3. Under `integration/` place `integrated.gds`, `interface.txt`, `timing.rpt` and `calibration.txt`. Copy the output of `python3 -m bench.fourway basis settings.json procedure.txt integration` into the `basis` field in `integration/predictions.json`. Its other field, `choices`, maps each selected key to `bit` and `byte` forecasts. Each forecast has `pick` (lowercase method name) and `corners` keyed by `ff`, `tt`, `ss`. Each corner object contains the full control limit `control_fs` and eight `lanes_fs` for addresses 6 through 13, as integer femtoseconds. Forecast both endpoints on the final carrier and file set, even when a method fails the screen. An endpoint forecast cannot be replaced by the other after observation.
4. Run `python3 -m bench.fourway bind settings.json procedure.txt plan.json --integrated`. The command writes a new plan and prints its SHA-256. Omitting the flag creates a fixture. Publish the plan digest and the permitted prediction package before first exposure. The collector also requires the original procedure and the unchanged integration records local to the plan. File hashes bind bytes. They cannot verify authorization, adequacy or file origin.
5. `python3 -m bench.fourway compile plan.json procedure.txt "$PIN"` lists passive recipes in frozen order. Provide the lab adapter described below only after its calibration, safe limits and independent cutoffs are established. Record through `bench.fourway.capture.collect(rig, lock, procedure, pin, raw_directory)` using `pathlib.Path` file arguments. Retain the original stream and raw CSV waveforms even on failure. Publish the terminal digest with scrubbed evidence. Repeat `replay` with the correct paths and both published hashes.

## Instrument contract

The rig identifies its source as `operator_declaration`. It supplies `isolated()`, `environment()` returning measured millivolts, temperature in Celsius and UTC time, `calibrate(period_ps)` returning a reference waveform, and `adapter(event)`. The [stopped-clock firmware](../../firmware/one_tile.py) uses `begin()` returning `ready_low`, `slow(release_reset, command, data)`, `read(address)`, `pair(command, data, period_ps)` returning a separate digitized waveform, and `isolate()` returning `isolated`. A real adapter must ensure that isolation also occurs on errors, enforce limits before changing hardware, and observe actual waveforms independently of the command stream. Do not use synthetic voltages as settings.

For a reference, supply two CSV columns `time_ps,clk_mv`. Enable rail acquisition only with the extra synchronized columns `vdd_mv,current_ua`, uncertainty and integration interval. Record each preflight from a fresh reset, the independent 1, 2 and 3 edge checks, the final armed preload, the held pair, two complete stopped scans and environment readings on both sides. Preserve the pre- and post-run references. A threshold crossing from the waveform with uncertainty bounds supplies the horizontal coordinate. A wrong reference or disabled lane, partial log or unstable scan blocks scoring.

For each endpoint the slower of the two copies sets a method's boundary. The analysis retains censoring, overlapping levels and mixed repeats. Missing boundaries prevent a four-way choice. Report a direction only if the registered winner and its competitors separate in all three corners and all clear the instrument and monitor limit by the preregistered margin. Compute regret against the best available alternative using worst-case bracket endpoints. Report clocked idle and enabled-minus-idle differences per pair with propagated uncertainty. Retain negative differences. Any operator archive still needs external evidence of device, trace and freeze provenance before admission to a physical dataset.
