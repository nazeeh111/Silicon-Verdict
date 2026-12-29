"""Build the inert research distribution and exercise all standalone projects.

Run from a clean checkout. Nothing is uploaded, ordered, programmed or submitted.
Only freshly generated, locally checked files are passed to the simulation tools.
"""

import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

from portable import digest, git, require

ROOT = Path(__file__).resolve().parents[1]
FIXED = (
    "output/pdf/silicon-verdict.pdf",
    "paper/silicon-verdict-source.tar.gz",
    "output/pdf/silicon-verdict-report.pdf",
    "paper/report/silicon-verdict-report-source.tar.gz",
    "output/pdf/silicon-verdict-full.pdf",
    "paper/technical/silicon-verdict-full.tar.gz",
    "output/pdf/layout-queries.pdf",
    "paper/queries/layout-queries-source.tar.gz",
    "output/pdf/calibration-gains.pdf",
    "paper/anchors/calibration-gains-source.tar.gz",
    "output/pdf/cut-transfer.pdf",
    "paper/cutmap/cut-transfer-source.tar.gz",
    "output/pdf/signed-fill.pdf",
    "paper/toggles/signed-fill-source.tar.gz",
    "output/pdf/workload-boundaries.pdf",
    "paper/mixture/workload-boundaries-source.tar.gz",
    "output/pdf/stopped-clock.pdf",
    "paper/preload/stopped-clock-source.tar.gz",
    "output/pdf/shared-logic.pdf",
    "paper/sites/shared-logic-source.tar.gz",
    "output/pdf/stopping-costs.pdf",
    "paper/screen/stopping-costs-source.tar.gz",
    "output/pdf/timing-transfer.pdf",
    "paper/selection/timing-transfer-source.tar.gz",
    "output/pdf/paired-timing-errors.pdf",
    "paper/scenarios/paired-timing-errors-source.tar.gz",
    "output/pdf/adder-rankings.pdf",
    "paper/controls/adder-rankings-source.tar.gz",
    "output/pdf/clock-coverage.pdf",
    "paper/periods/clock-coverage-source.tar.gz",
    "output/pdf/capture-visibility.pdf",
    "paper/retention/capture-visibility-source.tar.gz",
    "output/pdf/joint-observation.pdf",
    "paper/visibility/joint-observation-source.tar.gz",
    "output/pdf/paired-adders.pdf",
    "paper/orders/paired-adders-source.tar.gz",
    "output/replication/silicon-verdict-carry.zip",
    "output/replication/silicon-verdict-e-series.zip",
    "output/replication/silicon-verdict-e-pair.zip",
    "output/replication/silicon-verdict-e-routed.zip",
    "output/replication/sv-open-01.zip",
    "fpga/evidence/silicon-verdict.bin",
    "fpga/probe-evidence/silicon-verdict-probe.bin",
    "fpga/accumulator-evidence/silicon-verdict-accumulator.bin",
    "fpga/snapshot-evidence/linux-x64/legacy/silicon-verdict-sv5-legacy.bin",
    "fpga/snapshot-evidence/linux-x64/dsp/silicon-verdict-sv5-dsp.bin",
    "fpga/matched-evidence/linux-x64/base/silicon-verdict-matched-base.bin",
    "fpga/matched-evidence/linux-x64/exchange/silicon-verdict-matched-exchange.bin",
    "fpga/product-evidence/linux-x64/silicon-verdict-products.bin",
)
DUAL = ("mixed", "swapped")
SINGLE = ("four", "exchange4")
# Original build names are identical across assignments. Keep both host versions
# with independent output names and compare each with its exact checkout path.
EXPORTS = {Path(k).name: k for k in FIXED}
for host in ("linux-x64", "darwin-arm64"):
    for layout in DUAL:
        EXPORTS[f"silicon-verdict-paired-{layout}-{host}.bin"] = (
            f"fpga/paired-evidence/{host}/{layout}/silicon-verdict-mixed.bin"
        )
