# Acquisition contract v1

Use [the guide](README.md) for board setup. Generate a software-only example with `python3 -m bench rehearse build/bench/example`. Inspect its JSON files for field types and its raw stream for record shape. **Fixture values are deliberately artificial.** A lab must supply its own physical limits and evidence. [Validation code](model.py) is normative.

## Frozen inputs

Use UTF-8 JSON objects, finite numbers, unique keys and SHA-256 of **exact file bytes** in lowercase hex. Identifiers begin with an ASCII letter or digit and continue with letters, digits, dots, underscores or hyphens, up to 96 characters. Use anonymous lab and device IDs for public archives. Separate private records from releasable evidence.

* The prediction object contains `schema="sv-physical-v1"`, `evidence="asic_prediction"`, `run_id`, `gds_sha256`, `lanes` and `periods_ps`. Both maps use decimal string keys 2 through 13. Values are candidate names and positive periods, respectively. Preserve the full process, vector, lane and model context in the signed record. The fixture parser accepts a separate `sv-fixture-v1` format. A fixture cannot arm the hardware CLI.
* The plan contains `schema="sv-plan-v1"`, `condition_id`, target `voltage_mv` and `temperature_c`, symmetric `tolerance_mv` and `tolerance_c`, `vectors` as unique four-byte A0,B0,A1,B1 transitions, an increasing `sweep_ps` of at least two positive integers, a longer integer `guard_ps`, positive integer `repeats`, unsigned 64-bit `seed` and a distinct `energy_lanes` list. Set it to `[]` for timing only. At least one output must toggle in each arithmetic and control family over the corpus. Verify target path sensitization separately.
* The setup contains `schema="sv-setup-v1"`, `evidence="asic_silicon"`, `lab_id`, `device_id`, `lot_id`, `carrier_id`, `sdk_id`, the frozen `run_id`, `gds_sha256`, `prediction_sha256`, `plan_sha256`, `firmware_sha256` for `firmware/sv_board.py`, `bridge_sha256` for the reviewed local instrument adapter, `procedure_sha256` and `calibration` below. Bind the setup digest to the signed study record. Verify the operator, loaded board code, chip identity, documents, and independent timestamp externally. Software verifies byte consistency.
* The procedure binds the exact carrier, schematic, limits, test points, pin loading, clock ownership and emergency inhibits, calibration reports and expiration, reference standard, probe settings, source and instrument IDs, temperature sensor site, soak criteria, rail, approval, software revisions and uncertainty budget. Document instrument bandwidth, jitter, skew and how the reference plane maps to the chip. For automated acquisition include the complete dependency lock. The procedure is checked by digest during capture. Preserve it separately with the underlying evidence.

### Calibration fields

| Keys inside `calibration` | Meaning |
|---|---|
| `id`, `valid_from`, `valid_until` | Evidence ID and UTC validity, ISO `YYYY-MM-DDTHH:MM:SSZ`, exclusive end |
| `min_period_ps`, `min_high_ps`, `min_low_ps` | Approved setup limits, including the board and clock distribution |
| `min_clock_mv`, `max_clock_mv`, `low_max_mv`, `high_min_mv`, `threshold_mv`, `u_clock_mv` | Qualified waveform envelope, logic plateaus, threshold and positive vertical half-width |
| `max_sample_ps`, `u_ps`, `tolerance_ps` | Largest acceptable sample gap, positive interval error beyond sample and threshold ambiguity, and total permitted deviation from a requested period |
| `u_mv`, `u_c` | Positive bounds on reported rail and temperature observations including sensor and drift terms |
| `reference_ps`, `reference_u_ps` | Period and positive uncertainty of a separate reference source, measured on the same channel before and after |
| `energy` | `null` unless enabled. Otherwise specify `rail`, negative `start_ps` and positive `stop_ps` relative to the first rising-edge midpoint, and positive single-integration bound `u_pj` including trigger, alignment, aperture, numerical, rail and current errors |

Do not infer bounds from an instrument display's least significant digit. Use independent calibration and preserve the stated coverage or worst-case assumptions. The reference interval must overlap its qualified range. This gross check cannot replace calibration.

## Sequence and adapters

The scheduler brackets all repeat blocks with slow guards for every transition in forward and reverse order. Within a repeat it sorts the vector × period grid by a seeded SHA-256 key. Optional energy pairs are randomized separately, with matched quiet and active observations adjacent. Preserve [the scheduler version](model.py).

