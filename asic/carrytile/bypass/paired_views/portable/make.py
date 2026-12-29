"""Build the self-contained routed comparison, or check a published download."""

import argparse
import io
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from characterization.library import CMOS, FIVE
from manufacturing.records import digest, formatted, require

from ...pair import package
from .. import gates, sta, stage
from . import review as lab

HOME = Path(__file__).resolve().parent
NAME = "silicon-verdict-e-routed"
ARCHIVE = stage.ROOT / "output/replication" / (NAME + ".zip")
RECEIPT = HOME / "issued.json"
LOGIC = "3d4ca549bf18e1f8d7f195a1e7020c68b125bc0009eea1cdfb33d5e6e62f8155"
GEOMETRY = "afd11ed9d6efc8dc3913180de924d45238ae1df5a3e6882a89177f4fe112ed08"
INPUTS = ("identity.json", "timing.json", "scans.json", "scans.bin.z")
LIMIT = 40_000_000


def masks():
    """Carry the exact comparison functions into the small offline tree."""
    raw = (stage.HERE / "geometry.py").read_bytes()
    require(digest(raw) == GEOMETRY, "geometry source")
    functions = raw[
        raw.index(b"def read(db, path, names):") : raw.index(b"def main():")
    ]
    return (
        b'"""Comparison functions from paired_views/geometry.py with standalone imports."""\n\n'
        b"from collections import Counter\nimport json\n\n"
        b"from logic.replay import OLD, TOPS, check as require, sha as digest\n\n\n"
        b"def formatted(obj):\n"
        b'    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\\n").encode()\n\n\n'
        + functions.rstrip()
        + b"\n"
    )


def logic():
    raw = package.ARCHIVE.read_bytes()
    require(digest(raw) == LOGIC, "different RTL kit")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        prefix = package.NAME + "/"
        return {"logic/" + p.removeprefix(prefix): z.read(p) for p in z.namelist()}


def local():
    """Everything verifiable from the shallow checkout without Git, PDK or EDA."""
    files = logic()
    files.update({p: (stage.ROOT / p).read_bytes() for p in ("LICENSE", "NOTICE")})
    files.update({p: (stage.HERE / p).read_bytes() for p in INPUTS})
    files["README.md"] = (HOME / "README.md").read_bytes()
    files["masks.py"] = masks()
    files["origins/cmos5l.json"] = (
        stage.ROOT / "characterization/cmos5l.json"
    ).read_bytes()
    files["origins/requirements-tests.txt"] = (
        stage.ROOT / "scripts/requirements-tests.txt"
    ).read_bytes()
    require(json.loads(files["origins/cmos5l.json"]) == FIVE, "model registry")
    require(
        stage.TOPS == lab.NAMES
        and sta.d.CORNERS == lab.CORNERS
        and gates.ATTEMPTS == lab.COUNTS,
        "experiment",
    )
    for slot, top in enumerate(lab.NAMES):
        doc, net, sdc, spef = gates.timed_files(slot)
        files[f"{top}/submission/{top}.v"] = net
        files[f"{top}/submission/{top}.nom.spef"] = spef
        files[f"{top}/final/sdc/{top}.sdc"] = sdc
        for mask in (None, 0, 1, 2, 3):
            choice = "base" if mask is None else "arithmetic"
            program = sta.setup(doc["registers"], choice, name=top, mask=mask)
            tag = "base" if mask is None else str(mask)
            files[f"queries/{top}/{tag}.tcl"] = program.encode()
    return files


def cell_paths():
    return {
        **{name: "verilog/" + name for name in lab.MODELS},
        **{c + ".lib": "lib/" + sta.timing.library(c).name for c in lab.CORNERS},
    }


def inventory(items):
    return formatted(
        {
            "schema": "sv-e-offline-1",
            **lab.HOLD,
            "reader_template_sha256": digest((HOME / "review.py").read_bytes()),
            "files": {
                p: {"bytes": len(data), "sha256": digest(data)}
                for p, data in items.items()
            },
        }
    )


def reader(manifest):
    src = (HOME / "review.py").read_bytes()
    require(
        src.count(lab.SEAL.encode()) == 1 and lab.SEAL == "@INVENTORY_SHA256@",
        "review template",
    )
    return src.replace(lab.SEAL.encode(), digest(manifest).encode())


def content(items):
    required = local()
    require(
        all(items.get(k) == v for k, v in required.items()), "different checkout inputs"
    )
    extra = {"both.gds"}
    for t in lab.NAMES:
        extra.update(f"{t}/{p}" for p in stage.views(t))
        extra.update(f"origins/{t}.{kind}" for kind in ("json", "oas"))
    for k, p in cell_paths().items():
        name = "cells/" + k
        extra.add(name)
        require(digest(items[name]) == FIVE["files"][p], "cell digest " + k)
    require(
        items.keys() == extra | required.keys(),
        "incomplete, duplicate or extra content",
    )
    parents = lab.layouts(items)
    lab.timing(items)
    for i, top in enumerate(lab.NAMES):
        for p, kind in stage.views(stage.TOP).items():
            changed = stage.change(parents[i][p], kind, stage.TOP, top)
            require(
                changed == items[top + "/" + p.replace(stage.TOP, top)],
                "irreversible " + p,
            )
    merged, report = stage.gds.merge(
        [items[f"{t}/submission/{t}.gds"] for t in lab.NAMES], lab.NAMES
    )
    report["sha256"] = digest(merged)
    require(
        merged == items["both.gds"]
        and report == json.loads(items["identity.json"])["unplaced_library"],
        "merged roots differ",
    )
    require(sum(map(len, items.values())) <= LIMIT, "kit too large")
    receipt = inventory(items)
    return {**items, "inventory.json": receipt, "review.py": reader(receipt)}


