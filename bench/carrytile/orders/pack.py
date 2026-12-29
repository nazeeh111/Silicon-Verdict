"""Build a small, offline, independently replayable timing and pin kit."""

import argparse
import io
import json
import struct
import subprocess
import sys
import tempfile
import zipfile
from itertools import product
from pathlib import Path

from asic.carrytile.bypass.design import write
from asic.carrytile.encoded import pins
from asic.carrytile.encoded.layout import stage
from manufacturing.records import digest, formatted, require

from . import replay, schedule

ROOT = schedule.ROOT
PROJECT = ROOT.parents[2]
DEST = PROJECT / "output/replication/silicon-verdict-orders.zip"


def payload():
    scores = schedule.read()[0]
    keys = product(
        stage.MODES,
        ("ff", "tt", "ss"),
        range(2),
        range(2),
        range(2),
        range(32),
        range(2),
    )
    require(stage.MODES == replay.CHIPS, "layout index")
    packed = struct.pack("<9216I", *(scores[k] for k in keys))
    require(replay.timing(packed) == scores, "packed period change")
    items = {
        "timing.u32le": packed,
        "LICENSE": (PROJECT / "LICENSE").read_bytes(),
        "Trace-RTL-LICENSE": (
            PROJECT / "benchmark/trace/upstream/LICENSE"
        ).read_bytes(),
        "rtl/pins.sv": (pins.HERE / "pins.sv").read_bytes(),
        "README.md": (ROOT / "kit.md").read_bytes(),
    }
    for name in ("replay.py", "results.json", "positions.json", "plan.md"):
        items[name] = (ROOT / name).read_bytes()
    for label in stage.MODES:
        folder = ROOT / "demo" / label
        for name in ("record.json", "rtl.bin.z", "mapped.bin.z", "routed.bin.z"):
            items["demo/" + label + "/" + name] = (folder / name).read_bytes()
        base, width = stage.split(label)
        source = pins.mapping.source(base, width)
        manifest = json.loads((folder / "record.json").read_bytes())
        require(digest(source) == manifest["files"]["rtl"]["dut.v"], "wrong logic")
        items["rtl/" + label + ".v"] = source
    require(len(items) == 39, "expected contents")
    items["index.json"] = formatted(
        {
            "schema": "sv-f-paired-demo-1",
            "decision": "HOLD",
            "physical": False,
            "approved": False,
            "measurements": 0,
            "sha256": {name: digest(raw) for name, raw in items.items()},
            "original_sha256": schedule.FILES,
        }
    )
    return items


def build(items):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        for k, raw in sorted(items.items()):
            row = zipfile.ZipInfo(k, (2026, 12, 29, 0, 0, 0))
            row.create_system = 3
            row.external_attr = 0o100644 << 16
            z.writestr(row, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return archive.getvalue()


def verify(blob, items):
    """Verify exact member content across hosts, independent of deflate version."""
    require(0 < len(blob) < 1_000_000, "unexpected download size")
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        require(archive.namelist() == sorted(items), "different members")
        for row in archive.infolist():
            name = row.filename
            require(
                row.file_size == len(items[name])
                and row.external_attr >> 16 == 0o100644
                and row.compress_type == zipfile.ZIP_DEFLATED
                and row.date_time == (2026, 12, 29, 0, 0, 0)
                and archive.read(row) == items[name],
                "altered download " + name,
            )


def independent(blob, simulate=False):
    items = payload()
    verify(blob, items)
    with tempfile.TemporaryDirectory(prefix="sv-order-check-") as tmp:
        root = Path(tmp)
        # All paths and bodies were checked against this checkout first.
        with zipfile.ZipFile(io.BytesIO(blob)) as package:
            package.extractall(root)
        cmd = [sys.executable, "-IB", "replay.py"]
        if simulate:
            cmd.append("--simulate-rtl")
        subprocess.run(cmd, cwd=root, check=True, timeout=3600)
        require(
            all((root / k).read_bytes() == v for k, v in items.items()),
            "changed inputs",
        )
    print(len(items), "files,", len(blob), "bytes, SHA256", digest(blob))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--simulate-rtl", action="store_true")
    args = parser.parse_args()
    files = payload()
    if args.save:
        compressed = build(files)
        require(compressed == build(files), "different rebuilds")
        independent(compressed, args.simulate_rtl)
        write(DEST.parent, {DEST.name: compressed})
        require(DEST.read_bytes() == compressed, "save failed")
    else:
        independent(DEST.read_bytes(), args.simulate_rtl)
