# The issued inputs

The [registered rule](plan.md) selected 16 filters by digest, eight directed stress cases and the two development controls. Nine of the 80 filters in the stress pool gave strict area versus depth disagreement. Every selected stress filter comes from that set. The exact module, common front-end graph, cost, depth and solution digests are retained even for unselected cases.

| Group | Tasks | Labeled source strings | Distinct within tasks | INT8 differs from float | INT8 differs from zero |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sample | 16 | 112 | 100 | 4 | 16 |
| Stress | 8 | 56 | 49 | 1 | 8 |
| Controls | 2 | 14 | 12 | 0 | 2 |

These are byte comparisons on RTL, before running the implementation tools. Matching labels remain in both denominators. The word cost counts explicit additions and subtractions, including the final operator of the behavioral expression. It assigns zero to cell equations and does not expand multiplications.

## Replay

Run `python3 -B -m benchmark.cutmap.issue` from the repository root. It reads the gzip ledger, checks the registration and the upstream sources, recomputes selection and searches, and independently evaluates all 98 AIGs and 294 scalar cover descriptions on the full 16-bit input domain. Each bit of an integer holds one input case. The byte-oriented references, per-output columns and labels are fixed. The decoded [ledger](issue.json.gz) has SHA-256 `ba70d7ffe2e6017f9ffd89ebbd646703078ee60bb419b8a10e291124ec3b659b`.

The initial generation used macOS arm64, OSS CAD Suite 20261025, CPython 3.12 and NumPy 2.3.5. The pinned [Linux wheel](https://pypi.org/project/numpy/2.3.5/#files) is only for restoring the release on that platform. The [driver](run.sh) downloads the exact Nangate45 description for generation. Its digest is checked in both the adapter and the release code. The library is excluded. The [release](upstream/source.json) is the small CPU cover policy at seed 42. Its quantized coefficients are scaled back to floating point for the original solver. This does not measure integer inference speed.

With the exact library path in `LIB`, run these commands in fresh build directories to repeat from the original behavioral sources or from the locked graphs.

```sh
python3 -B -m benchmark.cutmap.infer --out build/cutmap/new
python3 -B -m benchmark.cutmap.issue --screen build/cutmap/new --file build/cutmap/new.json.gz
python3 -B -m benchmark.cutmap.issue --reissue build/cutmap/recheck --front
```

The first command uses Yosys and ABC. The last compares cover bytes, solutions and cost records exactly. It compares all AIG symbols and gates after separating the final platform-specific compiler comment. It records both complete hashes. If a precursor differs, do not regenerate a new panel to suit a measured outcome.

The preparation command is `bash benchmark/cutmap/run.sh prepare` with the [Linux toolchain](../../scripts/ci-toolchain.sh) on PATH, Python 3.12, a C++17 compiler and Docker. It checks the source programs, simulations, FPGA estimates and pre-layout ASIC timing. A second, separately committed prediction file is required before either placement can be run. These experiments require no board connection, fabrication action, trained API or private input.
