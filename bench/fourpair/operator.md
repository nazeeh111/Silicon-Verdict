# Compare the same methods on the same die

This reader extends the [single-assignment journal](../fourway/) to a paired, multi-device experiment using the original broadcast policy. It keeps all six method comparisons, the selected bit and the full byte. The [private monitor experiment](../../asic/controlpreload/plan.md) changes the stimulus and requires a distinct protocol. Neither layout is approved for hardware. All example outcomes are synthetic.

## Rehearse all paths

Use a fresh directory from a clean checkout with Python 3.12 or later. The rehearsal simulates three virtual dies, two conditions, both assignments and three classes of input. Ten runs finish, one never starts and a deliberate guard failure interrupts one. All twelve planned attempts remain in the denominator.

```sh
d=build/paired-demo
python3 -B -m bench.fourpair exercise "$d"
roster=$(python3 -c 'import json; print(json.load(open("bench/fourpair/example.json"))["roster"])')
outcomes=$(python3 -c 'import json; print(json.load(open("bench/fourpair/example.json"))["outcomes"])')
python3 -B -m bench.fourpair inspect "$d" --roster "$roster" > "$d/registration-copy.json"
python3 -B -m bench.fourpair score "$d" --roster "$roster" --outcomes "$outcomes" > "$d/replayed.json"
cmp "$d/roster.json" "$d/registration-copy.json"
cmp "$d/score.json" "$d/replayed.json"
```

Use Bash for this example. The [reference](example.json) identifies the **fixture only**. Its internal timestamps and reported costs cannot establish physical performance. A change in any locked reader or plan should stop playback of that version.

| Shared probe `w00717-3` | Devices | Definite and possible winner changes on bit 3 | Definite and possible changes on the byte |
|---|---:|---:|---:|
| Base example | 3 | 2 to 3 | 0 to 1 |
| Hot example | 3 | 1 to 2 | 0 to 1 |

The first condition omits a run for one virtual device. The second loses a different run. The program counts each missing pair as zero to one possible winner change and zero to six possible method inversions. A directed probe deliberately leaves one method censored. Overlapping ranges in the unfiltered reference prevent a definite decision. The raw files, errors and stated reasons remain available. Run `python3 -m unittest -v bench.fourpair.test_cohort` for deliberate attempts to relabel or corrupt the data.

## Freeze before recording

A real study needs separately authorized operation, calibrated adapters, a common final die, operator and laboratory review. The reader checks the declared identities and bytes. It cannot authenticate the lab, establish physical integration, reveal omitted outside runs or prove the time of publication.

1. Make `$RUN/plans/<run_id>/` for each scheduled assignment, using unique public pseudonyms. Include `plan.json`, `procedure.txt` and only the required `integration/` files. Run the [integrated binding procedure](../fourway/README.md) in each directory. Keep settings and drafts outside these directories. Reject a mixture of integrated and artificial plans.
2. Use the same selected probe list, analysis source, procedure and carrier GDS throughout. Include both assignments of every laboratory, lot, die and condition combination enrolled. Use unambiguous case-sensitive IDs. Match operating windows by condition and keep distinct conditions separated. Use the same sweep, rail definition and guard in that condition. Share calibration within each pair. The frozen timing report, interface and choices for each assignment and condition must agree across devices.
3. Fix the integer order seed before recording. The software balances which assignment goes first within each lab, lot and condition up to an odd device. Preserve the ordering within each pair. No two blocks may overlap or interleave on one physical die. The clock must resolve the end and start of successive records to distinct UTC seconds.

```sh
python3 -B -m bench.fourpair freeze "$RUN" --seed "$SEED"
python3 -B -m bench.fourpair inspect "$RUN" --roster "$PUBLISHED_ROSTER"
```

Publish `roster.json`, its digest and the permitted prediction and protocol evidence before the first exposure. Obtain `PUBLISHED_ROSTER` from that witnessed commitment. Inspect the immutable `blocks`, each `sequence` and the individual run digests. Do not use the example digests for a new study.

## Preserve all attempts and close the inventory

An authorized operator supplies the single-layout rig to `bench.fourway.capture.collect` with the exact plan and procedure paths, its published plan digest and `$RUN/raw/<run_id>`. Do not return a corrected run under an old key. Keep an empty `raw/` directory even when no run starts. Save an optional `$RUN/exceptions.json` mapping missing attempts to explanations. For example,

```json
{
  "sample02-base-four": {"kind": "absent", "reason": "sample unavailable"},
  "sample03-base-exchange4": {"kind": "interrupted", "reason": "isolation failed"}
}
```

An absent run cannot have a raw directory. An interrupted run needs its original header and recorded prefix, with the waveform files that were written. A successful run cannot be relabeled as interrupted by dropping its footer. A torn or unverifiable journal stops the analysis. Preserve it for separate review.

```sh
python3 -B -m bench.fourpair close "$RUN" --roster "$PUBLISHED_ROSTER"
python3 -B -m bench.fourpair score "$RUN" --roster "$PUBLISHED_ROSTER" \
  --outcomes "$PUBLISHED_OUTCOMES"
```

Publish the outcome digest and scrubbed inventory between these commands. Recover `PUBLISHED_OUTCOMES` from that independent record. Closing and scoring both reopen the raw records, including the calibration and trace identities. The score is never automatically admitted for training or counted as an independently replicated measurement.

## Interpret the result

An endpoint that fails the predeclared screen is withheld. If any copy lacks a usable bracket, the four-way comparison is unresolved. For every method take the worse of its two copies. Round each closed period interval outward to whole femtoseconds. The [joint calculation](README.md) gives every possible number of strict pair reversals, concrete rank and cost witnesses and the extra period associated with the predeclared choices. Sum the two assignment losses or divide by two for the mean. Do not count ties as switches.

The report groups by probe and condition. Its ranges are deterministic bounds under the interval model and worst-case missing outcomes. They are not sampling confidence intervals. Keep the die as the cluster, with lot, lab and condition labels. Never treat 818 probes as 818 independent devices. For the optional synchronized rail, the exchange-minus-original interval compares the two active copies after subtracting clocked idle in each layout. These are whole-pair contrasts at the guard setting. They include instrument uncertainty and any residual board effects.
