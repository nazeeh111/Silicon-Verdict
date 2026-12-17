# Five probes, one decision per assignment

This offline reader applies a single extra monitor write to the [five probes](../../asic/controlpreload/) chosen from 818 candidates. It asks whether **both** copies of a method work for **every** probe. One score concerns the selected bits. Another demands the complete arithmetic bytes. Each uses its own prediction, screen, failure boundaries and joint ranking. The [broadcast study](../fourpair/operator.md) has a different registration.

**Hardware remains on hold.** The CLI cannot run a physical acquisition or admit a result to training. Nothing here establishes safe drive levels, access to a die or pulse generation at the device. The ngspice [prospective comparison](../../characterization/monitor/plan.md) uses different observations and has a separate freeze.

## Run the synthetic challenge

Use a fresh directory, Bash and Python 3.12 or later. No dependencies or hardware are required.

```sh
d=build/witness-example
python3 -B -m bench.witness demo "$d"
roster=$(python3 -c 'import json; print(json.load(open("bench/witness/example.json"))["roster"])')
outcomes=$(python3 -c 'import json; print(json.load(open("bench/witness/example.json"))["outcomes"])')
python3 -B -m bench.witness inspect "$d" --roster "$roster" > "$d/again.json"
python3 -B -m bench.witness recipes "$d" --roster "$roster" > "$d/recipes.jsonl"
python3 -B -m bench.witness score "$d" --roster "$roster" --outcomes "$outcomes" > "$d/replay.json"
cmp "$d/roster.json" "$d/again.json"
cmp "$d/result.json" "$d/replay.json"
test "$(wc -l < "$d/recipes.jsonl")" -eq 324
```

The [expected hashes](example.json) identify only this artificial example. The simulated adapter returns one probe that passes throughout the sweep. For the other four it injects a selected-bit error below a prescribed limit and a separate off-target error into Binary. The examples below are software test assertions.

| Quantity for one fictional device | Selected bits | Whole bytes |
|---|---:|---:|
| Definite strict pair reversals across assignments | 3 of 6 | 0 of 6 |
| Winning method changes | Yes | No |
| Excess period of the two declared choices, summed | 0 ps | 944 to 1,456 ps |

Read `recipes.jsonl` alongside `raw/<run_id>/events.jsonl` and the numbered traces. Each assignment includes two reference events, ten guards, 100 sample events and ten five-event rail batches. Inspect the commands, per-probe intervals in `result.json` and the separate monitor checks in [capture.py](capture.py). Test disallowed changes with `python3 -B -m unittest -v bench.witness.test_witness`.

## Bind a future study

The following procedure requires independent review and an authorized final integration before physical use. A passing software check establishes consistency of the declared files only. A witness outside the directory must anchor the digests and chronology.

1. Follow the [paired enrollment rules](../fourpair/operator.md) for lab, lot, die, condition, common carrier and assignment order. Use one run per assignment in every device and condition block. Keep the same documented procedure and all five probes in their registered order. The common settings are defined in [the plan validator](../fourway/plan.py). To see their shape, print `bench.witness.exercise.config("four")` in Python. Replace the artificial calibration, values and IDs with independently justified ones. Do not use example clock or rail settings on hardware.
2. Set `D=$RUN/plans/<run_id>` for each assignment. Put `procedure.txt` there. In `$D/integration` supply `integrated.gds`, `interface.txt`, `timing.rpt` and `calibration.txt`. Keep `$SETTINGS`, drafts and copies of the basis outside the plan directory. Produce the exact basis with `python3 -B -m bench.witness basis "$D" "$SETTINGS"`.
3. Add `integration/predictions.json` with exactly `basis` and `choices`. The first is the emitted object. Under `choices` include `bit` and `byte`, each containing `order` (all four method names fastest first) and `costs` (one record per probe). In every probe include `ff`, `tt` and `ss`. Each view has `lanes_fs` in physical slot order 6 through 13 and `control_fs` for the slowest required control. Use positive integer femtoseconds from the final integrated timing analysis. Record the assumptions, clock path and uncertainty in the report.
4. Run `python3 -B -m bench.witness bind "$D" "$SETTINGS"` for each assignment. Check all returned plans including `exposure.screens`. Every copy's maximum must fit strictly inside the sweep after tolerance. It must exceed the largest control or generator period by more than the larger of 50 ps and twice the timing tolerance. Every adjacent method gap must exceed that same threshold at every corner. Failed forecasts stay in the inventory with status `screened`.
5. Choose a seed before any exposure and preserve the run order in the output. Publish the roster, its hash and the supporting commitments before starting. Obtain `PUBLISHED_ROSTER` from that record.

```sh
python3 -B -m bench.witness freeze "$RUN" --seed "$SEED"
python3 -B -m bench.witness inspect "$RUN" --roster "$PUBLISHED_ROSTER"
python3 -B -m bench.witness recipes "$RUN" --roster "$PUBLISHED_ROSTER" > "$RUN/recipes.jsonl"
```

## Record and close

After separate authorization and qualification, an operator can supply the [stopped-clock adapter](../../firmware/one_tile.py) through `bench.witness.capture.collect(rig, plan_path, procedure_path, plan_digest, output_directory)`. Use the individual plan digest from the witnessed roster. The output directory is `$RUN/raw/<run_id>`. The instrument must return the [independent trace and environmental records](../fourway/). Use the supplied transaction routine. A recipe describes the test packet and scan order. It does not replace the repeated resets, slow preflights, stopped reads, isolation checks or external calibration.

After each broadcast, command `0x13` writes `0x01` to address 3. The monitor must read 1, 0, 128 and 192 after zero through three test edges. On replay the reader first verifies that byte at every scan. It then reuses the original independent checks for the other 15 bytes on a local copy. The original scans and traces remain in the hash chain.

Retain unsuccessful attempts. An empty `raw/` is required when no run starts. Follow the [exceptions format](../fourpair/operator.md) for absences and interruptions. Keep trace prefixes and preserve their digests. Missing pairs contribute zero to six possible reversals. A complete sweep cannot be removed by declaring an interruption. Archive the output of `close` separately before scoring.

```sh
python3 -B -m bench.witness close "$RUN" --roster "$PUBLISHED_ROSTER"
python3 -B -m bench.witness score "$RUN" --roster "$PUBLISHED_ROSTER" --outcomes "$PUBLISHED_OUTCOMES" > "$RUN/result.json"
```

For each copy, [the scorer](score.py) takes the maximum of lower limits from observed failures and the maximum of upper limits from passes. An always-passing probe supplies only an upper limit. Every copy needs a failure somewhere and a pass on every probe to obtain a finite two-sided interval. Mixed repeats, overlapping levels, nonmonotonic series and never-passing probes block a definite result. The method takes the worse of its two copies. [Two order calculations](../fourpair/) check the joint reversal set. Optional whole-rail differences subtract an idle interval from a two-copy trial in the same batch. They cannot isolate energy per operation in the arithmetic logic. Results remain quarantined for independent provenance and scientific review.
