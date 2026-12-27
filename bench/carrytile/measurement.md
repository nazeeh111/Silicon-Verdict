# Rehearse a two-lane measurement without a device

**HOLD.** This protocol records a future comparison of two circuits on one chip at one condition. There is no hardware driver enabled by default. The supplied fixture creates artificial waveforms and deliberately flips bits. Its answers exercise the analysis. There are no hardware measurements in the fixture or in the [one-tile release](https://github.com/nazeeh111/Silicon-Verdict/releases/tag/one-tile-v1).

## Reproduce the exercise

Use a new directory from a fresh checkout, with Python 3.12 or later. No dependencies beyond the standard library are needed.

~~~sh
python3 -B -m bench.carrytile.fixture build/tile-rehearsal
python3 -B -m bench.carrytile.collect \
  build/tile-rehearsal/plan.json build/tile-rehearsal/raw \
  --plan-sha256 bcad66193568134d2b661e7fc6407d1b3f0fd53b702259ff57a3e4d5375d3f60 \
  --receipt a6f0ade1784704cd8a622c9ef6cf3fce7c08cdb450fce2180cf805eb4432d1e1 \
  --out build/tile-rehearsal/replayed.json --rows build/tile-rehearsal/rows.jsonl
cmp build/tile-rehearsal/report.json build/tile-rehearsal/replayed.json
python3 -B -m unittest -v bench.carrytile.test_capture
~~~

The default run includes two reference captures, 40 slow controls and 160 sweep events. The 202 events give two planted agreements and two reversals among the four targeted settings. One reference comparison remains unresolved. Every synthetic outcome is known to the author of the fixture. File hashes identify the uncompressed data and schedule. Compression headers can differ by host.

## Compare three preloads on the same device

An optional matched protocol compares the original inputs, the [byte optimizer](preload/) and the [selected-bit optimizer](targets/). To reproduce the synthetic comparison, use a fresh directory.

~~~sh
python3 -Bu -m bench.carrytile.fixture build/preload-rehearsal --paired
python3 -Bu -m bench.carrytile.collect build/preload-rehearsal/plan.json build/preload-rehearsal/raw \
  --plan-sha256 6ee2dfeb469e10e589ed5735f1dd43f9ebfdedbcac513c3155a20b2edfef5e31 \
  --receipt 5de7b439578a7b19145944cd4736e070ed1967a5bc520cc477b41e646d2b41e1 \
  --out build/preload-rehearsal/replayed.json --rows build/preload-rehearsal/rows.jsonl
cmp build/preload-rehearsal/report.json build/preload-rehearsal/replayed.json
python3 -Bm unittest -v bench.carrytile.test_paired
~~~

Set `preload_comparison` to `original_coupled_applied` in the configuration before freezing to select this schedule. Omitting the field preserves the earlier protocol. All physical prerequisites below still apply. The paired pretest includes both operand table hashes and the hash of every command stream. For each chosen target, it records whether the expected value differs from the value already stored before launch. The target bit and static prediction use the same earlier paths for all three arms.

At each input, branch, period and repetition, run the three preloads consecutively in a seeded order. Reverse that order for the next repetition. Rotate the starting position for subsequent pairs so all six permutations appear in six repetitions. Fresh resets and all four control combinations apply to each choice. With the fixture settings there are 60 command streams, 120 guards, 480 sweep events and two independent references. A full 198-input panel with four periods and two repeats would require 23,762 events. Use a fresh pretest for each device and condition. The number of repetitions never increases the number of chips.

The [analyzer](paired.py) reports the three ordered contrasts. A shift is the later policy minus the earlier one in the stated list, irrespective of the randomized acquisition order. Pair observed successes and failures by period and repetition. The lane counts use physical order. Period shifts and the change of the two-method gap use named implementations. A gap shift is bounded by subtracting the worst opposing endpoints. Preserve open bounds and abstain on contradictory sweeps. If both preloads are identical, `same_operands` marks a repeat control. The flag `retention_alias` means at least one selected bit could keep its old value undetected. The score still describes the returned data. No causal explanation of the fault or physical delay follows.

An optional rail comparison subtracts the two active-minus-inhibited contrasts including all trials. Its instrument interval carries four times the single-window allowance. The rail covers the full instrument. The fixture deliberately changes the artificial current by input choice and plants opposite lane thresholds. Its four targeted settings show an order change between `applied` and `original`. The single sampled reference setting is unresolved. No such reversal has been measured on hardware.

## Test complementary preloads

This mode uses the two [frozen inputs](complement/forecast.md) and the existing four commands per setting. Each adjacent pair shares one planned period, branch and repetition. The next repetition reverses their order. The plan requires an even number of repetitions. The standard 202-event and 602-event plans have unchanged bytes.

~~~sh
python3 -Bu -m bench.carrytile.fixture build/complement-rehearsal --complement
python3 -Bu -m bench.carrytile.collect \
  build/complement-rehearsal/plan.json build/complement-rehearsal/raw \
  --plan-sha256 27141bfe79122540f4d8d5a0a37f9f2f9f1092a4805a91dbb8c0c9f437c0d07c \
  --receipt 64a13f95d916b099cc08543ed60148ffd1a3832befabf89a4d5a34c458446af2 \
  --out build/complement-rehearsal/replayed.json --rows build/complement-rehearsal/rows.jsonl
cmp build/complement-rehearsal/report.json build/complement-rehearsal/replayed.json
python3 -Bu -m unittest -v bench.carrytile.complement.test_capture bench.carrytile.test_paired
~~~

This is a synthetic run with 402 events. Two independent timing references bracket 80 slow guards and 320 samples. On active additions the artificial instrument retains result bits 30 and 31 below known thresholds. There are 20 selected positions counting both branches and lanes. Across all repetitions, 160 bit checks have a visible before-and-after contrast and 160 can alias a retained value. The fixture plants 32 detectable mismatches. At setting 253 the neural lane's addition bit 31 has six mismatches on the first input and none on the other. On the second input the preloaded bit already equals the correct answer.

For a new pretest set `preload_comparison` to `complementary_pair` in the configuration. The measurement program currently accepts the six original layout identifiers and their exact circuit digests. The two density-transfer layouts have different physical timing evidence despite two reused names. Do not substitute either for the original. The [gate replay](complement/) covers those additional layouts separately.

The [analysis](complement/capture.py) reports each input and each selected bit separately, including ties and absent targets. In `policies` the selected endpoint retains the logical readout `decision`. Use `qualified_decision` and the corresponding `counts` when interpreting retention. They withhold a directional claim unless every selected bit on both lanes changes on that same input and the measured intervals support the order. The `contrasts` section includes word shifts, matched failures and optional whole-rail differences. It never pools the two input thresholds. The complement exposes a single retained bit that persists across both tests. An input-dependent failure can still escape.

The normal device restrictions and integration requirements below apply. Do not reuse these synthetic hashes or settings for hardware.

## What is predicted

Use [the planner](protocol.py) to choose a layout and one timing library corner. For the two lanes, it reconstructs the slowest strictly supported result bit or tied set in the original [common-input data](../../asic/carrytile/common-results.md). Read address follows physical lane order. The signed forecast always subtracts the second named method from the first in the primary pair, including on the exchange layout. Times in this record are integer femtoseconds. Gaps within 50 ps receive no directional prediction. A missing strict path remains missing. No measured boundary is used to select the predicted bit.

Four targeted trials use the all-zero A family, both launch directions and 31 or 32 propagating low bits. The remaining 194 active addition settings in the finite panel have a deterministic hash order independent of their scores. Select the first `sample_count` entries before testing. This order samples the designed panel. It has no population weight for random chips, other processes or arbitrary operands. At its largest the panel covers all 792 control settings. Preserve the targeted and reference groups separately.

Every active addition is paired with bypass and two inhibited controls. An inhibited control keeps the initial carry. Each repetition shuffles blocks of input and period, then shuffles the four commands inside the block. The seed fixes both orders. The sweep is bracketed by guard runs over every command and independent timing references. A new run uses a new directory. There is no deletion or selective retry of invalid attempts.

## Freeze before acquisition

1. Obtain the actual integrated design, signoff reports, device and laboratory access, reviewed operating limits and a calibrated instrument. The example settings and the library corners provide no safe voltage, temperature or pulse specification. The project requires explicit approval before any purchase or submission.
2. Prepare a settings document using the keys in `build/tile-rehearsal/config.json`. Replace all example values and use `operator_declaration` as the source. Supply separate, reviewed files named `integrated.gds`, `interface.md`, `calibration.pdf`, `timing.rpt`, `signoff.md` and `procedure.md` in a private evidence directory. Include package, carrier, board and die identifiers, source clock and independent witness, bandwidth and timebase uncertainty, threshold and bus latency, full supply and temperature envelopes, grounding, shutdown and recovery procedures. If energy is included, document the measured rail, time alignment, current probe, integration window and uncertainty budget. Otherwise use JSON null for energy.
3. Run `python3 -B -m bench.carrytile.protocol settings.json pretest.json --documents evidence`. The program binds the hashes, registered block, estimand, commands and stopping rule. It cannot check the contents of a signoff or calibration report. Obtain human review of the linkage between the integrated and reference layouts. Predictions from a changed implementation require a new protocol. Do not expose confidential fabrication files.
4. Publish the exact allowed pretest bytes and digest on GitHub before observing any device output. Keep a dated independent record of the public revision and authorization. Compare that digest at capture and replay. File dates, a self-declared UTC timestamp and a digest alone do not prove publication or sequence.
5. A laboratory adapter can implement `isolated()`, `isolate()` and `record(ordinal, action)` for [the recorder](collect.py). Review and qualify it on a safe surrogate first. Set its `source` to `operator_declaration`. Pass the published plan path and digest, a fresh output folder, the adapter and evidence directory to `collect.collect`. No such adapter is invoked by the command-line reader. Stop on the first invalid observation. The recorder requests isolation in a cleanup handler even on failure. The operator must verify physical shutdown. Retain the raw folder, returned receipt digest and native instrument files. Publish an appropriate redacted record after review.
6. Repeat replay with `--documents evidence` and the externally recorded digests. Repeat for every declared device and operating condition. This reader labels even correctly formed operator data as unauthenticated. Require independent inspection of calibration, publication, native files and provenance before any physical claim.

## Adapter and acquisition contract

Each action is either a separate reference pair or a numbered trial. Trial `steps` encode [the driver](../../firmware/tile_capture.py) as lines of five hexadecimal digits. The high digit is twice reset-n plus an edge flag. The other four digits are command and data. Hold the clock low for read steps. Apply the reset and preload at the qualified slow rate. Arm twice. Then capture a single aligned trace spanning the entire first scan, both pulses at the requested spacing and the entire second scan. Do not convert a generator setpoint into an observation. The independent scope must resolve unwanted clock excursions over that entire window.

The adapter returns `(csv_bytes, environment)` for the current ordinal. The environment has exactly `time` (UTC in `YYYY-MM-DDTHH:MM:SSZ` form), `voltage_mv` and `temperature_c`. Source-specific acquisition records stay with the raw traces. The replay rejects a broken hash chain, changed prediction, out-of-range environment, stale calibration, missing attempt or surplus record.

The [scope reader](scope.py) expects ASCII CSV on one clock and bus timebase. Each sample contains the following columns in order.

~~~text
time_ps,clk_mv,ena,rst_n,op_hex,data_hex,sample,out_hex
~~~

* A reference has only the first two columns. With energy enabled, append `vdd_mv,current_ua` on every non-reference sample. Times must increase without a gap exceeding the declared resolution. Preserve the actual decimal timestamps.
* The enabled and reset-n signals remain one. Record command, input and output as two uppercase hexadecimal digits. Record the physical read strobe as `1` only at the sampled instant and `0` otherwise. There is one marker at each read position, including two distinct markers at the turnaround address 1A. Do not fill this column from the expected answers.
* Each scan visits 00 through 1A and back. Check settling and hold margins. Require a continuously qualified low clock during the scans and a single C1 interval carrying AD in between. The common [waveform reducer](../trace.py) checks voltage, spacing, threshold ambiguity, four crossings, plateau durations and the measured period interval. It integrates rail power with interpolated boundaries if requested.
* The pre-bank checks the preload and arm state. Both scans must repeat exactly. The post-bank checks the reserved addresses, operand, carry history, settings, token, surplus count and status. For guards and inhibited controls, require the entire bank. At active levels preserve every lane error mask and every bit of the possibly nonuniform reference. A reference bitmap has no independent time scale.

## Reading the analysis

A lower period is better. For a given endpoint, a failure at a period inside `[L,U]` gives a conservative lower limit L on the minimum passing period, under a deterministic monotone threshold assumption. A success gives an upper limit U. The intersection across levels gives an enclosure. All-pass and all-fail sweeps remain one-sided. Mixed repeats, contradictory levels, overlapping periods and unsupported target bits preclude a fitted threshold. The original trials and their per-level frequencies remain available.

For bounds `[L1,U1]` and `[L2,U2]` the signed difference lies in `[L1−U2,U1−L2]`. Declare an order only when the interval excludes zero. For the chosen method, subtract the alternative and clamp each end below at zero. This gives a bound on the period penalty of the choice. A missing upper bound stays open. The primary endpoint fails if any preselected bit is wrong. Assess the entire word and the bypass separately. The intervals bound instrument uncertainty under the stated model. They are not confidence intervals for the chip population.

Rail energy is integrated in a fixed time window anchored at the measured first edge. Subtract the matched inhibited observation within each block and retain both success and failure counts. The mean carries an instrument allowance of twice the declared per-window uncertainty, without a reduction for repeat count. This is a whole-instrument contrast that includes the control and storage circuits. No per-lane or isolated-adder attribution is possible from the shared rail.