PANELS = {f"silicon-verdict-panel-{k}-review.zip": k for k in ("base","exchange","mask",*DUAL)}
for layout in SINGLE:
    PANELS[f"silicon-verdict-fourway-{layout}-review.zip"] = layout
    EXPORTS[f"silicon-verdict-stopped-{layout}-linux-x64.bin"] = (
        f"fpga/stopped/records/{layout}/silicon-verdict-stopped.bin"
    )
    for host in ("linux-x64", "darwin-arm64"):
        EXPORTS[f"silicon-verdict-fourway-{layout}-{host}.bin"] = (
            f"fpga/four-evidence/{host}/{layout}/silicon-verdict-fourway.bin"
        )
TESTS = {
    "reference-review": 15180,
    "counter_two-review": 16717,
    "dual-review": 24909,
    "toggle-area-review": 29005,
    "open01-practice": 15180,
    "calibration-practice": 15180,
    "outline-review": 16717,
    "accumulator-review": 8320,
    "dsp-review": 12480,
    "panel-base-review": 12480,
    "panel-exchange-review": 12480,
    "panel-mask-review": 18432,
    "fourway-four-review": 100864,
    "fourway-exchange4-review": 100864,
    "panel-mixed-review": 54272,
    "panel-swapped-review": 54272,
}
PORTABLE = ("Silicon-Verdict.bundle", "Silicon-Verdict.zip", "public-history.json")
INDEX = "release.json"
TOP = "tt_um_silicon_verdict"


def receipts(path):
    data = {}
    for line in (path / "SHA256SUMS").read_text().splitlines():
        h, name = line.split("  ", 1)
        require(
            re.fullmatch("[0-9a-f]{64}", h)
            and re.fullmatch(r"[A-Za-z0-9._-]+", name)
            and name not in data
            and name not in (".", "..", "SHA256SUMS"),
            "unsafe inventory",
        )
        data[name] = h
    return data


def files(path, names):
    require(set(receipts(path)) == set(names), "unexpected file in receipt")
    for name, h in receipts(path).items():
        p = path / name
        require(
            p.is_file() and not p.is_symlink() and digest(p) == h, "changed " + name
        )


def validate(parts):
    names = {PurePosixPath(n) for n in parts}
    require(
        len(names) == len(parts) == len({str(n).casefold() for n in names})
        and set(parts) == set(map(str, names))
        and all(
            n.parts
            and not n.is_absolute()
            and ".." not in n.parts
            and all(re.fullmatch(r"[A-Za-z0-9._-]+", k) for k in n.parts)
            for n in names
        ),
        "unexpected package member",
    )
    computed = "".join(
        f"{sha256(v).hexdigest()}  {k}\n"
        for k, v in sorted(parts.items())
        if k != "SHA256SUMS"
    )
    require(parts["SHA256SUMS"] == computed.encode(), "member hash mismatch")
    review = json.loads(parts["review.json"])
    require(
        review["approved_for_submission"] is False
        and review["physical_observations"] == 0,
        "incorrect approval status",
    )
    raw = parts["original/tt_submission.zip"]
    require(
        sha256(raw).hexdigest()
        == review.get("original_kit_sha256", review.get("kit_sha256")),
        "original archive digest",
    )
    with zipfile.ZipFile(BytesIO(raw)) as official:
        name = "tt_submission/" + TOP
        require(
            sum(f.file_size for f in official.infolist()) <= 128 * 1024**2
            and len(set(official.namelist())) == len(official.namelist()),
            "invalid original archive",
        )
        require(
            all(
                official.getinfo(name + ext).file_size > 0
                for ext in (".gds", ".oas", ".v", ".nom.spef", ".lef")
            ),
            "missing stream",
        )
        require(
            sha256(official.read(name + ".gds")).hexdigest() == review["gds_sha256"],
            "wrong layout",
        )
        for f in ("src/project.v", "src/config.json", "info.yaml", "LICENSE"):
            require(
                parts["source/" + f] == official.read(f), "different rebuild source"
            )
    return review["gds_sha256"]


