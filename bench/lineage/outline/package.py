"""Recover a byte-preserving review kit for the Johnson 2x2 diagnostic macro."""

import argparse
import io
import json
import tempfile
import zipfile
from pathlib import Path

from manufacturing.kit import archive
from manufacturing.records import digest, formatted, from_zip, require, tree

from . import check, sources, stage
from . import kit_verify as verify

NAME = "silicon-verdict-outline-review.zip"
GUIDE = """# Four-tile register experiment

**HOLD. Review only. No physical measurements.** The original workflow ZIP
is byte-for-byte intact. Its bare design has four open global density markers.
A separate construction clears the specified standalone checks. The checker
reconstructs every inserted boundary in memory. The modified stream has no
post-fill timing clearance and is excluded from this kit. Neither version
has integrated signoff. Do not submit, program, order or connect hardware.

Compare the outer SHA-256 with your independent release copy. Use Python 3.12
or later, GNU Make and Icarus Verilog. No network or PDK is required here.

~~~sh
python3 verify.py --recover reports
make -C source/test
cd source
python3 -m bench.rtl
python3 trials.py
~~~

The first command restores exactly 96 layout files, 30 timing files and seven
device reports. Choose a fresh name for each restore. Omitting --recover checks
the same results without writing them. Adding --gate returns status 2 on HOLD.
The next commands run the RTL test, replay the board protocol and exercise all
24 frozen selections in simulation. The two final rising edges need one stable
command. Never infer pulse spacing from readout values.

The trial program keeps the changes of a single input bit and reads all 54
bytes per trial. In zero-delay simulation every observed target must update.
The program then changes the recorded bytes in memory to test the old, new,
split, ordered and reverse patterns. It also injects unstable data, bad
preload, wrong diagnostics and reference failures. These deliberately
altered bytes are unit tests. They cannot be interpreted as circuit faults.
The six policies keep their original denominators and duplicate trials.

See checks/result.json for the complete pre-fill timing study. The two
positive trials at 25 ps both test subtraction against Prefix. They are one
design comparison. Driver and carrier, residual error, environment and fill
remain unresolved. For a fresh EDA run use the locked workflow and PDK
listed in checks/layout.json and the reproduction commands in
bench/lineage/outline/README.md in the source repository.
"""


def scripts():
    return {
        "README.md": GUIDE.encode(),
        "verify.py": (stage.ROOT / "kit_verify.py").read_bytes(),
        "source/trials.py": (stage.ROOT / "kit_trials.py").read_bytes(),
    }


def verify_package(parts):
    require(all(parts[k] == v for k, v in scripts().items()), "unexpected kit programs")
    files = verify.checked(parts)
    reference = check.document(check.DEST / "layout.json", check.LAYOUT)
    # Revalidate the full routed endpoint reports from inside this archive.
    groups = {}
    for k in verify.LOCKS:
        groups[k] = {
            name.split("/", 1)[1]: v
            for name, v in files.items()
            if name.startswith(k + "/")
        }
    sources.extent(groups["layout"], "2x2")
    case = json.loads(
        groups["timing"]["audit/outline-study/2x2/reports/implementation.json"]
    )
    check.timing.validate_impl("2x2", reference, case)
    check.endpoints.recount(
        case,
        groups["layout"],
        groups["timing"],
        "audit/experiments/outline_2x2/",
        shape="2x2",
    )
    return files


def reports(parts, pairs):
    cache = {}
    for group, table in pairs.items():
        raw = table["manifest.json"]
        pin, count = verify.LOCKS[group]
        require(digest(raw) == pin, "invalid " + group + " receipt")
        parts["checks/" + group + "-manifest.json"] = raw
        roster = json.loads(raw)["files"]
        require(len(roster) == count, "wrong report count")
        for path, h in roster.items():
            require(digest(table[path]) == h, "different " + path)
            cache[h] = table[path]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as f:
        for h, payload in sorted(cache.items()):
            f.writestr(
                zipfile.ZipInfo(h),
                payload,
                compress_type=zipfile.ZIP_BZIP2,
                compresslevel=9,
            )
    parts["reports.zip"] = buf.getvalue()


def assemble(fetch=False):
    parts = scripts()
    for k, pin in verify.INPUTS.items():
        root = check.DEST if k in ("run.json", "layout.json") else stage.ROOT
        item = (root / k).read_bytes()
        require(digest(item) == pin, "different " + k)
        parts["checks/" + k] = item
    layout, data = sources.inspect("2x2", fetch)
    require(formatted(layout) == parts["checks/layout.json"], "wrong layout")
    require(
        check.construction(True, fetch)["strict_construction"], "missing construction"
    )
    record = json.loads(parts["checks/run.json"])
    parts["original/tt_submission.zip"] = tree(record["kit_tree"])["tt_submission.zip"]
    _, timing = check.inventory_for("outline-check", True, fetch)
    _, devices = check.inventory_for("outline-devices", True, fetch)
    for k, d in [("outline-check", timing), ("outline-devices", devices)]:
        d["manifest.json"] = (check.DEST / (k + "-receipt.json")).read_bytes()
    data["manifest.json"] = tree(record["evidence"])["manifest.json"]
    reports(parts, {"layout": data, "timing": timing, "devices": devices})
    sources.WORK.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(
        dir=sources.WORK, ignore_cleanup_errors=True
    ) as folder:
        project = stage.stage(Path(folder) / "chip", "2x2")
        for name in stage.locked()["designs"]["2x2"]["checks"]:
            parts["source/" + name] = (project / name).read_bytes()
    fill = json.loads(devices["audit/outline_2x2/density.json"])["diagnostic"][
        "diagnostic"
    ]
    parts["review.json"] = formatted(verify.describe(layout, fill))
    parts["SHA256SUMS"] = verify.inventory(parts)
    verify_package(parts)
    raw = archive(parts)
    require(from_zip(raw) == parts, "review archive changed")
    return raw


def issue(out, fetch=False):
    buf = assemble(fetch)
    out.mkdir(parents=True, exist_ok=True)
    path = out / NAME
    if not path.exists():
        with path.open("xb") as f:
            f.write(buf)
    require(path.read_bytes() == buf, "existing artifact differs")
    print(digest(buf), len(buf), NAME, "HOLD")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--gate", action="store_true")
    args = cli.parse_args()
    if args.out:
        issue(args.out, args.fetch)
    else:
        verified = verify_package(from_zip(args.check.read_bytes()))
        print("Reports checked", len(verified), "HOLD")
    if args.gate:
        raise SystemExit(2)
