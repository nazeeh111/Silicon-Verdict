# Does the same method win when its two positions change?

Measure the two fixed assignments on **one integrated die**. The primary observation is the ordered pair of winning method names on the same test and die under one condition. A change of forecast and a change of winning method are separate events. The observation concerns these two macros including routing, location, clock, preload, local variation and any measurement differences. It cannot isolate a causal effect of location.

**No device was observed.** There is no qualified dual integration here. Either two-tile macro alone, two chips each containing one assignment, two slots on unrelated shuttles or an FPGA result cannot supply this pairing. Use the [single-layout reader](../mixed/) for unpaired runs. Do not reinterpret any artificial value below as a permitted clock, voltage or temperature.

## Rehearse the entire protocol offline

Run with Python 3.12+ from the repository or the operator directory of a matching mixed kit. Use an unused directory. The SHA-256 strings printed by `exercise` are local rehearsal receipts. A real experiment needs independently posted commitments.

```sh
python3 -m unittest bench.crossover.test_crossover
python3 -m bench.crossover exercise trial
roster=$(python3 -c 'import hashlib;print(hashlib.sha256(open("trial/roster.json","rb").read()).hexdigest())')
end=$(python3 -c 'import hashlib;print(hashlib.sha256(open("trial/outcomes.json","rb").read()).hexdigest())')
python3 -m bench.crossover inspect trial --roster "$roster" > inventory.json
python3 -m bench.crossover score trial --roster "$roster" --outcomes "$end" > replay.json
cmp trial/replayed.json replay.json
```

Six virtual dies each have two layouts in two artificial environments. The fixture changes the faster method on even devices when the assignment changes. It also changes the faster method in the second condition. It omits one odd die's mixed run and injects a third reference pulse on an even die's swapped run. The chain must stop on that pulse. The comparison retains both failures. A test deletes the footer from a successful recording and checks that it cannot be reported as an interruption.

| Artificial condition | Resolved pairs | Switch | Same | Unresolved | Switch fraction over all six |
|---|---:|---:|---:|---:|---:|
| base | 5 | 2 | 3 | 1 | 2/6 to 3/6 |
| hot | 5 | 3 | 2 | 1 | 3/6 to 4/6 |

The apparent change from 2/5 to 3/5 switches comes entirely from different missing dies. On the four dies resolved in both conditions the counts are 2/4 and 2/4. None changes its switch status. Allowing the missing outcomes to vary gives [0, 1/3] for the hot minus base switch-rate difference over all six. The `paired_assignment_changes` field computes these contrasts on the same die and command. It keeps eligible incomplete pairs in the bounds.

Twenty-two of the 24 planned runs are complete. Each complete run contains 18 events, including two independently injected reference traces. Each method's two copies share a clocked-idle trace within a triplet. The injected first-minus-second rail difference lies in [−0.306, −0.106] pJ. It tests accounting only. No output from this exercise is eligible for training.

## Freeze before any acquisition

1. Follow the [integration and metrology requirements](../mixed/README.md). Secure the access, equipment and separate approvals first. Commit the protocol, eligible population and any exclusions before inspecting measurements. Include every intended die across the stated lots, every environment and each selected family. Keep stable pseudonymous lab, lot and device identities. Device IDs are unique within a lot. A die cannot be registered twice under different labs.
2. Supply one plan per cell in the complete die × condition × family × layout table. Store `plans/RUN/plan.json`, `procedure.txt` and the exact `integration/` files beside it. Keep settings, acquisition code and scratch files outside that directory. The plan must be created with `bench.mixed bind ... --integrated`. All runs share the final integrated GDS, procedure, source and catalog. Each matched pair shares calibration, commands, pulse grid, guard and repetitions. The command population stays fixed within family. Within each family and condition the monitored rail, integration window and guard must match across all dies and labs. Preserve calibration errors per run. Operating windows including tolerances must be disjoint. Document environmental order, stabilization, washout and any restrictions in the procedure.
3. Set an independent order seed before outcomes. Run `python3 -m bench.crossover freeze STUDY --seed SEED`. The command refuses a pre-existing raw directory or outcome manifest. Publish the returned roster digest, the externally reviewable commitments, study revision and this analysis. Keep restricted data with the approved custodian. The digest cannot establish existence of a suitable chip, authenticate its provenance, date a freeze or authorize operation.
4. Inspect the frozen `blocks` using `python3 -m bench.crossover inspect STUDY --roster DIGEST`. Within each lab, lot, condition and family, first layout is balanced up to an odd die. Follow the recorded `sequence`. Each pair must occupy a separate time interval on its die. Preserve at least one whole UTC second between successive recorded runs on it. Separate setup, trace acquisition and scoring roles where practical. Keep predictions unavailable to the operator.
5. Only after authorization and independent fixture qualification, provide the real adapter to `bench.mixed.reader.collect` for each run, using the externally committed plan pin and `STUDY/raw/RUN`. Replay uses the exact frozen software. Each raw directory holds `events.jsonl` and the unedited scope traces. Keep interruptions and omissions. Do not retry under the same run ID or silently swap dies. Register any future cohort separately.

