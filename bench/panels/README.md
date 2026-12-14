# From a gate witness to an auditable capture

Use this directory for the [two compiler assignments](../../asic/deployment/) and [programmable product](../../asic/product/). For the older two-tile DSP design use [the original reader](../feedback/). **No measured data, operation approval or approved electrical settings are supplied.** The example is an offline software test with deliberately imposed errors.

## Try it

Run in Python 3.12 or later, starting at the repository root or at `operator/` in an unpacked review kit. Choose a fresh output directory. The following commands operate on files only.

```sh
python3 -m bench.panels menu base > base.json
python3 -m bench.panels exercise mask demo
python3 -m bench.panels compile demo/plan.json demo/procedure.txt "$(cat demo/pin.txt)" > check.jsonl
cmp demo/commands.jsonl check.jsonl
python3 -m bench.panels replay demo/plan.json demo/procedure.txt \
    "$(cat demo/pin.txt)" demo/raw "$(cat demo/digest.txt)" > check.json
cmp demo/analysis.json check.json
python3 -m unittest bench.panels.test_panels
```

For the whole menu run `python3 -m bench.panels.rehearsal --generate all-cases`. This writes about 150 MB and compares all regenerated action sequences and analyses with the [versioned digests](rehearsal.json). Drop `--generate` to audit the resulting directory again. From the full repository only, `python3 -m bench.panels.catalog` rederives the [menu](catalog.json) from the routed-logic checks. A copied review kit has the authenticated menu without requiring the entire research repository.

| Layout | Registered vectors | Example events | Independent stopped readout |
|---|---:|---:|---|
| `base` | 27 | 476 | Three program pairs with two replicas per program |
| `exchange` | 27 | 476 | Same commands, swapped logical locations |
| `mask` | 548 | 9,333 | Method pairs at particular launch and result bits |

In the DSP menu 24 commands are reference draws and three were selected after model screening. The multiplier menu uses the first gate witness at each supported position. These are different sampling schemes. One program pair can have many witnesses. Counting those as independent circuit designs would inflate the sample size. The two placements of the DSP programs share a source set.

The default exercise uses three commands. Its deliberately assigned thresholds give one agreement, one reversal and one disagreement between copies. The chosen orientation is always the first method for this test. The signed model margins in the catalog refer to a separate analysis. Never treat any of these scripted outcomes, artificial voltages, times or currents as evidence about a chip.

## Prepare a real experiment

1. Resolve the [engineering holds](../../characterization/access-and-cost.md) and retain the final integrated geometry, pin map, package and board identities, routed timing reports, independent control analysis and qualified instrument procedure. Operation requires separate access and authorization. Final device limits, fixture bandwidth, current isolation and reference accuracy must be established from the approved setup.
2. Use the field names in `demo/settings.json`. Supply unique lot, device, lab, experiment and condition identifiers, numeric operating limits with uncertainty, a qualified calibration interval and its reference, an increasing grid, a slower guard, repeats, seed and sorted unique test IDs. Set `calibration.energy` to `null` unless a rail and calibrated integration window are available. Retain the source certificates and independently inspect them. Never reuse the fixture values.
3. Supply an integration JSON with `macro_gds_sha256` equal to the original catalog stream hash, plus distinct SHA-256 values for `integrated_gds_sha256`, `interface_sha256` and `timing_report_sha256`. Include a `comparisons` object with exactly one entry per selected ID. Each entry gives a named `winner` from the menu, `lower_separation_fs` and `lower_control_fs`. The two margins are integer lower bounds on the winner's advantage and the headroom over other limiting control paths. Use the worst compared copy, qualified corner and clock uncertainty. A margin of 50,000 fs or less vetoes order and regret. Document how the bounds were derived in the timing report.
4. Hash [the canonical forecast](plan.py) over that declaration, operating condition, selections and catalog. Record the result as `post_integration_forecast_sha256`. Publish both the forecast and the plan hash in a timestamped, immutable project record *before* testing. The following commands create the files. They perform no publication or I/O to devices.

