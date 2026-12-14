# Measuring two consecutive edges

The [firmware](../../firmware/feedback.py) and [archive checker](protocol.py) separate a preflight error, a bad clock, a reference failure, a wrong arithmetic byte and an incorrect **target bit**. A sweep of this bit cannot measure the maximum operating frequency of the chip. All test-device data currently in this repository are simulated.

## Rehearse without any equipment

Run these commands in the repository root. In the DSP review ZIP, run the first three commands from `operator` instead.

```sh
python3 -m bench.feedback exercise example --layout two
python3 -m bench.feedback compile example/plan.json example/exercise.txt --published "$(cat example/pin.txt)" > replay.jsonl
python3 -m bench.feedback replay example/plan.json example/exercise.txt example/raw --published "$(cat example/pin.txt)"
python3 -m bench.feedback.windows
python3 -m unittest bench.feedback.test_windows bench.feedback.test_capture
```

The fixture contains **53 artificial scope files**, two calibration captures, six guard trials and 45 randomized test bursts. It includes one copy disagreement, one reversal and one matching decision by construction. It exercises a separate-rail integral using invented currents. None enter a physical score or learner. A failed trial remains in `raw`. To repeat, choose another output directory.

## What has to be true before a physical trial

First resolve the [fabrication and access conditions](../../characterization/access-and-cost.md). The fixed [six profiles](profiles.json) bind the source macro, stimulus, two copy pairings, selected bit and initial decision. Reconstruct those identities on the final integrated geometry, verify actual stimulus and readback, recalibrate references, repeat timing and obtain explicit operating review. A changed selection or pairing needs a new profile and study. The host hashes opaque integration records. It cannot verify their contents or chronology on its own.

Prepare an operator settings JSON using the keys in `acquire.settings`, replacing **every fixture value**. Include separate run, laboratory, condition, lot and globally unique device pseudonyms. Set a calibrated environment, 2 or more repeats, a seed, a strictly increasing integer ps grid and a slower guard. The scope calibration includes its identifier, UTC validity, allowed input range and high, low and reference limits, uncertainties and sampling bound. Disable energy with JSON `null` unless a separate rail, baseline, full integration window and uncertainty have been qualified. The total rail integral does not identify lane energy.

Supply an approved procedure file and an integration JSON containing `integrated_gds_sha256`, `post_integration_forecast_sha256` and `interface_sha256`. Each identifies the exact reviewed file. This tool grants no operating authority. Publish the files that can lawfully be shared and the plan hash with an independent timestamp before any powered trial.

```sh
python3 -m bench.feedback bind settings.json procedure.txt integration.json plan.json
python3 -m bench.feedback compile plan.json procedure.txt --published "$FROZEN_SHA256" > commands.jsonl
python3 -m bench.feedback replay plan.json procedure.txt raw --published "$FROZEN_SHA256" > decision.json
```

Compile is inert. An authorized operator must provide a calibrated interface implementing `acquire.collect`. Its `environment` returns measured millivolts, degrees Celsius and a UTC timestamp. `calibrate` returns independent reference trace bytes. `adapter(event)` provides exclusive control and implements begin, slow, read, pair and isolate. `pair(47,A,period_ps)` must hold the input, command and enable throughout the burst, stop low and return a scope CSV containing both clock pulses and idle intervals. Record at the relevant clock path and quantify transfer through the carrier and mux. The procedure and rig are responsible for physical limits, emergency isolation, traces on crashes and any hardware-specific interlocks. There is no port discovery.

**Why a scope is mandatory.** At count 001 the monitor must carry a one to count bit 1. A later transition from bit 1 to bit 2 detects a third pulse. The latter is slower on the DSP macro in all three views. If that capture is late, three pulses can return 0xA3. The [adverse test](../../asic/recurrence/monitor.py) injected that error into intact routed gates. Carrier traces must independently resolve extra and runt pulses. A digital count cannot qualify a waveform.

## How the result is computed

* Every burst has a slow, fresh preflight of the preload and all three edge counts. Reset, reload and check all bytes again. Apply exactly two edges without reads between them. Read every byte twice while stopped. Require echo A, both XORs B, count 0xA3 and stable values. Control failures make the run incomplete. Save raw bytes before validating the burst.
* A hash chain binds the event order and measured environment to the plan. Every CSV uses columns `time_ps,clk_mv`. With qualified rail capture append `vdd_mv,current_ua` to non-calibration traces. The [shared parser](../trace.py) checks time order, sampling, threshold ambiguity, actual pulse widths, swing, idle intervals and environmental limits. It brackets rising-edge separation with sampling and timebase uncertainty. A digest cannot prove provenance or prevent a malicious rewrite of the entire archive.
* Under a deterministic threshold model a failed trial implies a lower bound and a pass implies an upper bound. Use the greatest lower bound from failures and least upper bound from passes. Overlapping levels, inconsistent repeats, nonmonotonic outcomes and one-sided censoring get no signed cost. Each two-copy decision requires agreement. For a chosen lane with bracket [L,U] and comparator [l,u], excess period is bounded by [max(0,L−u), max(0,U−l)]. Report the frequency of errors at each setting, separately by device and environment. Repeated bursts are not independent dies.
* Hardware files remain `declared_asic_data` with unverified origin. Preserve original files, proof of custody, setup photographs and instrument exports under the approved lab policy. Independent review of the complete integration and measurement record precedes any scoring. No declaration alone can promote a result into a silicon claim.

## How many clock settings?

[Window calculations](windows.json) are **model diagnostics**. In each corner the winner's upper period requirement and the reference ceiling must be below a test setting, and the loser's lower requirement above. Check half-duty pulse widths separately. Each interval is open and shrinks by the assumed path radius plus any acquisition allowance on each side. To cover every model, corner and copy, use the minimum set of points hitting all remaining intervals. A different setting may cover each comparison.

On a 1 ps grid with a 25 ps path radius and zero additional error, the three supported adder layouts require 6, 7 and 6 settings respectively. The DSP study requires 5. A 10 ps extra allowance raises the DSP count to 6. At 15 ps it leaves an empty interval. A disjoint subfamily proves the lower bound for each feasible case. An independent subset dynamic program checks the result and the best attainable reserve at the minimum cardinality.

This grid is never sent to hardware automatically. It covers hypothetical ordering opportunities, with no guarantee of a shared interval, safe operating level, failure or detectable difference on a real chip. Guards, repeated sweeps on both sides of a threshold, real uncertainty and calibration remain essential.