def kit(path):
    with zipfile.ZipFile(path) as z:
        require(
            sum(f.file_size for f in z.infolist()) <= 128 * 1024**2
            and len(set(z.namelist())) == len(z.namelist()),
            "unexpected review ZIP",
        )
        parts = {n: z.read(n) for n in z.namelist()}
    identity = validate(parts)
    original = {
        "reference-review",
        "counter_two-review",
        "dual-review",
        "toggle-area-review",
        "open01-practice",
    }
    if path.name in {"silicon-verdict-" + tag + ".zip" for tag in original}:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from manufacturing.devices.review import verify_package

        verify_package(parts)
    if path.name == "silicon-verdict-calibration-practice.zip":
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from manufacturing.calibration_package import verify_package as verify_calibration

        verify_calibration(parts)
    if path.name == "silicon-verdict-outline-review.zip":
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from bench.lineage.outline.package import verify_package as verify_outline

        verify_outline(parts)
    if path.name == "silicon-verdict-accumulator-review.zip":
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from manufacturing.accumulator import verify_package as verify_feedback

        verify_feedback(parts)
    if path.name == "silicon-verdict-dsp-review.zip":
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from manufacturing.recurrence import verify_package as verify_dsp
        verify_dsp(parts)
    if path.name in PANELS:
        if str(ROOT) not in sys.path:
            sys.path.insert(0,str(ROOT))
        if PANELS[path.name] in SINGLE:
            from manufacturing.fourway import verify_package as verify_panel
        else:
            from manufacturing.panels.package import verify_package as verify_panel
        require(verify_panel(parts)["layout"]==PANELS[path.name],"panel mislabeled")
    return parts, identity


