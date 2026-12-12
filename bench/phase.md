# Optional select-to-capture experiment

This offline planner and validator applies only to the [separately generated macro](../asic/phase.py). Keep the primary [period sweep](README.md) and all of its predictions, runs and scores separate. A phase measurement asks how much lead time an external select transition needs before one capture edge. It can probe a short interval even when repeating the clock that fast would exceed the carrier specification.

Define **Δ = clock crossing time − select crossing time**, in ps at the two declared planes. Negative Δ means the clock rose first. The interval includes differential pad, mux, distribution, routing, candidate, clock and setup effects. Changing the active layout or clock distribution requires another freeze. Never invert Δ to report frequency or use these outcomes to train the period predictor.

## Run the checks

From the checkout root use Python 3.10+ and put Icarus and `vvp` in `PATH` for the RTL test.

```sh
python3 -m unittest bench.test_phase -v
```

The test generates the optional RTL in a local temporary directory, compares 12 early/late transactions with independent expected bytes, and injects errors into synthetic traces. An unavailable simulator is reported as a skip. The fixture contains arbitrary instrument values for exercising software only. It carries `phase_fixture` throughout.

For a laboratory run, obtain and timestamp a fresh phase prediction file and procedure first. Plan before acquisition and verify the complete, immutable archive afterward.

```sh
python3 -m bench.phase plan phase-freeze.json > phase-schedule.jsonl
python3 -m bench.phase validate phase-freeze.json phase-raw.jsonl > phase-report.json
```

These commands never access hardware. A dedicated pattern controller and dual-channel digitizer must supply the raw observations. The period firmware is incompatible with this setup.

## Experimental sequence

