# SV Open 01 · Arithmetic under test

Submit a byte circuit and the probability that it will beat direct synthesis. The public track is free to enter by GitHub pull request. The organizers can evaluate the route track from source. Physical comparisons require a funded, approved future build with available area, independently operated equipment and valid measurements. No chip slots, fabrication dates, prizes or external replication are promised.

## Enter

[Download the 83 KiB offline starter](../docs/downloads.md#prepare-a-competition-entry-without-cloning) · [Check the exact file you plan to share](preview/) · [Public call and questions](https://github.com/nazeeh111/Silicon-Verdict/issues/2)

The [local circuit editor](https://nazeeh111.github.io/Silicon-Verdict/studio/) checks all input pairs, displays every intermediate byte, and downloads the graph and forecast. It also works offline from [the HTML file](../docs/studio/index.html). Node lines use the same three arguments as the JSON arrays, separated by spaces. Try `add 0 1` on the 3A + 5B example, inspect the counterexample, then switch the target to addition. The editor sends no entry. Run the independent Python check on the exact file before opening your pull request.

1. Fork the repository and copy [entry.json](example/entry.json) to `entries/<id>.json`. Use a new unique identifier, public creator handle, accurate source and version. Add just this file in your pull request. No binaries, scripts, macros, personal data, executable model weights or third-party restricted designs.
2. Select a task and supply a new graph. Use your own work or a compatible contribution you are authorized to license under Apache-2.0. State any AI assistance, prompts or generation budget, tool access and prior knowledge in the pull request. Keep credentials private. A submission is public. Use `model`, `hybrid`, `human` or `conventional` honestly. A model-assisted human entry belongs in hybrid.
3. Choose one evidence track. Predict each implementation's period in integer picoseconds and the probability in parts per million of a **strict** win against direct synthesis. Lower periods win. Predictions apply to the stage named. Stage `ice40_route` references the isolated UP5K wrapper, `ihp_extracted` a specific future IHP extracted layout, and `die_pair` the future paired physical experiment. Only the FPGA routing track has numerical pilot results. ASIC and silicon forecasts are provisional until the organizers declare a process, workload, run and configuration, then lock an eligible commit before testing. Physical forecasts must be reaffirmed at that freeze.
4. Run `python3 benchmark/entry.py entries/<id>.json` from the root, with Python 3.10 or newer. You should see 65,536 checked inputs. Add `--implement` for proof and the three FPGA routes if you have the [hardware tools](../README.md#reproduce). Public development results are open book. Do not claim a blind trial after viewing a result.
5. Open a [pull request](https://github.com/nazeeh111/Silicon-Verdict/compare). Keep the frozen content hash unchanged after acceptance. Corrections need a new version, ID and forecast. Only the first accepted distinct graph per creator and task is eligible for a given physical draw. Public Git history preserves all attempts. This round accepts rolling entries until a closing commit and date are announced publicly in the repository. Later entries roll to the next announced draw.

### Check the downloaded file

The preview lists the filename, target, creator, source, stage and both
periods. For example, a strict-win forecast of `65.1234%` exports exactly
`651234` parts per million. Overlong fields stay in the editor for
correction. **Load example** keeps your current byte program and target
behind **Restore previous program**. Neither survives a page reload.

1. Save the file under the name in the preview. Check the displayed
   forecast before sharing it.
2. Run the generated `python3 benchmark/entry.py` command on that file.
   Expect `checked_inputs` to be `65536`. This is functional enumeration.
   It does not measure a period.
3. Compare `payload_sha256` to the preview's SHA-256. The other digest,
   `rtl_sha256`, identifies generated RTL. Changing even a line ending
   can change the payload digest. If it differs, keep both copies and
   check the intended download again. If the browser lacks
   [Web Crypto](https://developer.mozilla.org/en-US/docs/Web/API/SubtleCrypto/digest),
   the Python command still reports the file digest.

## Circuit contract

Every input, intermediate and output is an unsigned byte reduced modulo 256. The operands are nodes 0 and 1. Number subsequent nodes in order beginning with 2. A graph contains 1 to 64 live nodes, ordered by dependency, no loops. All earlier nodes and both inputs must feed the final output. Each node is a three-item JSON array. `["add",0,1]` computes a+b. Choose a binary operation from add, sub, and, or, xor. For shl and shr only, the last argument is a **literal** shift count from 1 to 7. Both shifts zero-fill. Use UTF-8 JSON under 16 KiB. IDs, aliases and versions begin with a letter or digit and contain at most 63 letters, digits, dots, underscores or hyphens. The [validator](entry.py) is authoritative. It enumerates every input before using a fixed HDL emitter. Submitted strings never become program text.

| Task | Output before reduction |
|---|---|
| add | a + b |
| sub | a − b |
| fir35 | 3a + 5b |
| fir57 | 5a + 7b |
| fir93 | 9a + 3b |
| fir117 | 11a + 7b |
| fir1311 | 13a + 11b |
| fir197 | 19a + 7b |

## Models and reproducibility

```sh
python3 benchmark/propose.py fir35
python3 benchmark/propose.py fir35 --id example --creator Codex --version GPT-6 \
  --reply benchmark/example/reply.json --out build/submission
python3 benchmark/entry.py build/submission/entry.json
```

The first command prints the instruction. Paste the reply from a model you are authorized to use into a JSON file or pass an explicitly trusted offline generator after `--local` as the final argument. The generator reads the prompt on standard input and returns the [response schema](example/reply.json) on standard output. The importer preserves bytes, emits the graph and reports digests. Only use the local execution option for your own approved executable. No submissions select executables. Never launch an unreviewed contributor script. This platform does not buy inference or contact a model service. The example graph implements 4(a+b)−(a−b). Its author already knew the direct baseline, so the example is excluded from standings.

## Scores and selection

Use the exact same tool, target, pin assignment and seed set for each comparison. Do not compare across tool revisions as if they were matched observations. For a strict resolved outcome compute Brier loss `(p − win)²`, absolute relative period error and choice regret. Choose the challenger only if p > 0.5. Equal measured periods earn zero choice regret and no binary forecast score. The route score is the median of three positive periods rounded to picoseconds. Publish all seeds and flag sign changes. For die results use [the paired protocol](../docs/inference.md), which also excludes censored, unstable or discordant copies from binary scoring. Preserve excluded counts and reasons.

Report each stage separately. Rank by mean Brier loss on common resolved tasks, then mean period error. Show coverage, regret and ties. Publish per-task tables for unequal coverage. Never rank participants from different evidence tiers in a single table. Until an independent entry is verified, the [standings](standings.csv) contain only a header.

A new chip run is a separate experiment. At closing, publish a signed inventory, contributor deduplication decisions, process, size, paired-copy budget, clock reachability, layout controls, precision target and a future random seed source before drawing any entrants. Reserve direct inference, at least one strong conventional baseline, calibration and replicas first. For eligible comparisons use a uniform reference draw and separate disagreement selection; see [the pilot protocol](../docs/study.md). Declare eligibility failures, ties, equivalent mapped networks, replacement rules and hardware allocations publicly. Never replace an uninteresting sampled result with a favorable one. A separate lab should verify identities and archival hashes before scoring. An entry does not commit anyone to manufacturing.

## Run a matched round

With the repository toolchain installed, start from the root of an unmodified checkout. Always choose a fresh output folder.

```sh
python3 benchmark/rounds.py --practice benchmark/example/entry.json --out build/practice
python3 benchmark/rounds.py --replay build/practice
python3 benchmark/rounds.py --accepted --out build/open01
```

The practice result exercises the same compiler, solver, fixed pins, direct baseline and three routing seeds as the accepted track. It has no rank. An empty accepted round yields a header-only CSV. Each run locks the revision, input hashes and forecasts before executing a tool. Preserve the folder and record its digests. Replay checks the stored scores. A fresh tool run can confirm the estimates separately.

For a public score, freeze the accepted files in Git before routing. Choose at most one version of a specific creator–model–task submission per stage. If a later correction is present, pass the eligible filenames explicitly after `--accepted` and record the exclusion reasons. The scoring group is creator and version. Verify authorship, duplicates and entry eligibility by review before publishing. An identifier alone cannot establish identity.

The runner reports candidate and direct period errors separately. It uses candidate error for the tie break, only common strictly resolved tasks for ranking and all available decisions for coverage and regret. A resolved median with inconsistent seed signs keeps its score and a stability flag. The route track never assigns a score to physical or extracted forecasts. Their identifiers appear as postponed. An instrument result must pass a separate qualification and uncertainty review.

## Build a paired test vehicle

[Rehearse a draw and compile the chip](vehicle.md) from data-only submissions. Each task gets two copies each of Direct, a conventional control and the selected graph. This rehearsal is separate from scoring and from permission to fabricate.