def exercise(path, expected, work):
    parts, identity = kit(path)
    with TemporaryDirectory(dir=work, ignore_cleanup_errors=True) as tmp:
        base = Path(tmp)
        for k, b in parts.items():
            f = base / k
            f.parent.mkdir(exist_ok=True, parents=True)
            f.write_bytes(b)
        # Reread from the extracted project before running its own regression.
        validate({name: (base / name).read_bytes() for name in parts})
        log = work / (path.stem + ".log")
        with log.open("wb") as stream:
            rc = subprocess.run(
                ["make", "-C", "test", *(["LIB=../../models"] if path.name in PANELS else [])],
                cwd=base / "source",
                timeout=600,
                stdout=stream,
                stderr=subprocess.STDOUT,
            ).returncode
        text = log.read_text()
        signature = (
            f"PASS trials=260 checks={expected} guards=37"
            if "accumulator" in path.name or "dsp-review" in path.name
            else f"PASS trials=276 checks={expected}"
        )
        if path.name in PANELS:
            trials, guards = ((788,37) if PANELS[path.name] in SINGLE else (848,18) if PANELS[path.name] in DUAL else
                              (288,18) if PANELS[path.name]=="mask" else (260,37))
            signature=f"PASS trials={trials} checks={expected} guards={guards}"
        require(
            rc == 0 and signature in text,
            "unexpected HDL result for " + path.name + " in " + str(log),
        )
        if "accumulator" in path.name:
            demo = subprocess.check_output(
                [sys.executable, "-m", "bench.accumulator", "compile", "example.json"],
                cwd=base / "operator",
                timeout=120,
                text=True,
            )
            actions = [json.loads(line) for line in demo.splitlines()]
            require(
                len(actions) == 40
                and all(
                    r["evidence"] == "accumulator_fixture" and r["index"] == i
                    for i, r in enumerate(actions)
                ),
                "controller example mismatch",
            )
        if "dsp-review" in path.name:
            output = subprocess.check_output(
                [sys.executable, "verify.py", "--recover", "reports"],
                cwd=base, text=True, timeout=120,
            )
            require("Verified both 96-file runs." in output and "HOLD" in output and
                    sum(1 for f in (base / "reports").rglob("*") if f.is_file()) == 192,
                    "DSP report restore")
            subprocess.run(
                [sys.executable, "-m", "bench.feedback", "exercise", "example"],
                cwd=base / "operator", check=True, timeout=150, stdout=subprocess.DEVNULL,
            )
            demo=base / "operator/example"
            summary=json.loads((demo / "analysis.json").read_bytes())
            require(summary["evidence"] == "synthetic_fixture" and len(summary["events"]) == 53,
                    "synthetic exercise incomplete")
            details = subprocess.check_output(
                [sys.executable, "-m", "bench.feedback", "replay", "example/plan.json",
                 "example/exercise.txt", "example/raw", "--published", (demo/"pin.txt").read_text().strip()],
                cwd=base / "operator", timeout=150,
            )
            require(json.loads(details)==summary, "repeated exercise changed")
        if path.name == "silicon-verdict-calibration-practice.zip":
            message = subprocess.check_output(
                [sys.executable, "verify.py", "--recover", "reports"],
                cwd=base, text=True, timeout=300,
            )
            require("220 reports" in message and "HOLD" in message and
                    sum(1 for f in (base / "reports").rglob("*") if f.is_file()) == 220,
                    "incomplete calibration reports")
            replay = subprocess.check_output(
                [sys.executable, "-m", "bench.rtl"],
                cwd=base / "source", text=True, timeout=360,
            )
            require("272 firmware trials and 14688 byte reads" in replay,
                    "partial calibration firmware replay")
        if path.name == "silicon-verdict-outline-review.zip":
            outcome = subprocess.run(
                [sys.executable, "verify.py", "--recover", "reports", "--gate"],
                cwd=base, text=True, capture_output=True, timeout=300,
            )
            require(
                outcome.returncode == 2 and "133 reports" in outcome.stdout
                and "HOLD" in outcome.stdout
                and sum(f.is_file() for f in (base / "reports").rglob("*")) == 133,
                "missing reports or wrong gate",
            )
            for args, signature in [
                (["-m", "bench.rtl"], "272 firmware trials and 14688 byte reads"),
                (["trials.py"], "24 frozen probes, 1296 simulated byte reads, 504 decoder checks"),
            ]:
                message = subprocess.check_output(
                    [sys.executable, *args], cwd=base / "source", text=True, timeout=360,
                )
                require(signature in message, "outline rehearsal incomplete")
        if path.name in PANELS:
            layout=PANELS[path.name]
            sandbox=base/"operator"
            message=subprocess.run(
                [sys.executable,"verify.py","--recover","reports","--diagnostic","separate-diagnostic.gds","--gate"],
                cwd=base,text=True,capture_output=True,timeout=320)
            info=json.loads(parts["review.json"])
            require(message.returncode==2 and "Verified 192 reports" in message.stdout and "HOLD" in message.stdout
                and sum(f.is_file() for f in (base/"reports").rglob("*"))==192
                and digest(base/"separate-diagnostic.gds")==info["diagnostic_gds_sha256"]!=identity,
                "wrong panel gate or separate diagnostic")
            if layout in SINGLE:
                tasks = (["unittest", "bench.fourway.test_rig"],
                         ["bench.fourway", "exercise", layout, "exercise"],
                         ["bench.fourway.wires", layout, "registered/"+layout])
                subprocess.run([sys.executable, "experiment/independent.py"], cwd=base,
                               check=True, timeout=600, stdout=subprocess.DEVNULL)
                demo = subprocess.check_output([sys.executable, "fpga/four_serial.py", layout],
                                               cwd=sandbox, timeout=300)
                require(json.loads(demo)["validated_replies"]==52,"four-way UART playback")
            elif layout in DUAL:
                tasks = (["unittest","bench.mixed.test_mixed"],
                         ["bench.mixed","exercise",layout,"product","exercise"],
                         ["bench.mixed","exercise",layout,"filter","filter-demo","--timing-only"],
                         ["bench.mixed.wires",layout,"registered/"+layout],
                         ["bench.mixed.readback",layout,"--replay","registered/"+layout])
                subprocess.run([sys.executable, "experiment/orders/recount.py"], cwd=base,
                               check=True,timeout=600,stdout=subprocess.DEVNULL)
            else:
                tasks = (["bench.panels","exercise",layout,"exercise"],
                         ["bench.panels.wires",layout,"registered/"+layout],
                         ["bench.panels.readback","--layout",layout,"--directory","registered"])
            for task in tasks:
                subprocess.run([sys.executable,"-m",*task],cwd=sandbox,check=True,
                               timeout=22500 if task[0].endswith(".wires") else 1200,
                               stdout=subprocess.DEVNULL)
            frames=json.loads((sandbox/"registered"/layout/"result.json").read_bytes())
            summary=json.loads((sandbox/"exercise/analysis.json").read_bytes())
            if layout in SINGLE:
                reads=frames["read_bytes"]
                require(frames["tests"]==1183 and set(frames["faults"])=={"extra","short","preflight"},
                        "incomplete protocol replay")
            elif layout in DUAL:
                other=json.loads((sandbox/"filter-demo/analysis.json").read_bytes())
                require(other["family"]=="filter" and len(other["events"])==53
                        and other["source"]=="offline_fixture" and other["origin_verified"] is False
                        and summary["family"]=="product", "filter exercise or product identity")
                reads=frames["read_bytes"]
            else:
                reads=frames["reads"]
            require(reads==(302848 if layout in SINGLE else 324608 if layout in DUAL else 140288 if layout=="mask" else 3024)
                and frames["physical"] is summary["origin_verified"] is False
                and summary["source"]=="offline_fixture" and len(summary["events"])==(116 if layout in SINGLE else 80 if layout in DUAL else 68),
                "incomplete panel verification")
        if "practice" in path.name:
            subprocess.run(
                [sys.executable, "chip_score.py", "self-test"],
                cwd=base / "source",
                check=True,
                timeout=300,
                stdout=subprocess.DEVNULL,
            )
    print(path.name, identity, expected, "checks", flush=True)
    return dict(
        gds_sha256=identity, standalone_checks=expected, approved_for_submission=False
    )


