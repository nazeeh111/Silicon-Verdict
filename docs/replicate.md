# Independent replication call

A second operator can contribute now without purchasing anything. Report through a public [replication issue](https://github.com/nazeeh111/Silicon-Verdict/issues/new?template=replication.yml). Report the exact revision, tool versions, platform, command, hash of results and any divergence. Do not add private lab or student information. A successful maintainer rerun never counts as independent adoption.

| Level | Work | What the result establishes |
|---|---|---|
| R0 | Fresh checkout, offline audit and graph example | Arithmetic, hashes and scoring arithmetic |
| R1 | Rebuild the screen with Yosys, Icarus and nextpnr, publish all 168 periods and proof counts | Reproducibility of the original tool estimates |
| R2 | Reconstruct the [FPGA image](../fpga/README.md) and run the serial script on your own verified matching board | Functional board evidence for that device and clock |
| R3 | Independently harden both the original and optional IHP macro with the frozen tool and PDK revisions | Physical implementation and signoff comparison |
| R4 | Independent die acquisition after the recorded manufacturing approval and freeze | Lab-specific manufactured-device evidence if controls pass |

For R1 retain multiple placement seeds even if a seed makes the prediction look worse. For R2 include reset and transmission-error checks. For R3 compare area, slack, skew, hold coverage, routing, pin locations and parasitic reports in addition to GDS identity. Compare normalized geometry when only timestamps differ. Document every waiver and attach the exact decks used. For R4 blind the operator to the hypothesis, use the same workload, randomize order within die, bracket the experiment with calibrations and share raw trace digests before interpreting results. Assign new pseudonymous IDs. Use [the bench guide](../bench/README.md).

Two labs testing the same sample establish repeatability across laboratories. Independent dies and lots address different sources of variation. Report repeated observations as paired data with shared chip identity. A stable discrepancy is a result worth submitting. No independent replication has been claimed here.

## One-command evidence replay

From a clean checkout, use Python 3.12 or later with assertions enabled. The basic replay needs only the standard library and the versioned files. It writes separate logs and a JSON receipt to a new directory under `build/replays/`. It never fetches artifacts, connects to equipment or replaces frozen data.

```sh
python3 scripts/replay.py
python3 scripts/replay.py --tests
git diff --exit-code
```

The second command adds POSIX virtual serial tests, negative controls for evidence and benchmark entry handling, the exhaustive small cover controls and manufacturing tests. Install Icarus Verilog for the HDL-backed tests. Read the skipped count. The [clean-run workflow](../.github/workflows/checkout.yml) requires zero skips. The gate replay uses bit-parallel Boolean evaluation of the checked-in pre-placement graph. Compare the separate [HDL and library replays](../characterization/physical.md). A paper check matches source files in the compressed submission and checks cited keys against the BBL. It does not compile TeX. [Build the manuscript](../paper/build.py) separately for a visual check.

The 33 directed exchanges are a prefix of the 387-pair run. Four supplement trials also occur in the 11-pair diagnostic. Never add those denominators as independent observations. No verification in this section demonstrates board execution, measured energy, experimental rankings or authorization to manufacture.
