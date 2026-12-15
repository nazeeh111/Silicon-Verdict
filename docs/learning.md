# Learning from discrepancy

SV1's route model and the physical model answer separate questions. The former learns the difference between a depth ratio and an FPGA routing estimate. The latter is an untrained model for a future **two-edge** device trial. It accepts complete raw archives through the [replay checks](../bench/archive.py). The computed unit tests, illustrative numbers and phase sweeps are ineligible for device fitting.

The [matched-die experiment](../bench/crossover/) has a different endpoint and analysis. It studies a selected bit with two position assignments and retains whole-word faults separately. Its reports never enter the SV1 fitting interface. A comparison of the two layout responses on one die does not create two independent training examples.

### Physical prediction record

One JSON record binds a macro to its measurements. Use the schema `sv-physical-v1`, evidence `asic_prediction`, endpoint `two_edge_period`, a new `run_id`, the exact `gds_sha256`, a short `process` identifier and one role from `original`, `calibration` or `prospective`. Include `plans`, a list of approved plan-file SHA-256 digests. Use dictionaries with string keys 2 through 13 for all of the following.

- `lanes` gives the implementation identifier. `task` gives the stable function and width identifier. `design_sha256` hashes the canonical source for that implementation, independent of wrapper and placement. A pair must share identity.
- `periods_ps` is the positive setup requirement per lane from **extracted** static timing, including modeled uncertainty and skew. Preserve enough digits for strict ordering.
- `features` records each lane's critical logic stage count (`logic_stages`), fraction of path delay attributable to interconnect (`wire_fraction`), peak path fanout (`fanout`) and signed capture-minus-launch clock arrival in picoseconds (`clock_skew_ps`). Preserve the original report and extraction method.

Freeze metadata, provenance, plans and exact prediction bytes with a public commit or independent timestamp **before** testing. The code checks integrity and membership. A digest alone cannot establish chronology or that a trace came from an instrument. Use globally unique physical die labels across laboratories, preserving the same die ID when transferring a device. Use one run per die and condition, with distinct condition IDs for rechecks. Do not count the same device twice. Restrict training and evaluation to the same declared condition and process domain. Report conditions separately.

### Analysis and a later test

```sh
python3 -m bench.study evaluate prediction.json die-runs/* --out comparisons.json
python3 -m bench.study fit calibration.json calibration-runs/* --out model.json
python3 -m bench.study predict model.json next-layout.json --out next-freeze.json
# Publish next-freeze.json and its hash before acquiring the held-out observations.
python3 -m bench.study evaluate next-freeze.json new-runs/* --out prospective.json
```

The learner fits log period correction with equal weight per die, then equal weight over eligible observations for that die. Its loss is half the squared distance to each measured log-ratio interval, plus 0.005 times squared coefficient norm. A correction already inside an interval incurs no data penalty. Inputs are an intercept, log(1 + stages) / 4, wire fraction, log(1 + fanout) / 4 and clock skew divided by predicted period. The small convex problem uses full-batch gradient descent with a Lipschitz step bound. A bank with a missing or censored replica contributes no fit cases. Report exclusions and potential bias from losing slow or fast designs. Three distinct informative dies are a feasibility minimum. They are far too few for a process-wide performance claim.

Prospective inference rejects reused GDS, run IDs, source digests and task labels. Freeze a genuinely new task bank, including all competing candidates, with the model and original predictions. The corrected rule ranks corrected periods and is evaluated alongside the uncorrected timing predictor. Compare paired effects and uncertainty per die and task. Evidence of improvement requires replication and representative test coverage. No silicon model is supplied with this release.

### Cross-project replay

For different generated task pairs use the [two-vehicle reader](../bench/lineage/). It binds both project identities, the clock definition, device enrollment, true plan and external document bytes, and replays the fit before scoring a later campaign. The original two routed examples have no complete six-lane bank clear of control limitations. All sample learning records are software fixtures.