def checked(path):
    meta = json.loads((path / INDEX).read_bytes())
    names = set(EXPORTS) | set(meta["review_kits"])
    if meta["full_git_snapshot"]:
        names.update(PORTABLE)
        require(
            json.loads((path / "public-history.json").read_bytes())["revision"]
            == meta["commit"],
            "snapshot revision differs",
        )
    require(
        meta["schema"] == "sv-research-release-v1"
        and re.fullmatch("[a-f0-9]{40}", meta["commit"])
        and meta["hardware_measurements"] == 0
        and meta["approved_for_submission"] is False,
        "invalid source record",
    )
    require(
        set(meta["review_kits"]) == {"silicon-verdict-" + s + ".zip" for s in TESTS},
        "review inventory",
    )
    files(path, names | {INDEX})
    require(set(meta["files"]) == names, "source inventory")
    for name in names:
        d = meta["files"][name]
        require(
            d["sha256"] == digest(path / name)
            and d["bytes"] == (path / name).stat().st_size,
            "release integrity " + name,
        )
        if name in meta["review_kits"]:
            require(
                meta["review_kits"][name]["gds_sha256"] == kit(path / name)[1],
                "design identity",
            )
    for suffix, count in TESTS.items():
        entry = meta["review_kits"]["silicon-verdict-" + suffix + ".zip"]
        require(
            entry["standalone_checks"] == count
            and entry["approved_for_submission"] is False,
            "incomplete project self-check",
        )
    print(
        "Distribution verified at", meta["commit"], len(names), "payloads", flush=True
    )
    return meta