## Publish outcomes and replay

Keep the raw directory even if empty. Use schema `sv-crossover-outcomes-1` in `STUDY/outcomes.json`. Its only other keys are `roster` with the frozen digest and `results` with every run name exactly once. Each value has the form below.

| Kind | Additional required fields | Evidence |
|---|---|---|
| `complete` | `end` | Final recorder digest, including all scans, ordered traces and footer |
| `interrupted` | `end` and `reason` | Inventory hash of the partial chain and trace files |
| `absent` | `reason` | No raw directory for the run |

Compute an interruption hash with `python3 -m bench.crossover partial STUDY --run RUN --roster DIGEST`. This binds a structurally intact prefix to its header, schedule and trace identities. A torn log, a withheld complete recording or unknown files fail admission. Retain such evidence intact for independent adjudication. Every event preceding another recorded start must pass the isolation, environment, waveform and scan checks. A failed last event remains in the archive. A prefix alone cannot prove why recording stopped. Report operator deviations separately. Publish the outcome file digest before interpreting results, then run `python3 -m bench.crossover score STUDY --roster DIGEST --outcomes END` with both externally supplied hashes.

## Interpret a report

- Compare the selected bit on both positional pairs using the registered forecast, calibration screen and measured brackets. Both copies must yield the same strict order. A word failure, a disagreement between copies and a changed winner are different outcomes. Preserve unresolved, screened and missing runs. No threshold imputation.
- Take the slower copy of each method and subtract the second method's period from the first. Bound the gap by opposite interval endpoints. Report its change in the order swapped minus mixed. Across conditions use `b` minus `a` in the reported lexical order. Regret is the positive part of forecasted winner minus competitor. Interval means refer only to estimable rows. Per-layout forecast errors and errors in predicting a switch have separate denominators. Forecasting the same winner twice can predict no switch correctly while missing both winners.
- Report targets, reference draws, probability samples and enriched cases separately by family and condition. Keep order counts. The resolved fraction is conditional. For `r` switches among `n` resolved and `e` eligible observations the unconditional bounds are `[r/e,(r+e−n)/e]`. Bootstrap and leave-one-out calculations draw or omit **whole dies**. Use 5,000 seeded draws within each lab and lot only with at least five resolved dies in every stratum. The percentile interval describes variability conditional on this catalog and the represented strata. It does not cover bias from nonresponse or unobserved lots.
- Subtract each matched idle integral for absolute incremental rail bounds. For the within-triplet contrast subtract the two active integrals directly. The identical idle term cancels. Retain negative differences. The energy denominator includes every complete run with a valid energy triplet, including runs excluded by the separate timing screen. See `rail_protocol` for the rail, integration limits and guard. The value includes both copies and the shared environment at the guard period. It cannot identify per-gate energy or a timing-limit operating point.

The CLI never opens an instrument. A declared run stays an operator declaration even if all checks succeed. Every report has `origin_verified=false` and `eligible_for_training=false`.