The host starts the explicitly named Python adapter as a subprocess. Use only a reviewed program. Archived data never chooses executable code. Exchange one compact JSON object per line over stdin and stdout. Flush every reply. Logs use stderr. Echo the request `id` in every reply. Timeout, malformed replies and extra or missing edges abort acquisition.

| `op` and additional request fields | Required action and reply fields besides `id` |
|---|---|
| `begin`, `setup_sha256`, `procedure_sha256` | Confirm matched setup, inhibit the source. Return `state="isolated"` |
| `reference`, `side`, `path`, `period_ps` | Capture independent reference pair with ASIC clock isolated. Save the CSV. Return `state="isolated"` |
| `single`, `step` | After firmware readiness, deliver one slow rising edge and return low. Reply `state="low"`, `edges=1` |
| `pair`, `kind`, `lane`, `period_ps`, `path` | Deliver one two-edge burst, capture and close the CSV before replying. Return `state="low"`, `edges=2`, measured `voltage_mv`, `temperature_c` |
| `isolate` | Inhibit and disconnect the driver. Confirm `state="isolated"` and exit |

A reference request includes `side="pre"` or `"post"`. The pair `kind` is `pre`, `timing`, `post`, `active` or `quiet`. Lane −1 means broadcast. Ensure the reference standard is never injected into the device by a connection change. An interlock must also work if the adapter crashes. The [manual adapter](manual_adapter.py) asks an operator to perform and attest each action, including saving digitizer exports. Those acknowledgments alone cannot establish clock fidelity.

The board line protocol is `SV1 TAG COMMAND`. The host sends `hello` and verifies `ready tt_um_silicon_verdict`. Each `trial A0 B0 A1 B1 LANE` produces `edge N` requests with N from 0 to 7. The host acknowledges `ack N` only after confirming a low clock. Steps 0–6 each request a single pulse. Step 7 requests the pair. A `raw` reply carries the JSON byte record. Finish with `stop` and expect `stopped`. No automatic retries of a pulse command are safe.

## Replay and data products

Export unsmoothed ASCII CSV with header `time_ps,clk_mv` for every reference and timing observation. For power observations use `time_ps,clk_mv,vdd_mv,current_ua` with coincident corrected samples and current positive into the load. Keep the original instrument files and conversion method. Time is relative to a local trigger, strictly increasing. Include baseline before and after both pulses and the entire power window. Keep clipping, rise-time, calibration and integration-convergence checks with the procedure.

Threshold crossings are bracketed by definite low and high samples outside the vertical uncertainty band. For rising-edge brackets [a,b] and [c,d], the delivered interval is [c−b−u, d−a+u] where u is `u_ps`. The [trace reducer](trace.py) rejects ambiguous excursions, wrong pulse counts, runt pulses, out-of-range swings, incomplete windows and unqualified period or environment intervals. It cannot detect a glitch missed by the instrument or prove the clock at every register.

At most one sample may lie within the threshold uncertainty band at each transition. Its neighbors must be on opposite sides. For the two highs and all three low regions, the reducer requires a continuous sequence of samples whose uncertainty intervals lie entirely beyond the respective high or low limit. The first-to-last span minus `u_ps` must meet the declared minimum width. A return to the plateau after an interruption is rejected. These conservative acceptance checks also apply to both independent reference captures. A refusal is an instrument or waveform problem and gives no device timing result.

A run directory contains the exact plan and setup, `traces/NNNNNNNN.csv` by zero-based index and `raw.jsonl`. Each canonical line has `previous` equal to SHA-256 of the preceding line including LF (64 zeroes initially), and `data`. Header `sv-raw-v1` binds the plan, setup and frozen predictions. Observations store `index`, `utc`, `event`, `trace_sha256` and, except references, sensor readings and `dut`. An event is `["reference", side]` or `[kind, repeat, vectorIndex, requested_ps, lane]`. DUT fields are `vector`, `lane`, `before`, `after`, `again`, `diag`. The final `sealed` count covers all observations including references. Publish a signed copy of the raw file digest and original trace archive. An internally consistent hash chain alone cannot prevent substitution.

The verified timing CSV has this header

```text
evidence,prediction_sha256,plan_sha256,run_sha256,lab_id,device_id,condition_id,voltage_mv,temperature_c,lane,status,fail_lower_ps,pass_upper_ps,trials,errors,invalid_trials
```

Temperature and voltage columns identify the target block. Measured values are retained per trial. `run_sha256` hashes the entire raw stream. Empty bounds are unknown. See [status meanings](README.md#interpret-the-archive) before ranking. For energy, retain the signed paired contrast, uncertainty, original row indices and all status flags.