def copy_snapshot(source, dest, link_bundle=False):
    """Share an immutable large bundle only on explicit request."""
    for name in PORTABLE:
        old, new = source / name, dest / name
        require(old.is_file() and not old.is_symlink(), "unsafe snapshot")
        require(not new.exists() and not new.is_symlink(), "existing destination")
        if link_bundle and name == PORTABLE[0]:
            os.link(old, new)
        else:
            shutil.copyfile(old, new)


def package(dest, online, portable, link_bundle=False):
    revision = git("rev-parse", "HEAD").decode().strip()
    require(
        (ROOT / "scripts/distribute.py").read_bytes()
        == git("show", revision + ":scripts/distribute.py"),
        "build the release with its own committed distributor",
    )
    require(
        not git("status", "--porcelain", "--untracked-files=no"),
        "tracked inputs changed",
    )
    subprocess.run(
        [sys.executable, "-B", "scripts/carry_package.py", "--check", "--icarus"],
        cwd=ROOT, check=True, timeout=2400,
    )
    dest.mkdir(parents=True, exist_ok=False)
    work = ROOT / "build/distribution-tests" / revision
    work.mkdir(parents=True, exist_ok=True)
    for label in ("kit", "probe", "contest", "calibration", "accumulator", "recurrence", "outline", "panels.package", "fourway"):
        module = "bench.lineage.outline.package" if label == "outline" else "manufacturing." + label
        args = [sys.executable, "-m", module, "--out", dest]
        if label in ("contest", "calibration", "outline", "panels.package", "fourway") and online:
            args.append("--fetch")
        with (work / (label + ".log")).open("wb") as f:
            rc = subprocess.run(
                args, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT,
                timeout=9000 if label in ("panels.package","fourway") else 900
            ).returncode
        if rc:
            raise ValueError((work / (label + ".log")).read_text()[-1500:])
    entries = {}
    for suffix, checks in TESTS.items():
        name = f"silicon-verdict-{suffix}.zip"
        entries[name] = exercise(dest / name, checks, work)
    for published, file in EXPORTS.items():
        require(
            (ROOT / file).read_bytes() == git("show", revision + ":" + file),
            "not the committed " + file,
        )
        shutil.copyfile(ROOT / file, dest / published)
    if portable:
        files(portable, PORTABLE)
        require(
            json.loads((portable / PORTABLE[2]).read_bytes())["revision"] == revision,
            "portable revision differs",
        )
        require(
            git(
                "bundle",
                "list-heads",
                str((portable / PORTABLE[0]).resolve()),
                "refs/heads/main",
            )
            .decode()
            .split()
            == [revision, "refs/heads/main"],
            "bundle head",
        )
        copy_snapshot(portable, dest, link_bundle)
    require(
        git("rev-parse", "HEAD").decode().strip() == revision
        and not git("status", "--porcelain", "--untracked-files=no"),
        "revision changed during build",
    )
    items = {
        f.name: dict(sha256=digest(f), bytes=f.stat().st_size)
        for f in sorted(dest.iterdir())
    }
    manifest = dict(
        schema="sv-research-release-v1",
        commit=revision,
        hardware_measurements=0,
        approved_for_submission=False,
        full_git_snapshot=bool(portable),
        review_kits=entries,
        files=items,
    )
    (dest / INDEX).write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    checksums = "".join(f"{digest(p)}  {p.name}\n" for p in sorted(dest.iterdir()))
    (dest / "SHA256SUMS").write_text(checksums)
    checked(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    parser.add_argument(
        "--fetch", action="store_true", help="load practice workflow objects by SHA"
    )
    parser.add_argument(
        "--portable", type=Path, help="audited public snapshot directory at this commit"
    )
    parser.add_argument(
        "--link-bundle", action="store_true",
        help="hard link a read-only portable bundle on the same volume",
    )
    args = parser.parse_args()
    require(not args.link_bundle or (args.out and args.portable), "linking needs --out and --portable")
    if args.check:
        require(not args.fetch and not args.portable, "checking is local only")
        checked(args.check)
    else:
        package(args.out.resolve(), args.fetch, args.portable, args.link_bundle)
