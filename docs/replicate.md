# Independent replication call

A second operator can contribute now without purchasing anything. Report through a public [replication issue](https://github.com/nazeeh111/Silicon-Verdict/issues/new?template=replication.yml). Report the exact revision, tool versions, platform, command, hash of results and any divergence. Do not add private lab or student information. A successful maintainer rerun never counts as independent adoption.

## Replicate a placement decision

[Check the two impossible cases](https://nazeeh111.github.io/Silicon-Verdict/margins/) or [download the standalone kit](downloads.md#check-placement-margins-and-compare-your-own-rtl). In Reserve 11 / 15, remove the last report. The next request should be Direct at seed 97. Restore it and save the decision. From the extracted folder run `python3 -IB kit.py inspect decision.json` and `python3 -IB kit.py verify`. No FPGA tools are needed for those checks.

For a separate synthesis run use `python3 -IB kit.py demo work/flags` with the [listed programs](../bench/filter/stress/usage.md). Save the printed digest, inspect the local report and audit the remaining placements. Report the platform and program versions, whether the design and decision match, and the first conflicting public job. Do not post a private source, path or equipment identifier. Label modeling outcomes separately from observations on a powered board.

## Check an interrupted timing study

Start with [the timing planner](https://nazeeh111.github.io/Silicon-Verdict/race/). The [offline guide](../bench/filter/desk/) includes a one-ppm boundary and a clock error that changes the decision. Open a private CSV or use the archived cases. Save a proof and run `python3 -IB check.py` inside its extracted folder. Keep the original job list and assumptions for comparison. [Rerun the six selective queues](../bench/filter/assessment.md#reproduce-the-simulation) and retain the first-stage receipt before auditing. Report any change to the chosen design, timing strings, price or evidence subset.

## Choose the next comparison

[Open the comparison planner](https://nazeeh111.github.io/Silicon-Verdict/next-test/) or open [the standalone HTML](next-test/index.html) locally. The page needs no server, network, hardware or login. It computes a strategy from a declared test menu and a common positive cost per option. Earlier results and failed attempts stay in the calculation.

1. Select **Interrupted run**. The remaining effort is ten units for a strategy that adapts to the reports and twelve for a fixed panel. Try both directions on test 3 with Undo between them.
2. Use **Use my data** to paste tabular rows or generate pairs from names. Set the two failure allowances, per-test margins and decision tolerance before measuring. Keep one device, condition and quantity throughout. For simultaneous hard limits, **Use measured ranges** compares the two possible inequalities exactly. If neither holds, a lost attempt is the appropriate record. A loss beyond the stated budget blocks further decisions and leaves a CSV for review.
3. Select **One ppm too far** and **Find a repair**. Inspect the failure, check the tightest sufficient change and preview a changed menu. Earlier observations keep their bounds. Treat every change as a separate question.
4. **Save kit** writes a local ZIP. Extract it, compare the menu and budgets with your records, and run the Python command in `readme.txt`. Use a trusted copy of [check.py](../bench/next_test/check.py) to audit files from another person. The checker verifies the proof against the CSV and the consistency of supplied interval notes. The notes cover ranges entered since loading this menu. They do not establish calibration or provenance. Keep each original kit and raw trace.
5. Open `proof.json` under **Use my data** to reload the menu and settings. The page solves it again. There is no automatic storage. Keep identifying and laboratory data out of public submissions.

The [method, examples and replay](../bench/next_test/) include a command-line solver and the exact model. From the repository root, reproduce the page, the worker, the ZIP contents, 96 generated cases and 67,128 retrospective rows using Node 22+ and Python 3.12+.

```sh
python3 -IB bench/next_test/bundle.py
node bench/next_test/desk.test.cjs
python3 -B bench/next_test/test_next.py -v
python3 -B bench/next_test/unfamiliar.py
python3 -B bench/next_test/replay.py
```

To regenerate a changed page use `python3 -IB bench/next_test/bundle.py --build`. Browser tests use the repository's existing Playwright environment and `node bench/next_test/browser.cjs`. The manually selected `interface-directory` and `interface-directory-live` checks also exercise the planner.

**Try the [3.68 MiB kit](downloads.md#replay-the-one-tile-experiment) without cloning the repository.** Report whether trials 253 and 261 return the same output words under all five histories. Include the archive SHA-256 and Python version. A separate FPGA synthesis attempt can compare the rebuilt image hash and decoded serial replies. Keep a different hash even when the replies agree.

| Level | Work | What the result establishes |
|---|---|---|
| R0 | Fresh checkout, offline audit and graph example | Arithmetic, hashes and scoring arithmetic |
| R1 | Rebuild the screen with Yosys, Icarus and nextpnr, publish all 168 periods and proof counts | Reproducibility of the original tool estimates |
| R2 | Reconstruct the [FPGA image](../fpga/README.md) and run the serial script on your own verified matching board | Functional board evidence for that device and clock |
| R3 | Independently harden both the original and optional IHP macro with the frozen tool and PDK revisions | Physical implementation and signoff comparison |
| R4 | Independent die acquisition after the recorded manufacturing approval and freeze | Lab-specific manufactured-device evidence if controls pass |

For R1 retain multiple placement seeds even if a seed makes the prediction look worse. For R2 include reset and transmission-error checks. For R3 compare area, slack, skew, hold coverage, routing, pin locations and parasitic reports in addition to GDS identity. Compare normalized geometry when only timestamps differ. Document every waiver and attach the exact decks used. For R4 blind the operator to the hypothesis, use the same workload, randomize order within die, bracket the experiment with calibrations and share raw trace digests before interpreting results. Assign new pseudonymous IDs. Use [the bench guide](../bench/README.md).

Two labs testing the same sample establish repeatability across laboratories. Independent dies and lots address different sources of variation. Report repeated observations as paired data with shared chip identity. A stable discrepancy is a result worth submitting. No independent replication has been claimed here.

### Reproduce the operator handoff

Use `python3 -B scripts/rehearse.py --out build/handoff` with Python 3.12 or later and a new directory. Keep the [five-stage receipt](continuation.md) with the revision, system and command. A second operator can verify all 36 serial replies, distinguish two deliberately corrupted bytes from one wrong selected bit, replay both acquisition logs, reproduce a frozen example score and inspect the original and exchanged one-tile kits. This is R0. A successful rehearsal has zero device observations.

### Rehearse a matched-die experiment

The [crossover study](../bench/crossover/) gives a prospective laboratory a practical way to check the analysis with no device. Run `python3 -m bench.crossover exercise build/matched-study` in a new directory. Report the revision, three output digests and any discrepancy against the independent answers. This is R0. R4 requires both layouts on the same qualified die, a new procedure, final predictions for that integration and the public roster digest before the first physical trace. Do not substitute two unrelated dies for the within-die comparison.

### Reproduce the held-out carry comparison

The [2.24 MB carry kit](../output/replication/silicon-verdict-carry.zip) works offline with Python 3.12 or newer. Its SHA-256 is `93f88776e4f675fea6b98fb365fb6f27ad620691fd43c9b6d183a6690918b796`. Check the digest before opening the archive. Follow [the included guide](../benchmark/trace/bitproof.md) to check 10,072 output bits, reproduce 261 fault witnesses and inspect the explorer without a toolchain. A full checkout can recreate and run the kit with `python3 -B scripts/carry_package.py --check --exercise`. Use `--icarus` in place of `--exercise` to include Verilog simulation.

The [interactive comparison](https://nazeeh111.github.io/Silicon-Verdict/carry/) has 24 tasks and 19 policies. Try the 23-bit controlled adder first. The frozen product picks Skip 8 and the lowest observed product in this model belongs to Stagger. A [standalone checker](../benchmark/trace/crosscheck.py) verifies every program choice, every matched pair count, the regret tables and an independent sampling distribution with the Python standard library.

```sh
python3 -B benchmark/trace/crosscheck.py
python3 -B -m benchmark.trace.seal
python3 -B -m benchmark.trace.assess
python3 -B -m benchmark.trace.followup
```

For a separate reconstruction use a full main history with access to the public evidence objects. These commands check 999 input records and 522 held-out layout records, plus the excluded attempts and separate repairs. In a complete portable clone replace `--fetch` with `--raw` except on `preflight`, where it should simply be omitted.

```sh
python3 -B -m benchmark.trace.preflight --fetch
python3 -B -m benchmark.trace.assess --fetch
python3 -B -m benchmark.trace.repair_read --fetch
python3 -B -m benchmark.trace.followup --fetch
```

The [report and file index](../benchmark/trace/results.md) records the original flags and the difference found during independent reconstruction. Include your commit, Python version, the two CSV digests and any disagreement in the [public replication issue](https://github.com/nazeeh111/Silicon-Verdict/issues/1). An independent negative result is useful. Label all model evidence as computational.

## One-command evidence replay

From a clean checkout, use Python 3.12 or later with assertions enabled. The basic replay needs only the standard library and the versioned files. It writes separate logs and a JSON receipt to a new directory under `build/replays/`. It never fetches artifacts, connects to equipment or replaces frozen data.

```sh
python3 scripts/replay.py
git diff --exit-code
```

The optional full suite adds POSIX serial tests, negative controls for evidence and benchmark entries, small cover checks and layout controls. Install Poppler (including `pdftotext` and `pdfinfo`), Icarus Verilog, a C++17 compiler and the KLayout Python module first. The following example uses an isolated CPython 3.12 environment on Linux x86-64 or macOS arm64 or x86-64. For disconnected replay, download the matching [verified wheel](https://pypi.org/project/klayout/0.30.14/#files) before disconnecting and pass `--no-index --find-links WHEEL_DIRECTORY` to the install command. The KLayout desktop binary alone cannot import `klayout.db`.

```sh
python3.12 -m venv build/geometry-tests
. build/geometry-tests/bin/activate
python3 -m pip install --require-hashes --only-binary=:all: --no-deps -r scripts/requirements-tests.txt
python3 -B -m unittest -v manufacturing.panels.wrapper.test_observe
python3 scripts/replay.py --tests
```

Read the skipped count. The [clean-run workflow](../.github/workflows/checkout.yml) requires zero skips. The gate replay uses bit-parallel Boolean evaluation of the checked-in pre-placement graph. Compare the separate [HDL and library replays](../characterization/physical.md). A paper check matches source files in the compressed submission and checks cited keys against the BBL. It does not compile TeX. [Build the manuscript](../paper/build.py) separately for a visual check.

Four additional tests inspect the original mapped multiplier with the three Liberty views, rebuild the simulator inputs and verify startup against the complete circuit. These require separately distributed library files and the original two-tile netlist. Fetch them in a networked checkout first. The second command includes the multiplier controls and all 18 solver configurations. The separate library job in GitHub Actions runs these same four tests and checks that none were skipped.

```sh
python3 -m characterization.words.experiment --fetch
python3 scripts/replay.py --tests --solver-decks
```

The 33 directed exchanges are a prefix of the 387-pair run. Four supplement trials also occur in the 11-pair diagnostic. Never add those denominators as independent observations. No verification in this section demonstrates board execution, measured energy, experimental rankings or authorization to manufacture.

## Portable public evidence

For a packaged release, [choose files and check the build receipt](downloads.md). To build a new snapshot yourself, use the commands below.

To carry the research to a disconnected machine, keep the archive, its index and checksums together. A standard source ZIP includes the software and derived evidence at one revision. The Git bundle additionally preserves the entire public main history and the original data-only workflow branches. No unpublished working files, local tags, other remotes, private observations or tool installations are packaged.

With Git and Python 3.12+, build from the current published revision in a fresh output directory. This reads public GitHub data without issuing a write to GitHub. The download and verification can take hours. The command checks that local HEAD matches public main at the initial query. It then keeps those exact object IDs through any retries. A newer public revision does not change an in-progress snapshot.

```sh
python3 scripts/portable.py --build build/public-delivery
cd build/public-delivery
shasum -a 256 -c SHA256SUMS
git clone --no-tags Silicon-Verdict.bundle replica
cd replica
git bundle verify ../Silicon-Verdict.bundle
python3 scripts/portable.py --check ../public-history.json
python3 scripts/replay.py --tests
git status --porcelain
```

For a checkout that already holds many of the public records, add `--use-object-cache` to the build command to avoid downloading those objects again. The builder asks GitHub for the allowed names and exact commits on every build. It verifies that every file and tree reachable from a cached revision exists. Missing or incomplete revisions are isolated and downloaded in full from GitHub. This optional mode needs Git 2.36 or newer for `--refetch`. It never selects local branch names. The cache is borrowed only during the build. The temporary bare repository may therefore require the original cache. The distributable bundle is self-contained. Verify this using the separate clone above.

The four distributable files are `Silicon-Verdict.zip`, `Silicon-Verdict.bundle`, `public-history.json` and `SHA256SUMS`. The temporary bare Git repository stays in the build directory. The index lists each run, originating main commit, manifest digest, conclusion, and artifact file count. Branch counts include failed attempts and separate records of the same run. They are not independent experiment counts. The checker verifies file membership and SHA-256 against the stored manifests without running artifact code. It checks the identified source commit against the captured history. These checks do not verify an instrument, replace external authentication, or confer submission approval. Compare the revision against GitHub before relying on a copy from someone else.

The offline replay needs no PDK. Deeper EDA replays still need the exact toolchain, cell libraries and upstream licenses. Fetch and verify those separately before disconnecting. Never pass this source repository or a study stream to the shuttle as an approved design.

### Reassemble a split bundle

[GitHub limits each release file to less than 2 GiB](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases#storage-and-bandwidth-quotas). A large snapshot can travel as `Silicon-Verdict.bundle.0001` and higher numbered pieces. Save every part, `Silicon-Verdict.bundle.json`, `public-history.json` and the original `SHA256SUMS` in one directory. Compare the checksum file with the published release. Every numbered piece has its own SHA-256 and length. The full bundle must also match the original independent checksum entry.

From the source checkout of that release, with Python 3.12 or later and a local filesystem supporting hard links, run

```sh
python3 scripts/parts.py check ../download
python3 scripts/parts.py join ../download
git bundle verify ../download/Silicon-Verdict.bundle
```

Clone the assembled file and audit the index as above. Keep enough free space for the parts, the reassembled bundle and a checkout. The joiner refuses to replace an existing bundle. A maintainer can run `python3 scripts/parts.py split build/public-delivery build/new-parts`. This verifies the pieces against the input checksum and leaves the original bundle intact. A successful join says nothing about whether any experiment passed.

## Build the review packages

After the bundle steps above, run these commands **from the clean replica** with Make and [OSS CAD Suite 2026-10-25](../README.md#reproduce), including Yosys and Icarus, on the path. Keep the snapshot in its parent directory, and choose an absent distribution directory.

```sh
python3 scripts/distribute.py --out ../distribution --portable ..
python3 scripts/distribute.py --check ../distribution
git status --porcelain
```

The first command assembles the source package, paper, evidence, FPGA images and review archives. It regenerates the two practice projects from their rosters and runs the standalone regressions on every package. The second checks filenames, sizes, content hashes, geometry identities and recorded test counts. Use the first command for an independent replay. The second can check an existing delivery without the hardware design tools.

The [four-tile review](../bench/lineage/outline/README.md) includes the original macro archive, source, all 133 reports and an independent reconstruction of the diagnostic polygons. The distribution runs the 24 registered probes through the firmware and Icarus, tests readout faults, restores the files and checks that the gate refuses release. The original and extended control designs remain separately identifiable.

Each archive is **for inspection only**. The two monitor replacements in the [control experiment](../bench/lineage/intervention.md) are separate diagnostic runs. They never replace the original practice devices in a release. The distributor does not upload anything, change a clock, power a board or grant fabrication clearance.

The [five registered two-tile layouts](../manufacturing/panels/) each ship two original TT build archives, 192 authenticated reports, Verilog cell models and a separate diagnostic reconstruction. In these packages `python3 verify.py --gate` must stop with status 2. The distributor confirms that status and runs the standalone firmware against source and routed gates. [Serial-pin traces](../fpga/catalog/) cover the complete registered command catalog on both archived FPGA builds. The programs run without board access.
