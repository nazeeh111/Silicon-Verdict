# Replay two isolated routed arithmetic controllers

**HOLD for hardware and fabrication.** This is a reproducibility kit. The two macros have not been placed together. The selector is a simulation fixture. The archive contains no Silicon Verdict board tests or device measurements. There is no purchase, submission, programming operation or hardware address here.

## Start with the evidence

Verify the downloaded ZIP digest against the [project download guide](https://github.com/nazeeh111/Silicon-Verdict/blob/main/docs/downloads.md) before extracting or running any code. Treat this folder as read only. In a fresh extraction run the following with Python 3.12 or later. On Windows use a short extraction path and substitute `py -3.12` for `python3`. The optional tool examples use a POSIX shell.

```sh
python3 -IB review.py --out ../e-records
```

This works offline with the Python standard library. Choose a new output directory each time or omit `--out` to use temporary storage. A run writes `lab.json` last. Its `replayed` field lists **only** tools you actually ran. An empty object means the reader checked archived results. Surplus files or links in the kit cause rejection. The internal inventory checks local consistency. Only the separate published ZIP digest establishes which download you received.

1. `logic/` contains the complete [RTL kit](https://github.com/nazeeh111/Silicon-Verdict/tree/main/asic/carrytile/bypass/pair). Its arithmetic model computes 259,200 expected response bytes. Run `python3 -IB logic/replay.py --prove --simulate` for the original RTL checks with Yosys and Icarus.
2. `tt_um_sv_e_dn/` has the direct implementation first. `tt_um_sv_e_nd/` has the neural implementation first. The reader reverses each of 32 declaration edits and verifies the bytes against both issued manifests in `origins/`. Internal instance names must stay unchanged. Each original macro had four isolated check markers. The two original OASIS streams are included. The ODB databases are only referenced by digest.
3. `both.gds` contains two unplaced roots, both at their own origins. Inspect just one at a time. There are 40 shared structures and 43 total. **Never treat this library as a chip floorplan.** The historical folder names such as `submission/` describe the source archive. All renamed files are review copies.
4. `scans.bin.z` contains functional simulations of the routed netlists. Each case has all byte replies followed by all clock increments. The order in `scans.json` is one baseline of 2,400 transactions, then five planted faults of eight transactions each. A transaction has 108 reads and 124 clock checks. An extra edge on a stopped read preserves every byte and changes the clock record at zero-based step 70.
5. `timing.json` is static timing analysis of these isolated, unfilled designs. The SDC targets 125 ns with 250 ps uncertainty. Each condition retains 14 unannotated clock-load drivers. The reader checks the four distinct control assignments at the two selector pins before considering report digests. Within one ordering and corner the four settings produced identical directed reports. They are distinct requested conditions, never independent samples.

## Run the tools on fresh copies

Install the applicable tools outside this folder. Each command is independent. You can combine the three switches for one receipt. These programs have no network dependency. Use the [Linux reference workflow](https://github.com/nazeeh111/Silicon-Verdict/blob/main/.github/workflows/paired.yml) to identify the exact tool revisions.

```sh
python3 -IB review.py --simulate --out ../e-gates
python3 -IB review.py --layout --out ../e-shapes
python3 -IB review.py --sta /absolute/path/to/sta --out ../e-timing
```

* Icarus Verilog and vvp run all six cases under the functional cell models. Every returned byte and every clock step must match the recorded stream. No SDF delay is applied.
* For mask comparisons install KLayout 0.30.14 in a separate writable Python 3.12 virtual environment. Isolated Python ignores user-site packages. Supported wheel hashes appear in `origins/requirements-tests.txt`. Use the same virtual environment for installation and the layout replay as shown below. Expect zero polygon difference on all 17 layers, matching positions and multiplicities for 10,851 and 10,601 labels respectively. The comparator must reject a new shape and a new label. The code in `masks.py` uses the project comparator with standalone imports.
* Supply OpenSTA 3.2.0 with the reference build for a byte comparison. For each of six layout and corner combinations the tool runs the unrestricted and four masked queries on both the restored original and the renamed design. All 60 runs check the 142-register census. The reader compares 30 fresh pairs of report sets byte for byte, allowing only the top cell on the two input clock paths to change in 360 JSON files. It also checks all renamed report sets and both sets of unrestricted reports against their archived digests. The total of 6,144 directed slots includes all four controls. The receipt records whether the executable matched the issued Linux binary. A different serialization can fail even for equivalent timing values. Inspect the saved logs before interpreting a difference.

### Install the layout reader from a trusted wheel cache

Use a new environment and an empty results directory outside the kit. On Linux x86-64 or macOS with a supported wheel run the following from the extracted folder.

```sh
python3.12 -m venv ../e-env
../e-env/bin/python -m pip install --no-index --find-links /path/to/wheels --no-deps --require-hashes -r origins/requirements-tests.txt
../e-env/bin/python -IB review.py --layout --out ../e-layout-check
```

## Sources and limits

The original layout evidence lives at [direct first](https://github.com/nazeeh111/Silicon-Verdict/commit/41cf1906b3eac355d55d6281226f6762345e5b5a) and [neural first](https://github.com/nazeeh111/Silicon-Verdict/commit/9c583444d88328019df02d22392274fd27f13c00). The [comparison source](https://github.com/nazeeh111/Silicon-Verdict/tree/eb3a21c83199214eccbb58587dafbd7ea46eabb7/asic/carrytile/bypass/paired_views) specifies the merged library and exact tests. `cells/` contains five unmodified files from [IHP Open PDK](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell), copyright 2024 IHP PDK Authors, Apache 2.0. See `LICENSE`, `NOTICE` and `origins/cmos5l.json`. Liberty copies use short corner names. The registry maps the fast 1.32 V, −40 °C, typical 1.20 V, 25 °C and slow 1.08 V, 125 °C conditions to their original filenames by hash.

The reader checks identity and reproducibility. It cannot sign off placement, interconnect between projects, address assignment, manufacturing rules, environmental tolerances, clock delivery or measured ranking. Final carrier checks, separate authorization and real instruments are still required.
