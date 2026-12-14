# Did the same circuit win again?

Use a single layout per roster. Each enrolled die appears once under each planned condition. Every run uses the same registered commands, firmware, catalog and procedure. A die is the pair of lot ID and device ID. Its laboratory must stay fixed. Condition labels must refer to distinct voltage and temperature targets. The reader checks a common sweep, guard, repetition count, energy setup and forecast within each condition. A physical declaration binds the final geometry and interface throughout.

These checks establish consistency with supplied records. They cannot establish where data came from, whether a device ID identifies a distinct die, or when a digest became public. No result from this reader is eligible for automatic training, public competition credit or device operation.

## Exercise a six-device roster

Use a fresh directory in the repository root or in `operator/` in a review kit.

```sh
python3 -m bench.panels.cohort exercise build/cohort
python3 -m bench.panels.cohort check build/cohort "$(cat build/cohort/roster.sha256)"
python3 -m bench.panels.cohort score build/cohort "$(cat build/cohort/roster.sha256)" \
    "$(cat build/cohort/outcomes.sha256)" > build/again.json
cmp build/again.json build/cohort/report.json
python3 -m unittest bench.panels.test_cohort
```

The [artificial rig](practice.py) assigns six virtual devices to two environmental settings. The exercise includes one declared absence and a retained third-pulse fault. Ten records complete. Each of the two test IDs has two unchanged winners, two switches and two unresolved cross-condition comparisons. For the hotter reference draw, two strict reversals among five resolved cases give 40%. The unknown sixth case expands the range for all six to 33.3–50%. Those values are deliberate test patterns.

## Freeze and audit a new study

1. Apply [the capture requirements](README.md) and obtain all relevant approvals independently. Prepare `plans/RUN/plan.json` and `plans/RUN/procedure.txt` for every enrolled run under a fresh campaign directory. The folder name must equal the plan's `run_id`. All devices and conditions must be registered before recording anything. No software example values qualify as instrument settings.
2. Run `python3 -m bench.panels.cohort freeze CAMPAIGN`. The roster contains all plan hashes, the experiment grid, and a fingerprint for each reader and scoring module. Publish that exact roster and its SHA-256 before testing. An independent reviewer should retain the timestamped external copy.
3. Run `python3 -m bench.panels.cohort check CAMPAIGN ROSTER_SHA256` before acquisition. Use the previously published plan hashes and the qualified adapter contract to record into `raw/RUN/`. Leave a failed recording in place. Never overwrite its run ID.
4. Prepare `outcomes.json` with exactly the fields in the example below. Supply one entry per run. For `complete` use the final chain digest from collection. For `absent` keep the reason code and no raw directory. For `interrupted` retain the partial files and use `python3 -m bench.panels.cohort interrupted CAMPAIGN/raw/RUN` to compute their inventory. A completed recording cannot be marked interrupted. Failed attempts with an unreadable header require investigation and cannot be certified by this procedure. Give reviewers the original instrument records and the explanations behind all missing data.
5. Publish the raw directories and outcomes file with independent hashes. Use `python3 -m bench.panels.cohort score CAMPAIGN ROSTER_SHA256 OUTCOMES_SHA256`. The scorer replays each complete run against its plan, requires inventory agreement and rejects hidden or unlisted raw directories. Keep reports for the base, exchange and product layouts separate.

```json
{
  "schema": "sv-registered-outcomes-1",
  "roster": "<published roster SHA-256>",
  "results": {
    "D1": {"kind": "complete", "end": "<capture SHA-256>"},
    "D2": {"kind": "interrupted", "reason": "clock_error", "inventory": "<partial inventory SHA-256>"},
    "D3": {"kind": "absent", "reason": "sample_missing"}
  }
}
```

## What counts toward the answer

The [estimator](estimates.py) separates task group, methods, witness sampling rule and condition. A strict comparison needs the same order in two neighboring copy pairs. A failed forecast screen is ineligible. A screened vector is still visible even when the device is absent. Censored, mixed, nonmonotone, overlapping, missing and failed records never become wins. For R strict reversals and N strict decisions among E eligible test–die combinations, the observed conditional fraction is R/N and the range with arbitrary unresolved outcomes is [R/E, (R+E−N)/E]. Zero denominators give no estimate.

The separate worst-copy loss averages endpoint bounds over the estimable rows and reports their count. Nothing is imputed for missing rows. A change of predicted winner between conditions does not establish a change of observed winner. The paired table checks the identity of the inferred winner in each strict comparison.

Resampling retains all observations from a selected die. The descriptive sensitivity analysis makes 5,000 fixed-seed draws, resampling dies **within each observed lot and lab** at fixed stratum sizes. It reports the empirical 2.5% and 97.5% quantiles of the resolved fraction only if each group has at least five dies with resolved cases and at least 95% of the draws have a denominator. The leave-one-die-out results and missing-data bounds are useful even when the percentile interval collapses or is suppressed. The sampling model assumes exchangeable dies within the observed groups. It does not represent variation across future lots, tools, processes or design families. Energy remains in the per-run reports with both uncertainties and no attribution to individual lanes.
