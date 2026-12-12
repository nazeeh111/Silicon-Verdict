# Four one-bit decisions on the AREA 0 probe

[Design and study](../asic/toggle.md) · [Published orderings](../characterization/toggle/transfer.md) · [Exact lock](../characterization/toggle/lock.json) · [Implementation](toggle.py)

Use this only for the one-bit perturbation layout identified in the lock. No equipment is connected or controlled. A point in this experiment is a signed **lead** from the rising input to the capture clock. Define it as the clock crossing time minus the select crossing time. An early clock samples the old word. A sufficiently late clock samples the toggled word. Use the measured sweep rather than converting the lead to frequency.

## What is fixed

Each trial uses two copies each of Direct and its competitor. UI0 toggles A bit 0 at command 0xff. The selected arithmetic bit differs between the old and new result. Both stimulus words and the target bit are fixed. Lanes 0, 1 and 14 are controls. The complete result, including the edge count, is retained at every observation.

The [MicroPython transaction](../firmware/phase_controller.py) applies one reset edge and six programming and priming edges. It then requests one externally generated capture. Bring-up, channel limits, exclusive ownership, calibration, a common scope time base, a verified low idle clock, safe power isolation and lab authorization must all be handled by the actual site. The compiled operations stop at the adapter boundary. This code has no GPIO assignments, programmer calls, or default limits.

## Offline verification now

```sh
python3 -m unittest bench.test_toggle bench.test_phase bench.test_phase_stream -v
```

The toggle fixtures exercise a strictly signed order, disagreement between copies, a reversal, overlap and censoring, a word fault outside the selected bit, command and counter failure, a bad waveform and attempts to reclassify test data. Synthetic observations remain test-only. They never enter the hardware results explorer.

## Future run after approval and independent qualification

Use a fresh directory per die and condition. All file paths in this example are placeholders for the independently reviewed lab records.

```sh
python3 -m bench.toggle bind settings.json procedure.pdf freeze.json > freeze.sha256
python3 -m bench.toggle compile freeze.json > operations.jsonl
```

Commit and independently timestamp the freeze, digest, calibrated procedure, declared trial count and admissible envelope **before** touching a device. Keep the digest with a separate operator. Check that the device was produced from the exact GDS. Confirm the pin levels and pulse at the relevant board planes on a surrogate first. Supply the plan and schedule to an approved adapter. The lab must record its applied states and raw simultaneous scope samples. Interleave grid points using the prescribed order on each repeat. Retain both control brackets and both calibration records.

The settings JSON contains only the following fields.

* Use unique pseudonyms in `run_id`, `lab_id`, `lot_id`, `device_id` and `condition_id`.
* Provide the nominal `voltage_mv` and `temperature_c`, allowable `tolerance_mv` and `tolerance_c`, and positive measurement uncertainties `u_mv` and `u_c`. Log the actual voltage and temperature on every non-calibration event.
* Include `grid_ps` as increasing integer offsets and `early_ps`, `late_ps` as separate bracketing offsets outside the grid. Include a fixed integer `seed` and `repeats` of at least two. The selected prediction, chosen GDS and four changed-bit tests are filled from the published lock. Treat a limited grid as a potential source of censoring.
* The `scope` object names an instrument ID and calibration validity window. Provide separate channels named `select` and `clock` with the plane, threshold, delay correction and uncertainty, plus swing limits, sample spacing, mandatory guard and pulse widths, deskew and jitter, measured spread limit, maximum offset error, calibration reference and drift. Exact field names and consistency rules are in [check_grid](phase.py). Fixture values are deliberately artificial.

Raw input is newline-terminated UTF-8 JSON. The first row follows `header(freeze, digest)` in [toggle.py](toggle.py). Every subsequent row is one scheduled observation with the original event array, UTC timestamp and simultaneous `samples` of [time in ps, UI0 in mV, clock in mV]. For non-calibration events include `voltage_mv`, `temperature_c` and the complete `dut` result of the firmware transaction. Keep instrument files, calibration curves, logs, pin traces and private operator records with independent hashes. Store unsuccessful attempts, including any partial stream.

```sh
python3 -m bench.toggle replay freeze.json observations.jsonl procedure.pdf \
  --published "$INDEPENDENT_DIGEST" > report.json
```

The reducer checks the deployment identity, order, count, early and late words, echo and duplicate reads, control lanes, drift, and raw signal shape. It separately brackets failure of each target bit and failure of the entire byte. Disjoint intervals with the same strict sign in both copies are required for agreement or reversal. An overlap, conflicting copies, a missing boundary or a nonmonotone curve cannot resolve an ordering. A control failure rejects the sweep. Preserve it as an invalid attempt.

The per-copy opportunity cost is expressed in additional picoseconds of lead. For chosen interval [a,b] and alternative [c,d], the range is [max(0,a−d), max(0,b−c)]. A relative period ratio would be inappropriate for a signed offset. No code here authenticates a human operator or device. A lab upload remains operator-declared until the raw files and test provenance have been independently checked.
