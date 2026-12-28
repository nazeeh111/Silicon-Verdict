# Learning from discrepancy

SV1's route model and the physical model answer separate questions. The former learns the difference between a depth ratio and an FPGA routing estimate. The latter is an untrained model for a future **two-edge** device trial. It accepts complete raw archives through the [replay checks](../bench/archive.py). The computed unit tests, illustrative numbers and phase sweeps are ineligible for device fitting.

The [matched-die experiment](../bench/crossover/) has a different endpoint and analysis. It studies a selected bit with two position assignments and retains whole-word faults separately. Its reports never enter the SV1 fitting interface. A comparison of the two layout responses on one die does not create two independent training examples.

### Physical prediction record

One JSON record binds a macro to its measurements. Use the schema `sv-physical-v1`, evidence `asic_prediction`, endpoint `two_edge_period`, a new `run_id`, the exact `gds_sha256`, a short `process` identifier and one role from `original`, `calibration` or `prospective`. Include `plans`, a list of approved plan-file SHA-256 digests. Use dictionaries with string keys 2 through 13 for all of the following.

- `lanes` gives the implementation identifier. `task` gives the stable function and width identifier. `design_sha256` hashes the canonical source for that implementation, independent of wrapper and placement. A pair must share identity.
- `periods_ps` is the positive setup requirement per lane from **extracted** static timing, including modeled uncertainty and skew. Preserve enough digits for strict ordering.
- `features` records each lane's critical logic stage count (`logic_stages`), fraction of path delay attributable to interconnect (`wire_fraction`), peak path fanout (`fanout`) and signed capture-minus-launch clock arrival in picoseconds (`clock_skew_ps`). Preserve the original report and extraction method.

Freeze metadata, provenance, plans and exact prediction bytes with a public commit or independent timestamp **before** testing. The code checks integrity and membership. A digest alone cannot establish chronology or that a trace came from an instrument. Use globally unique physical die labels across laboratories, preserving the same die ID when transferring a device. Use one run per die and condition, with distinct condition IDs for rechecks. Do not count the same device twice. Restrict training and evaluation to the same declared condition and process domain. Report conditions separately.

### Analyze one SV1 condition

Use the [cohort reader](../bench/cohort.py) for the original SV1 functions, `add` and `fir35`. Give each command the complete set of runs for **one condition**. The first command evaluates the extracted predictions. The second fits a correction from a separately declared calibration campaign.

```sh
python3 -m bench.cohort evaluate prediction.json die-runs/* --out comparisons.json
python3 -m bench.cohort fit calibration.json calibration-runs/* --out calibration-report.json
```

The reader checks the recorded condition ID, voltage, temperature, both tolerances and clock crossing threshold. Two runs with the same condition name and different thresholds fail the check. Die labels must be unique even when letter case differs. The calibration report includes the fitted coefficients and the number of usable intervals for every supplied die, including zero. Keep a separate enrollment list to account for absent dies. The lower-level `bench.study` commands remain available for historical replay and can pool conditions if used directly.

The learner fits log period correction with equal weight per die, then equal weight over eligible observations for that die. Its loss is half the squared distance to each measured log-ratio interval, plus 0.005 times squared coefficient norm. A correction already inside an interval incurs no data penalty. Inputs are an intercept, log(1 + stages) / 4, wire fraction, log(1 + fanout) / 4 and clock skew divided by predicted period. The small convex problem uses full-batch gradient descent with a Lipschitz step bound. A bank with a missing or censored replica contributes no fit cases. Report exclusions and potential bias from losing slow or fast designs. Three distinct informative dies are a feasibility minimum. They are far too few for a process-wide performance claim.

### Test a correction on new tasks

SV1's arithmetic checker expects the original two functions. Use the [two-vehicle reader and its enrollment procedure](../bench/lineage/#record-a-future-study) for a prospective comparison on different tasks. It replays the calibration archives and fits the correction itself. A saved coefficient table cannot establish the training cohort.

```sh
python3 -m bench.lineage freeze "$TRAIN" "$TARGET" "$SEAL" \
  --calibration-sha256 "$CAL_HASH" --target-sha256 "$TARGET_HASH"
# Publish the sealed model, prediction and printed digest before acquiring test observations.
python3 -m bench.lineage score "$TRAIN" "$TARGET" "$SEAL" \
  --calibration-sha256 "$CAL_HASH" --target-sha256 "$TARGET_HASH" \
  --published "$PUBLISHED" --out prospective.json
```

The reader binds both project identities, plans, clock definition, device enrollment and external documents. It rejects reused GDS, run IDs, source digests, task labels and enrolled die IDs. Compare the corrected and extracted choices on the same die and task. Evidence of improvement requires replication and representative coverage.

The original two routed examples have no complete six-lane bank clear of control limitations. All sample learning records are software fixtures. Run `python3 -m unittest bench.test_cohort bench.test_study bench.lineage.test_replay` to exercise the checks offline. No silicon model is supplied with this release.
