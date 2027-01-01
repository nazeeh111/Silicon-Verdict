# Verify a GitHub review package

[All GitHub releases](https://github.com/nazeeh111/Silicon-Verdict/releases) · [Replication protocol](replicate.md) · [Device hold and next steps](continuation.md)

A review package contains programs, predicted and modeled quantities, reports and **zero Silicon Verdict device measurements**. A filename, passing test or release tag cannot authorize a board run, purchase or fabrication. The original hardening outputs are distinct from the diagnostic geometry.

## Check placement margins and compare your own RTL

[Download the 6.21 MiB placement kit](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-placement.zip) · [Interactive viewer](https://nazeeh111.github.io/Silicon-Verdict/margins/) · [Tour](../bench/filter/stress/view/) · [Method](../bench/filter/stress/README.md)

The archive has 121 entries, including the inventory. The viewer runs without an internet connection. The Python readers check all 120 jobs in the live experiment and the alternative strategies. The full check also reconstructs the earlier timing graphs and replays logic verification. Run with Python 3.12 or newer in a fresh directory.

```sh
python3 -IB -c 'import hashlib,pathlib,sys; d=hashlib.sha256(pathlib.Path("silicon-verdict-placement.zip").read_bytes()).hexdigest(); print(d); sys.exit(d!="935291b3aecbf43d169ef0f6de4a7438ea9573ef5624b79ef5652346e42e9e4f")'
python3 -IB -m zipfile -e silicon-verdict-placement.zip placement
cd placement
python3 -IB kit.py verify
```

To repeat a placement with the specified FPGA tools installed, run `python3 -IB kit.py demo work/flags` and open `work/flags/selection.html`. For the complete offline check run `python3 -IB kit.py full`. These results concern simulated timing under the stated wire assumptions. No board, fabrication or power measurement is involved.

## Prepare a competition entry without cloning

[Download SV Open 01 (83 KiB)](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/sv-open-01.zip) · [Read the starter guide](../benchmark/preview/start.md) · [Check current rules](../benchmark/README.md)

The kit includes the local editor, a worked example, the model-reply importer and the same graph checker used for pull requests. Use Python 3.10 or later. Run these commands from a new folder containing only the ZIP. Stop on any failed command.

```sh
python3 -B -c 'import hashlib,pathlib,sys; d=hashlib.sha256(pathlib.Path("sv-open-01.zip").read_bytes()).hexdigest(); print(d); sys.exit(d!="86bcdc52609353da0d249ab784a75be2871533c1b19b6851ee0c0c0bb2a9743a")'
python3 -B -m zipfile -e sv-open-01.zip .
cd sv-open-01
python3 -B benchmark/preview/review.py
```

The example checks 65,536 input pairs. Open `docs/studio/index.html` in the unpacked kit to try a new design. The checks run locally. Only a deliberate pull request enters the competition. The kit contains no submission history, so [check the latest IDs](https://github.com/nazeeh111/Silicon-Verdict/tree/main/entries) before sharing your one JSON file.

## Check the six layouts and the low-bit result

Download the [104.4 KiB paired-adder demo](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-orders.zip). It contains a self-contained reader, six RTL sources, 9,216 directed periods and all 235,872 recorded digital response bytes in compressed form. The [timing and visibility study](../bench/carrytile/orders/) explains why a nominal 25% coverage rate can conceal the absence of carry-chain tests. No equipment is needed or addressed.

Verify the **106,854-byte** download with SHA-256 `408b4429d9b942c0a81decf57afe3c5b8b2378d79c76da8526967b506b15e5e9`. Extract it to a fresh directory and run the reader there with Python 3.12 or newer.

```sh
python3 -IB replay.py
```

The expected result is 216 checked optima, 312 transactions per tier and 624 visible cases among 1,248 injections. Half the gate trials deliberately keep the tested bits unchanged. Run `python3 -IB replay.py --simulate-rtl` with Icarus Verilog and vvp to reproduce the six RTL runs directly. The two gate tiers remain replays unless you use the [full-checkout instructions](../bench/carrytile/orders/#rehearse-the-logic). Use [issue 1](https://github.com/nazeeh111/Silicon-Verdict/issues/1) for independent, non-sensitive replication results and label them as software simulations.

## Try the two matched controllers without cloning

[Download the paired logic kit (111 KiB)](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-e-pair.zip) · [Read the method and fault table](../asic/carrytile/bypass/pair/) · [Request an independent public replay](https://github.com/nazeeh111/Silicon-Verdict/issues/1)

Use a fresh folder. These commands use Python 3.12 or later and the standard library. The first command checks the downloaded archive before extraction. Run each command after the previous one succeeds.

```sh
python3 -B -c 'import hashlib,pathlib,sys; d=hashlib.sha256(pathlib.Path("silicon-verdict-e-pair.zip").read_bytes()).hexdigest(); print(d); sys.exit(d!="3d4ca549bf18e1f8d7f195a1e7020c68b125bc0009eea1cdfb33d5e6e62f8155")'
python3 -B -m zipfile -e silicon-verdict-e-pair.zip .
cd silicon-verdict-e-pair
python3 -B replay.py
```

Expect both original designs to be recovered byte for byte and all 259,200 simulated reply bytes to match an integer calculation. With Yosys and Icarus Verilog installed, run `python3 -B replay.py --prove --simulate`. An inserted third C1 edge changes reply byte 79. An extra edge on the next stopped read changes **no reply bytes**. Only the separate clock record detects it. The selector is an RTL fixture. No board connection, network service or purchased tools are needed.

For public replication, report the archive digest, tool versions, which checks you ran and the first disagreement, if any. Keep lab identifiers, local paths, private data and credentials out of public reports.

## Inspect both routed designs without cloning

[Download the routed comparison (4.22 MiB)](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-e-routed.zip) · [Lab instructions](../asic/carrytile/bypass/paired_views/portable/) · [Issued digests](../asic/carrytile/bypass/paired_views/portable/issued.json)

Use this kit to check the RTL, the 32 renamed physical and timing files, both original OASIS streams, and the simulated replies including the silent clock fault. The 92 members include the five required IHP library files. The two isolated macros share no assigned placement or device address. **Hold for fabrication.**

Start in a new directory with the downloaded ZIP. Check its digest before extraction. Run each command only after the previous one succeeds. Python 3.12 or later suffices for the offline evidence check. On Windows, use a short folder path and replace `python3` with `py -3.12`.

```sh
python3 -IB -c 'import hashlib,pathlib,sys; d=hashlib.sha256(pathlib.Path("silicon-verdict-e-routed.zip").read_bytes()).hexdigest(); print(d); sys.exit(d!="8e9604b6c9b1098a0ce3208301c06a3450703e450befb8a4b7677d63e6eeb7d0")'
python3 -IB -m zipfile -e silicon-verdict-e-routed.zip .
cd silicon-verdict-e-routed
python3 -IB review.py --out ../checked
```

For an independent tool run, select any of the following commands with the matching tools installed. Use a writable Python 3.12 virtual environment for KLayout, as described in the lab instructions. Use a fresh output folder each time. Check `lab.json` there to distinguish archived evidence from freshly recomputed results.

```sh
python3 -IB review.py --layout --out ../geometry
python3 -IB review.py --simulate --out ../gates
python3 -IB review.py --sta /absolute/path/to/sta --out ../timing
```

## Replay the one-tile experiment

Download the [one-tile ZIP](https://github.com/nazeeh111/Silicon-Verdict/raw/main/output/replication/silicon-verdict-one-tile.zip) for offline use without a repository clone. The current ZIP contains 3,858,283 bytes. Check the SHA-256 before extraction. On macOS use `shasum -a 256` in place of `sha256sum`.

~~~sh
sha256sum silicon-verdict-one-tile.zip
~~~

The expected digest for this edition is `19404057b2c11dd3544127dd3f33c5b82d2fa8eee2a73d1510539e6aaa21c44c`. In an empty folder, with Python 3.12 or newer, run the following after checking the digest.

~~~sh
unzip silicon-verdict-one-tile.zip
cd silicon-verdict-one-tile
python3 -IB run.py --example 253
python3 -IB run.py --example 261
python3 -IB run.py --capture
python3 -IB run.py
~~~

Open `docs/one-tile/index.html` for the layout comparison, `docs/bit-lab/index.html` for simulated captures or `docs/sparse/index.html` for circuit search and timing. The `--capture` command verifies the saved readbacks, voltage traces and search tables, including the two models of ranking uncertainty. The [kit instructions](../scripts/one_tile/README.md) include optional simulation and FPGA rebuilds. The kit preserves the two-lane experiment, selected source and evidence, a paper and its TeX bundle. Use the full repository for other studies and for the original routed archives. To rebuild the kit, run `python3 -B -m scripts.one_tile.pack --check --exercise` in a clean source checkout. Add `--viewer --rtl all --rebuild all` with Node.js and the [pinned open EDA tools](../scripts/ci-toolchain.sh) to exercise all layouts from fresh extractions.

The [previous second-edition ZIP](https://github.com/nazeeh111/Silicon-Verdict/raw/e2ddd018baf0e0cd61b1b36124b0ba8f0c15a30b/output/replication/silicon-verdict-one-tile.zip) contains 3,858,116 bytes with SHA-256 `75f9f2707f0e08e5e71044e5df1a80f9d2280499cf93a2f759a76261bc412f16`. The current copy incorporates the project’s [citation update](https://github.com/nazeeh111/Silicon-Verdict/pull/5). Only `CITATION.cff` and `SHA256SUMS` changed. All 274 other files, including the paper, data and controller images, are identical. Use the digest that matches your copy.

The [first one-tile edition](https://github.com/nazeeh111/Silicon-Verdict/releases/tag/one-tile-v1) remains available as a [pinned ZIP](https://github.com/nazeeh111/Silicon-Verdict/raw/7039884813000b08e776972182c9d06937ac3d5b/output/replication/silicon-verdict-one-tile.zip) of 5,258,913 bytes with SHA-256 `06e47433d3874114d1fbf1b5ac25901e5b2da0984497580ea19d8a3b1c4ca2ef`. Use its own instructions to reproduce the earlier paper and viewer.

## Recover the first replication package

The [v1.1.0-rc.1 prerelease](https://github.com/nazeeh111/Silicon-Verdict/releases/tag/v1.1.0-rc.1) is pinned to `e74186f3bc77d7c0ae327cb2b3c9b1f5395fa1ac`. Its [build record](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50550444183) covers 8,331,844,146 bytes in 63 attachments including ten numbered parts. The older stable tag is a different snapshot. Experiments added to main after the tagged commit are outside this package.

From a recent checkout containing [the recovery tool](../scripts/public_replay.py), use Python 3.12+, curl, Git and a local filesystem with hard links. To get only the small kit without signing in, run

```sh
python3 -B scripts/public_replay.py --fetch --starter build/downloads
```

To recover everything, reserve at least 35 GiB of working space for the attachments, the joined bundle, a new checkout and the rebuilt kits. Install the [toolchain](../README.md#reproduce) first. These commands reuse completed files only after hashing them. They refuse to replace changed files. The second command needs a new output directory and works without network access.

```sh
python3 -B scripts/public_replay.py --fetch build/downloads
python3 -B scripts/public_replay.py build/downloads --rebuild build/public-recovery
```

The tool checks all file bytes against a pinned inventory, reconstructs the bundle from the ten pieces, verifies the Git graph, rechecks the 722 evidence branches, runs the operator rehearsal, replays the project and compares the regenerated files with the release. The [16 kits](replicate.md#build-the-review-packages) include 507,352 standalone byte checks. Individual checks share components and stimuli. The total counts test assertions rather than independent experiments.

A [fresh Linux reconstruction](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50555367770) verified all 63 public attachments and reproduced the same 47 kit and companion files. The handoff receipt SHA-256 was `82a60e2912d98bf75790eb5c9ff1981e1a9e42b19a2e87ecb52744c8fe1e1ca3` on that run and in a separate clean macOS checkout. This checks the project’s own software in two environments. External replication remains open.

## Choose the smallest useful download

| Goal | Files |
|---|---|
| Check two isolated E layouts offline | [`silicon-verdict-e-routed.zip`](../output/replication/silicon-verdict-e-routed.zip) and the [tool guide](../asic/carrytile/bypass/paired_views/portable/). |
| Try the benchmark offline | [`silicon-verdict-carry.zip`](../output/replication/silicon-verdict-carry.zip) and its [guide](../benchmark/trace/bitproof.md). Python 3.12+ is sufficient. |
| Read the main result | [`silicon-verdict.pdf`](../output/pdf/silicon-verdict.pdf) or [its LaTeX source](../paper/silicon-verdict-source.tar.gz). The [paper index](../paper/README.md) also covers the [preserved 71-page report](../paper/report/), the extended edition and six focused studies. |
| Review one manufacturing candidate | One `silicon-verdict-…-review.zip`, or a practice archive. Review both `fourway-four` and `fourway-exchange4` to examine the position exchange. Start with the included checks. The hold must stay in force. |
| Inspect software and hardware sources | `Silicon-Verdict.zip`. This is the single-commit source archive. It includes the [firmware](../firmware/), the benchmark and the explorers. |
| Reproduce the raw history offline | Every numbered `Silicon-Verdict.bundle.0001` and subsequent part, `Silicon-Verdict.bundle.json`, `public-history.json` and `SHA256SUMS`. Keep room for the joined bundle and another Git object store. The [offline guide](replicate.md#portable-public-evidence) specifies the software prerequisites. |

The separate `.bin` files are linked to **specific** FPGA variants, assignments and build hosts in [the distributor](../scripts/distribute.py). A successful simulation does not certify pin compatibility or access. Check the [operator requirements](continuation.md#1-check-instrument-feasibility-first) first.

## Verify one download

Choose the exact prerelease tag and its linked build. Find the `Verified download inventory` notice in the [manual build](https://github.com/nazeeh111/Silicon-Verdict/actions/workflows/research-release.yml). The notice binds the source SHA, every filename, size and SHA-256 digest. Use the `downloads_sha256` field to check `DOWNLOADS.sha256`. Get this value from the checked build, independently of the downloaded checksum file. Download into a new directory. For example, with `TAG` and `INDEX_SHA` set to those values, run

```sh
set -eu
repo=nazeeh111/Silicon-Verdict
mkdir review
cd review
gh release download "$TAG" --repo "$repo" --pattern DOWNLOADS.sha256 --pattern silicon-verdict-carry.zip
printf '%s  DOWNLOADS.sha256\n' "$INDEX_SHA" | shasum -a 256 -c -
grep '  silicon-verdict-carry\.zip$' DOWNLOADS.sha256 | shasum -a 256 -c -
```

On Linux `sha256sum -c -` can replace `shasum -a 256 -c -`. The transport receipt covers each individual file as hosted, including the numbered pieces. `SHA256SUMS` covers the research distribution after joining the pieces. The source ZIP and tarball that GitHub adds automatically are outside these receipts.

## Verify the complete publication

Use a clean checkout at the tag, with Git, GitHub CLI and Python 3.12 or later. Set `RUN` to the numeric ID of the specific successful build linked in the release, and `TAG` to the published prerelease. Work from the repository root.

```sh
set -eu
repo=nazeeh111/Silicon-Verdict
out=build/release-audit
mkdir -p build
mkdir "$out"
gh api "repos/$repo/actions/runs/$RUN" > "$out/run.json"
python3 -B - "$out/run.json" "$RUN" <<'PY'
import json, subprocess, sys
r = json.load(open(sys.argv[1], encoding="utf8"))
assert str(r["id"]) == sys.argv[2] and r["conclusion"] == "success"
assert r["head_sha"] == subprocess.check_output(["git","rev-parse","HEAD"], text=True).strip()
assert r["repository"]["full_name"] == "nazeeh111/Silicon-Verdict"
assert r["event"] == "workflow_dispatch" and r["head_branch"] == "main"
assert r["path"] == ".github/workflows/research-release.yml"
PY
job=$(gh api "repos/$repo/actions/runs/$RUN/jobs" --jq '.jobs[]|select(.name=="package" and .conclusion=="success")|.id')
gh api "repos/$repo/check-runs/$job/annotations?per_page=100" --jq '.[]|select(.title=="Verified download inventory")|.message' > "$out/pin.json"
gh api "repos/$repo/releases/tags/$TAG" > "$out/record.json"
number=$(python3 -B -c 'import json,sys;print(json.load(open(sys.argv[1]))["id"])' "$out/record.json")
python3 -B scripts/research_release.py hosted "$out/record.json" "$out/pin.json" "$TAG" "$number"
```

The `hosted` command authenticates the inventory against the separate build record using sizes and digests **reported by GitHub**. It does not download the payloads. It provides no independent service signature or assurance that the research is correct. To read all bytes, download all attached assets into an absent directory. Check them before joining any bundle pieces.

```sh
gh release download "$TAG" --repo "$repo" --dir "$out/downloads"
python3 -B scripts/research_release.py check "$out/downloads"
python3 -B scripts/parts.py join "$out/downloads"
git bundle verify "$out/downloads/Silicon-Verdict.bundle"
git clone -b main "$out/downloads/Silicon-Verdict.bundle" "$out/replica"
(cd "$out/replica" && python3 -B scripts/portable.py --check ../downloads/public-history.json)
```

Compare the `INVENTORY` line with the notice before joining. To repeat the build, follow [the kit instructions](replicate.md#build-the-review-packages) in the replica. Each raw evidence reference must be reachable there. Failed runs and duplicate workflow exports remain in the history. They do not increase the number of independent observations.

The [build driver](../scripts/research_release.py) supports a dry run and a transfer into an exact-revision, pre-existing GitHub prerelease draft. It never creates a release or tag, publishes a draft, replaces a hosted file or sends anything to a fabricator. A failed transfer may leave a partially populated draft. Compare the existing inventory first. A retry can add missing files only when every prior byte matches.