```sh
python3 - <<'PY'
from pathlib import Path
from bench.model import digest, dumps, loads
from bench.panels.plan import forecast_bytes
config = loads(Path("settings.json").read_bytes())
declaration = loads(Path("integration-input.json").read_bytes())
data = forecast_bytes(declaration, config)
with Path("forecast.json").open("xb") as out:
    out.write(data)
declaration["post_integration_forecast_sha256"] = digest(data)
with Path("integration.json").open("x") as out:
    out.write(dumps(declaration) + "\n")
PY
python3 -m bench.panels bind settings.json procedure.txt plan.json --integration integration.json
```

The plan fixes the firmware, catalog, procedure, design, vectors and condition. A declaration is a claim by its operator. This software cannot establish that named inputs really exist, attest to hardware, or prove the time of publication. Independent verification of original files and identities is essential. Both source classes remain excluded from automatic training and leaderboard promotion.

## Adapter contract and recording

A qualified rig implements `source`, `environment()` returning (millivolts, degrees Celsius, ISO UTC to seconds), `isolated()`, `calibrate(period_ps)` returning independent reference CSV bytes, and `adapter(event)`. Use `archive.collect(rig, plan_path, procedure_path, published_plan_digest, new_raw_directory)` with paths from `pathlib`. This requires an external adapter. No serial port, programmer or instrument is opened by the public commands.

* The adapter follows [the DSP firmware](../../firmware/matched.py) or [the multiplier firmware](../../firmware/mask.py). `begin()` acknowledges exclusive ownership and a stopped low clock as `ready_low`. `slow(release, command, value)` performs one preparation transfer. `read(address)` returns one unsigned byte while stopped. `pair(command, value, period_ps)` holds the command and data, applies the qualified pair and returns the complete captured waveform in bytes. `isolate()` must return `isolated`, including on a failed scan. The fixture must independently enforce isolation on errors, loss of communications or loss of power.
* Calibration precedes and follows the run. A slower guard brackets every selected vector set. The seed fixes the order within each repetition. All vector and period combinations occur once per repetition. Each preflight checks the prepared state and one, two and three slow steps. Every paired read checks both post-burst scans and independent control bytes. Each scan and trace hash is flushed to the journal before validation. A failure never gets a successful footer. Preserve partial directories as failed attempts.
* The ASCII CSV starts with `time_ps,clk_mv`. When energy is enabled the sample, guard and zero-input traces append `,vdd_mv,current_ua`. Reference traces always have two columns. Supply the complete pre- and post-pulse idle windows. The [trace reader](../trace.py) bounds both threshold crossings, verifies idle level and pulse widths, and rejects ambiguous, extra, missing, under-sampled or off-grid pulses. It cannot recover an excursion missed by the instrument. Establish analog bandwidth independently.
* Publish the final digest and raw archive separately. An independent reviewer must obtain both hashes from the public record. The command above reads adjacent example files for convenience. The chain detects changes relative to trusted hashes. Rewriting every local file and its hashes would defeat a purely local check.

The entire guard-period tolerance interval must exceed the longest sample-period tolerance interval. At each crossing the reader permits at most one sample in the voltage uncertainty band, bounded by opposite levels. Each of the three low regions and two highs must include one uninterrupted qualified plateau that meets the minimum duration after timing uncertainty. These rules cover reference, guard, sample and baseline traces. Keep ancillary files outside `raw/`. The collector writes a completion record only after replaying all events with the proposed final digest.

## Interpret the output

`failed_bytes` covers every output error. `target_misses` covers only the specified bit in the four compared lanes. Other mismatches remain visible. Thresholds use observed period intervals, with failure at smaller periods and success at larger periods. An all-pass or all-fail series is censored. Overlapping levels, inconsistent repeats and nonmonotonic responses remain distinct from bracketed estimates. The simple threshold interpretation presumes a repeatable monotone boundary over the tested range.

A strict order needs disjoint intervals and the same orientation in both neighboring copy pairs. The separate worst-copy comparison takes the maximum lower bound and maximum upper bound of each method's two copies. If the selected method has interval [a,b] and the alternative [c,d], its excess required period is bounded by [max(0,a−d), max(0,b−c)]. No midpoint substitution is made for unresolved observations.