1. Confirm the exact phase GDS, chip, board revision, mux selection, test points and approved operating limits. Use one controller with exclusive ownership of UI, UIO, reset and clock, including through start-up and handoff. Physically isolate competing drivers. Qualify bandwidth, loads, pin limits, setup/hold of commands, rise/fall time, stable input guards and core supply independently. Use [board commissioning precautions](README.md#qualify-the-setup). Freeze deskew, threshold, waveform acquisition and uncertainty settings. Record the calibrated setup and controller program in the procedure.
2. Before and after the block, isolate the chip and capture an independently known signed delay through the same probes, cables, channel configuration and reference planes. Apply the frozen deskew. Do not fit it to the measured chip outcomes. Qualify a separate negative test on stored copies by removing and doubling each edge and by changing a diagnostic byte. All must be rejected.
3. For **each** transition, assert enable, pulse reset low synchronously, release it, and send one rising clock for each of commands 1, 2, 3, 4, 5, 5 with broadcast set. Put A0, B0, A1, B1 on UI for commands 1–4, then zero for both primes. With clock stopped low, read addresses 0–15. Expect the old operands' results and count 6.
4. Keep UI at zero, set UIO to `0xff`, and allow the controls to settle. In one simultaneous capture window, drive UI[0] high exactly once and issue one complete clock pulse. Keep UI[7:1] low and UIO fixed. For early controls, the clock captures the old state before select rises. For late controls, select rises first with enough margin to capture the new state. Use generous signed offsets verified against the full path and uncertainty budget. Record both before and after every repeat block series.
5. Wait for settling with clock low and select high. Read UIO addresses `0x00`–`0x0f` without further clock edges. Require count **7**. Read `0xe0`–`0xe5` for A0, B0, A1, B1, `0x53`, `0x56`. Repeat all 16 result reads and require stability. Save every trial, including failures. Reset only for the next planned trial.
6. Repeat per die and environment. Keep simultaneous rail and sensor observations with each trial and the full instrument exports. Apply the same randomization and drift controls as the main study. A failed qualification invalidates the phase run. Retain it for diagnosis.

| Active inputs | Forward transition | Reverse transition |
|---|---|---|
| A only | (126, 1) → (127, 1) | (127, 1) → (126, 1) |
| B only | (1, 126) → (1, 127) | (1, 127) → (1, 126) |
| Both | (64, 63) → (66, 62) | (66, 62) → (64, 63) |

Each forward sum changes from 127 to 128, toggling all eight sum bits. For A only, FIR35 changes from 127 to 130 modulo 256. Check bit-level sensitization against the routed cone before interpreting a path. An unchanged output, such as echo A in the B-only test, cannot resolve a boundary. Preserve its glitches for diagnosis. Freeze any additional transitions before observing responses.

## Record contract

Use UTF-8 JSON with unique keys, finite numbers and lowercase SHA-256 hex digests of exact files. [The fixture profile](test_phase.py) demonstrates field types. The [validator](phase.py) enforces exact field sets.

**Freeze.** Use `schema="sv-phase-freeze-v1"`, `endpoint="ui0_select_to_capture"` and `evidence="asic_phase_prediction"`. Include `run_id`, phase-specific `gds_sha256`, `procedure_sha256`, `lanes` and `predicted_phase_ps` keyed by lane strings 2–13. The procedure records model, corners and the rule for aggregating vector predictions. Specify `condition_id`, target `voltage_mv`, `temperature_c`, bounds `u_mv`, `u_c`, `tolerance_mv`, `tolerance_c`, and `vectors` as four-byte arrays including the six rows above. Supply increasing integer `grid_ps`, separated negative `early_ps` and positive `late_ps`, integer `seed` and at least two `repeats`. The planner emits a randomized grid per repeat, bracketed by both controls for every transition and the reference observations.

**Scope.** The `scope` object holds `id`, `valid_from`, `valid_until` as UTC timestamps in `YYYY-MM-DDTHH:MM:SSZ` format, and separate `select` and `clock` channel objects. For each channel specify a unique `plane`, `threshold_mv`, signed `delay_ps` to subtract from recorded crossings, and positive `u_ps` and `u_mv` half-widths. Additional fields follow.

| Fields | Required meaning |
|---|---|
| `min_mv`, `max_mv`, `low_max_mv`, `high_min_mv` | Common valid voltage envelope and qualifying logic levels |
| `max_sample_ps`, `min_guard_ps`, `min_high_ps` | Maximum sampling interval, outer stable window, clock high duration |
| `deskew_u_ps`, `jitter_ps` | Residual differential deskew and unobserved jitter allowances beyond channel bounds |
| `spread_ps`, `max_error_ps` | Maximum peak-to-peak spread of observed centers at each target and allowed deviation of the full interval from target |
| `reference_ps`, `reference_u_ps`, `drift_ps` | Signed known delay, reference half-width, maximum pre/post center drift |

**Raw archive.** One LF-terminated JSON object per line. Header fields are `schema="sv-phase-raw-v1"`, the same endpoint, `evidence="asic_phase_observation"`, `freeze_sha256`, `gds_sha256`, `lab_id`, `lot_id`, `device_id`. Each observation has `utc`, the exact planned `event` tuple [kind, vector index, repeat, signed target ps], and `samples` as ordered triples [time ps, select mV, clock mV] on the same timebase. Reference rows end there. Other rows include measured `voltage_mv`, `temperature_c`, and `dut` containing `vector`, `before`, `after`, `again`, `diag`. The last line contains `observations` counting all events and `phase_sha256` of every preceding byte, including the header and line feeds. Independently publish the archive digest and retain witnessed evidence. Internal consistency alone cannot authenticate a measurement.

**Reduction.** The validator brackets threshold crossings between definite states outside each channel's voltage error band. After deskew and channel time bounds, select [a,b] and clock [c,d] imply [c−b−u, d−a+u] with u equal to residual deskew plus jitter. Both references must intersect the known-delay interval. Controls must reproduce the full old/new words. Near the aperture every lane is scored against the new result, with echo and XOR retained as separate response curves. Report overlapping levels as unresolved and preserve nonmonotonic, censored and insensitive cases. `sv-phase-report-v1` contains signed per-vector, per-lane brackets and mismatch counts. No phase report is accepted by the period archive reader.

## Controller patterns and ingestion

The [controller program](../firmware/phase_controller.py) is a portable transaction sequencer. A laboratory adapter must own all pins and use a qualified hardware timing engine. Calls to Python are never timing references. The program generates no pulses on import. It shares its pin order with the pattern compiler. Its two signed timing controls have also been exercised against simulated RTL.

```sh
python3 -m bench.phase_stream compile phase-freeze.json > controller.jsonl
python3 -m bench.phase_stream seal phase-freeze.json observations.jsonl phase-raw.jsonl \
    --lab LAB --lot LOT --device DIE --procedure approved-procedure.pdf > report.json
python3 -m bench.phase validate phase-freeze.json phase-raw.jsonl
```

The controller must start isolated. On each transaction, `begin()` confirms exclusive pin ownership, stable enable and idle-low clock by returning `ready_low`. For `edge`, `slow(reset_n, uio, ui)` applies the two byte values, waits for independently verified setup, pulses once, and waits through hold. For `read`, `read(address)` changes UIO, waits for settling and returns a byte without an edge. For `capture`, `burst(delta_ps)` holds UIO at 255, transitions UI from 0 to 1 and issues one clock pulse with the specified signed separation. It returns simultaneous scope samples. It must leave the clock low and select high through readback. The sequencer calls `isolate()` in a finally block and expects `isolated`. Use hardware interlocks independent of this software. The `calibrate` patterns require a separate known-delay reference and no chip transaction.

Preserve the original digitizer captures and the exact controller file. Export one observation per event using the schema above, without a header or final seal. Supply pseudonymous IDs. The sealer verifies the procedure digest for a real campaign, checks order, preserves every original observation byte, adds the prescribed header and trailer, and replays the result. It rejects an existing destination, including one from a failed run. A valid hash cannot prove that data came from an instrument. The independent operator should attest the source files, store calibration certificates and publish a timestamped receipt.

No adapter has been qualified on a board. Do not connect the period controller and phase controller simultaneously. The phase firmware needs a separately reviewed configuration before it can own these pins.

### Repeat-level veto

Check every repeat of each endpoint on the same stimulus. A pass with upper lead U and a failure with lower lead L > U contradict a fixed monotone threshold even when another repeat failed at the earlier level. Equality alone need not be contradictory. Previously the grouped rule could report a bracket for failure counts 2, 1, 2, 0 at well separated levels. The reducer now returns nonmonotonic for that example. Separation of requested levels and the whole-word and target-bit checks still apply independently.
