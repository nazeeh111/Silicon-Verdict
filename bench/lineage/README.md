# Can a correction trained on one chip be tested on another?

[Plan](plan.md) · [Two placed designs](implementation/screen.json) · [Software example](implementation/fixture/lineage-demo/) · [Counter experiment](intervention.md) · [Lab protocol](../README.md)

**No physical result.** The enrolled devices and measurements in the example are artificial. Both layouts use internal practice entries and previously studied functions. Neither is eligible for fabrication, competition scoring or evidence of generalization. The real-layout screen below explains why the illustrative fixture data could not be used to qualify these two layouts.

The [four-tile timing check](outline/response/history/builds.md) follows a separate subtraction input through two timing builds and two resistance models. A new [sampling calculator](sampling/) tests whether a proposed digitizer could verify the clock budget. It accepts no live instruments and cannot authorize hardware.

## What the two original layouts permit

The [first](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49249651693) and [later](../../benchmark/rehearsal/) designs each contain two tasks. In a bank, direct inference, a conventional implementation and the practice graph each appear twice. The words “first” and “later” refer to their roles in this rehearsal. The second design was actually implemented earlier. Each [original report](implementation/implementation.json) is an ASIC estimate. The [device report](implementation/devices/) covers the first design's original GDS.

| Task | Smallest candidate period minus control period | Lanes without 50 ps clearance |
|---|---:|---|
| A + B | −965.490 ps | 2, 3, 4, 5, 6, 7 |
| 3A + 5B | −557.511 ps | 8, 9, 11, 12, 13 |
| A − B | −15.444 ps | 5 |
| 5A + 7B | −296.005 ps | 10, 11, 13 |

For each lane take its minimum gap across three library corners with the command held at 0xd0. A ±25 ps allowance on both estimates requires a gap strictly above 50 ps. There is no completely clear six-lane bank on either original macro, even at radius zero. The counter could fail before the candidate. This screen alone prevents a complete fit on these layouts. Passing it on another design would still require input exercise, a delivered pulse pair, working controls, valid records and independent review.

## Does changing the counter help?