def create(repo):
    print("Checking the logic and archived timing inputs", flush=True)
    items = local()
    print("Recovering the two historical designs", flush=True)
    issued, originals, _ = stage.checked(repo)
    for k, v in issued.items():
        require(items.get(k, v) == v, "different routed input")
        items[k] = v
    for t, pin, source in zip(lab.NAMES, stage.inventory(), originals, strict=True):
        items[f"origins/{t}.json"] = stage.blobs(
            repo, pin["evidence"], ["manifest.json"]
        )["manifest.json"]
        items[f"origins/{t}.oas"] = source[f"submission/{stage.TOP}.oas"]
    for k, p in cell_paths().items():
        items["cells/" + k] = (CMOS / p).read_bytes()
    print("Checking both roots and every cell library", flush=True)
    return content(items)


def pack(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name in sorted(files):
            item = zipfile.ZipInfo(NAME + "/" + name, (1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(
                item, files[name], compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
            )
    return out.getvalue()


def decode(raw):
    require(
        0 < len(raw) < LIMIT
        and raw.startswith(b"PK\x03\x04")
        and raw.endswith(b"\0\0"),
        "zip size or format",
    )
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        info = z.infolist()
        require(
            not z.comment
            and 1 <= len(info) <= 160
            and sum(i.file_size for i in info) < LIMIT,
            "archive inventory",
        )
        prior = ""
        folded = set()
        result = {}
        for entry in info:
            prefix = NAME + "/"
            name = entry.filename.removeprefix(prefix)
            require(
                entry.orig_filename == entry.filename == prefix + name
                and name > prior
                and name.casefold() not in folded
                and entry.external_attr == 0o100644 << 16
                and entry.date_time == (1980, 1, 1, 0, 0, 0)
                and entry.create_system == 3
                and entry.compress_type == zipfile.ZIP_DEFLATED
                and not entry.flag_bits
                and not entry.extra
                and not entry.comment
                and all(
                    re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.+-]*", p)
                    and not p.endswith(".")
                    for p in name.split("/")
                ),
                "unsafe or noncanonical archive member",
            )
            prior = name
            folded.add(name.casefold())
            data = z.read(entry)
            require(len(data) == entry.file_size, "truncated file")
            result[name] = data
    return result


def inspect(raw):
    files = decode(raw)
    items = {n: v for n, v in files.items() if n not in ("inventory.json", "review.py")}
    require(content(items) == files, "different inventory or reader")
    return files


def summary(raw, files):
    return formatted(
        {
            "schema": "sv-e-download-1",
            **lab.HOLD,
            "name": ARCHIVE.name,
            "bytes": len(raw),
            "archive_sha256": digest(raw),
            "members": len(files),
            "expanded": sum(map(len, files.values())),
            "inventory_sha256": digest(files["inventory.json"]),
            "reader_sha256": digest(files["review.py"]),
            "timing_sha256": lab.TIMING,
            "functional_sha256": lab.SCANS,
            "geometry_sha256": lab.LAYOUT,
        }
    )


def checked():
    raw = ARCHIVE.read_bytes()
    require(
        digest(raw) == json.loads(RECEIPT.read_bytes())["archive_sha256"],
        "download digest",
    )
    files = inspect(raw)
    require(summary(raw, files) == RECEIPT.read_bytes(), "published receipt")
    return files


def write(path, files):
    require(
        path.absolute() == path.resolve() and not path.exists(),
        "new output directory required",
    )
    path.mkdir(parents=True)
    for k, v in files.items():
        leaf = path / k
        leaf.parent.mkdir(parents=True, exist_ok=True)
        with leaf.open("xb") as f:
            f.write(v)


def replay(files):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve() / NAME
        write(root, files)
        subprocess.run(
            [sys.executable, "-IB", "review.py"], cwd=root, check=True, timeout=180
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    pick = parser.add_mutually_exclusive_group()
    pick.add_argument(
        "--rebuild", action="store_true", help="compare every file with a fresh build"
    )
    pick.add_argument(
        "--record", action="store_true", help="create the initial zip and receipt once"
    )
    pick.add_argument(
        "--trial", type=Path, help="test a local candidate in a new directory"
    )
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="obtain both historical builds for assembly",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="write only the checked download contents in a new directory",
    )
    a = parser.parse_args()
    if a.fetch and not (a.rebuild or a.record or a.trial):
        parser.error("fetch requires a build")
    if a.out and (a.trial or a.record):
        parser.error("out applies only to a checked download")
    if a.rebuild or a.record or a.trial:
        with stage.repository(a.fetch) as repo:
            rebuilt = create(repo)
        if a.trial or a.record:
            raw = pack(rebuilt)
            files = inspect(raw)
            require(files == rebuilt, "different members")
            replay(files)
            if a.record:
                require(not ARCHIVE.exists() and not RECEIPT.exists(), "already issued")
                with ARCHIVE.open("xb") as out:
                    out.write(raw)
                with RECEIPT.open("xb") as out:
                    out.write(summary(raw, files))
                require(checked() == rebuilt, "write verification")
            else:
                write(a.trial, files)
            print(summary(raw, files).decode())
            return
    files = checked()
    if a.rebuild:
        require(files == rebuilt, "unpacked rebuild differs")
    replay(files)
    if a.out:
        write(a.out, files)
    print(len(files), "files. Two unplaced roots. HOLD.", digest(ARCHIVE.read_bytes()))


if __name__ == "__main__":
    main()