Energy is the trapezoidal integral of the specified rail power in a fixed window, expressed in pJ. An additional zero-input run at the same nominal period and repeat gives a reference. Subtraction carries both absolute integration uncertainties. Preserve the actual periods and compare differences only where the protocol justifies a common baseline. Negative results are allowed. Both terms include the clock, control, loading and all active lanes. They cannot establish a per-program energy advantage.

## Exercise the firmware against RTL and routed gates

The [Icarus bench](wires.sv) drives the command, data and clock pins with the actual [firmware action sequence](wires.py). The independent arithmetic reader supplies the expected values. Every command is included. The full sequence checked 3,024 bytes per DSP layout and 140,288 bytes in the product design. Those 146,336 bytes agree between the two stages. Both views reject three deliberate errors per layout, a missing pulse, an extra pulse and an incorrect expected preload value. These tests use waits for settled logic. They do not annotate timing or model metastability.

The [retained records](readback/) store one compressed trace per layout after exact comparison of the two views. Check them with `python3 -m bench.panels.readback`. For new runs from the full repository use Icarus with the pinned model files. The first invocation can fetch missing public objects.

```sh
for key in base exchange mask
do
    python3 -m bench.panels.wires "$key" "build/pin-check/$key" --fetch
done
python3 -m bench.panels.readback --directory build/pin-check
```

An unpacked review kit includes its own Verilog models and routed gates. Run `wires` and `readback --layout` only for its listed design. Use a new output directory.

For multiple devices or temperatures, [freeze a cohort before collecting data](cohorts.md). The scorer keeps disagreements between copies, uncertain intervals and missing devices visible. It also distinguishes an actual change of winner between environments from a change of forecast.

## Share a multiplier acquisition across several targets

Choose a single [tested schedule](../../asic/compaction/README.md) for a new experiment. Without `--suite`, earlier command sequences and the individual target catalog are unchanged. With `--suite` the example includes the whole specified schedule. Here are the [complete software exercises](shared.json) with five periods, three repetitions, two guards for each command, 15 zero-input references and two calibration events.

| Selection | Acquisitions per repeat and period | Logical tests | Example events | Read bytes per RTL or gate firmware run |
|---|---:|---:|---:|---:|
| Original with `--all` | 548 | 548 | 9,333 | 140,288 |
| `deduplicated` | 236 | 548 | 4,029 | 60,416 |
| `position` | 46 | 548 | 799 | 11,776 |
| `directed` | 182 | 1,978 | 3,111 | 46,592 |

```sh
python3 -m bench.panels menu mask --suite position > positions.json
python3 -m bench.panels exercise mask run-46 --suite position
python3 -m bench.panels replay run-46/plan.json run-46/procedure.txt \
    "$(cat run-46/pin.txt)" run-46/raw "$(cat run-46/digest.txt)" > replay-46.json
cmp run-46/analysis.json replay-46.json
python3 -m bench.panels.rehearsal --shared --generate test-all-schedules
python3 -m unittest bench.panels.test_compression
```

Each `profile.groups` entry maps one command ID to its assigned target IDs. The command ID is the lexicographically first selected ID with that pair of operands. In a command list `targets` shows the entire grouping. For a sample, `target_misses` maps every assigned ID to its own missed lanes. The event has one waveform, one interval and at most one rail integral and baseline subtraction. The reader fails closed if a control byte, repeated scan, target set or group identity differs. It never infers per-target energy.

In an operator plan, use `suite` in the settings and specify the sorted `selected` list of logical IDs. All profiles are reconstructed from the binding. Each ID still needs its own integration prediction. The ensemble of selected IDs, suite, catalog hash, environmental condition and hardware bind the forecast. To preserve every originally registered word, choose `deduplicated`. For `position`, suffix `-cover` identifies a reassignment. For `directed`, `-d01` for instance denotes an input rising from zero and a result falling from one. Each recording needs its own public plan digest. Never count two logical results from one event as independent devices or waveforms.

To repeat the circuit checks offline, run the following from the project with the pinned IHP models and evidence objects available, or from the multiplier kit's `operator/` directory with Icarus. Omit the simulation step and `--directory` to check only the bundled observations.

```sh
for suite in deduplicated position directed
do
    python3 -m bench.panels.wires mask "build/short/mask-$suite" --suite "$suite"
    python3 -m bench.panels.readback --suite "$suite" --directory build/short
done
```