The [controlled replacement](monitor/README.md) clears the same six-lane static screen in all four tasks at an assumed ±25 ps per estimate. Three of eight revised contrasts also have a common order across copies and corners. The original practice forecasts and cohort stay fixed. [Explore the limiting controls](https://nazeeh111.github.io/Silicon-Verdict/controls/) before drawing conclusions about speed.

The [limiting path test](exercise/) shows how individual witnesses can fail to exist jointly. The [four-lane input comparison](period/) retained 32 baseline choices. A [separate control model](pulses/) added eight and found two shared timing openings. The [interactive replay](https://nazeeh111.github.io/Silicon-Verdict/readout/) covers all 40 probes. The [next experiment](aperture/plan.md) challenges the assumption that missing a guarded setup time predicts an incorrect bit. The [old and new bit comparison](stored/) checks early arrival and late setup together. Four of eight inputs pass without added reserve, and none passes with 250 ps on both sides. The [footprint study](outline/) keeps the selected inputs fixed.

## Rebuild the original calibration source

The [roster](roster/roster.json) binds 34 generator inputs at [b4474d9](https://github.com/nazeeh111/Silicon-Verdict/commit/b4474d92f0cad05f39cec7f82931f20d5d4c435c). Later product credits expanded the root notice. The [isolated rebuild](../../manufacturing/calibration.py) uses the [original notice](original/NOTICE) only for this practice vehicle, verifies all 34 hashes before invoking its generator, then checks every generated member and the exact vehicle receipt. The current repository keeps all credits. Run `python3 -m manufacturing.calibration --sources` to check the inputs or `python3 -m manufacturing.calibration --stage build/first-example` to rebuild in a new directory and exercise the byte oracle. The generic competition generator still requires an exact match to its own committed roster.

## Replay the evidence

Use a fresh checkout with Python 3.12 or later. No software here accesses lab equipment.

```sh
python3 -m bench.lineage.audit
python3 -m bench.lineage.physical
python3 -m manufacturing.calibration_devices --check
python3 -m unittest bench.lineage.test_replay bench.lineage.test_screen -v
bash bench/lineage/rehearse.sh
python3 -m bench.lineage.audit --example build/lineage-demo
```

For the source records, add `--fetch` to the first two commands and the device check. In an offline Git bundle checkout use `--raw` for the first two. The [independent path reader](endpoints.py) parses the placed flops and checks 392 endpoints in both min and max reports, held and unrestricted, at each corner on both designs. It recovers the worst pins from the printed slack. The [original Linux job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49251429825) and a local Mac run gave the same bytes for four rehearsal files, including the sealed forecast. The [saved data](https://github.com/nazeeh111/Silicon-Verdict/tree/4940db21d17afd59eac19caa3783b8e6fd7004b7/audit) include both exhaustive logic results.

The artificial training cohort includes three present devices contributing 12, 12 and 6 intervals and one absent device. An absent test device and a missing bracket leave two complete subtraction decisions and three weighted-sum decisions. The fixture intentionally favors different policies. Its periods, features and control eligibility are invented to test the analysis. They have no relation to the actual timing entries above.

### What changed in the clock reader

The [original software run](implementation/fixture/lineage-demo/) is frozen. It predates the checks for ambiguous threshold reversals, uninterrupted logic plateaus and guards with strictly separated tolerance intervals. The two old practice builds use the [original reader files](../../benchmark/rehearsal/original/) for byte-level reproducibility. Do not use those historical readers to qualify new recordings.

The [updated exercise](implementation/fixture/qualified/) repeats the same artificial inputs. The audit pins both versions and compares all fitted values, uncertainty intervals, choices and outcome fields. The changed reader hashes propagate through the model, prediction, setup and raw journal. The two complete subtraction and three complete weighted-sum decisions are unchanged. The current command above compares a new replay with this second version.

The [current exercise](implementation/fixture/exact-clock/) uses decimal timestamps and the same artificial stimulus. The audit checks all three versions. Only the timing reader and the hashes that depend on it changed between the second and third runs. The [translation tests](sampling/clock.md) reproduce a false acceptance and a false rejection by the earlier arithmetic. Requalify the time base and recompute the plan digest before using a different reader. Historical records stay frozen.

## Record a future study

Start with two accepted, externally verified projects. Use [the competition procedure](../../benchmark/bench-guide.md) and [measurement contract](../protocol.md). Keep device identity and evidence review separate from this offline calculation. Place no identifying material in a public submission.

1. Each study directory contains a `vehicle.json`, a `layout.json`, one `plan.json` and a `runs/` directory. Only the training runs are needed for fitting. The later study must use a new task pair, canonical source digests, rostered devices, vehicle, layout and run ID in the same process and condition. For a physical study the accepted vehicle is the original pre-build declaration. Bind the actual integration through the separate release documents.
2. Use the [prediction fields](../../docs/learning.md) and the mappings returned by `reader.identity`. Declare `role` as `calibration` or `prospective`, `enrolled` as sorted pseudonyms, `controls` as a dictionary of per-lane veto reasons and `clock_threshold_mv` as the common calibrated crossing definition. Store the original approved procedure, reaffirmation and signoff bytes in `procedure.bin`, `reaffirmation.bin` and `signoff.bin`. Bind each by its corresponding `*_sha256` in the layout. Commit the layout and plan hashes independently before data collection.
3. Each present device has one directory under `runs/` named after its enrollment. Retain its exact plan and setup, hash-chained raw records and per-event traces. A missing directory stays in the denominator. A damaged archive stops scoring. The reader requires distinct arithmetic responses against all alternative tasks, echo, XOR and count at preload and capture. This catches degenerate vectors. It cannot prove physical identity. Keep failed attempts and operator explanations outside the sealed trial folders.
4. Supply both layout digests from the witnessed record. Publish the model and prediction bytes and the printed prediction digest before opening any later result. The digest demonstration in `rehearse.sh` has no independent timestamp. Replace the variable names below with paths and hashes from the real study.

```sh
python3 -m bench.lineage freeze "$TRAIN" "$TARGET" "$SEAL" \
  --calibration-sha256 "$CAL_HASH" --target-sha256 "$TARGET_HASH"
# Only after a witnessed freeze, an authorized acquisition and an independent review
python3 -m bench.lineage score "$TRAIN" "$TARGET" "$SEAL" \
  --calibration-sha256 "$CAL_HASH" --target-sha256 "$TARGET_HASH" \
  --published "$PUBLISHED" --out "$NEW_REPORT"
```

The fit uses equal weight per informative device and squared distance to complete log-period intervals. It records the recomputed gradient and a convergence diagnostic. The checker reconstructs all training events and requires identical forecasts before reading target runs. Strict replica agreement and the cost of picking by the slower copy answer separate questions. For each cost box, both policies share the same realized costs and best competitor when bounding their regret difference. Leave-one-device-out means condition on complete banks. They do not account for selection bias, shared instrumentation, lot effects or physical aliasing. Neither software nor an uploaded archive can authorize a device test.

## Offline calibration package

The [second build](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49249656955) used the same revision as the first. [80 of 96 files](implementation/reproduction.json) match byte for byte. All others agree after the specified metadata normalizations, including the GDS dates and SPEF export date. The original block has four standalone density violations despite passing ten shuttle macro prechecks. Both schematic mutations were localized in the [transistor study](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49252055115). There is no approved hardware.

```sh
python3 -m manufacturing.calibration --repeat --fetch
python3 -m manufacturing.calibration --out build/calibration-review
cd build/calibration-review
unzip -q silicon-verdict-calibration-practice.zip
shasum -a 256 -c SHA256SUMS
python3 verify.py --recover reports
make -C source/test
(cd source && python3 chip_score.py self-test && python3 -m bench.rtl)
```

On a disconnected full bundle checkout omit `--fetch`. The archive retains the two original submission-format ZIPs, both complete build inventories and 28 additional analysis files. Its checker verifies the SHA-256 digests and reconstructs 220 report paths from a shared content store. Verify the outer archive against a trusted release before executing any bundled code. No modified fill stream belongs in this kit.

## Density and integration

The [first control layout](implementation/devices/drc.json) violates M2.j, M3.j, M4.j and TM1.c in the full standalone deck. Its original M2 coverage is 14.0852%. Using the [stricter IHP parameter files](../../manufacturing/density/conservative.md) with 2 µm minimum width and 600 nm gap, the new [grid bound](implementation/diagnostic/density.json) caps coverage at 32.629% even before considering many integration constraints. Against a 35% requirement, that rules out this class of fixed-block local repairs.

Under the [manual's smaller rectangle and gap](../../manufacturing/density/plan.md), a separate copy adds 4,352 rectangles. M2 reaches 37.00247%, M3 reaches 37.00735%, M4 reaches 37.00078% and TM1 reaches 32.01548%. The [full tool replay](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49254856962) reports zero markers and identical hierarchical device results, including both deliberate failures. Removing the one 278,528-byte insertion recovers the original GDS. A Mac run recovered the exact Linux rectangle list.

Run `python3 -m manufacturing.calibration_fill` to check published summaries and `python3 -m manufacturing.calibration_fill --fetch` to also reconstruct both streams in memory. Use `--raw` in the offline bundle. A new `--geometry` run needs C++17, KLayout Python 0.30.14 and a fresh build directory. Follow the [pinned workflow](../../.github/workflows/calibration-fill.yml) to repeat full DRC and LVS.

This result does not settle which integration rule applies. Do not substitute that copy for the original kit or apply the old timing, power or interconnect predictions to changed metal. Resolve the policy with the integrator and requalify the actual assembled design before any physical commitment.
