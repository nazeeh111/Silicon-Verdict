"""Deterministic, data-only E controller kit. No port access during packaging."""

import argparse
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

from manufacturing.records import digest, require

from . import protocol as wire

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "output/replication/silicon-verdict-e-series.zip"
PREFIX = "silicon-verdict-e-series/"
DIR = "fpga/dualpol/"
SOURCES = [
    "LICENSE",
    "NOTICE",
    "benchmark/trace/upstream/LICENSE",
    "asic/carrytile/bypass/records/timing/endpoints.csv.z",
    "fpga/serial_image.py",
    "fpga/offset/offset.pcf",
    "fpga/four_serial.py",
    "fpga/carrytile/__init__.py",
    "fpga/carrytile/acquire.py",
    "manufacturing/__init__.py",
    "manufacturing/records.py",
    *(
        "firmware/" + k + ".py"
        for k in ("carryspan", "carrytile", "tile_link", "fourway")
    ),
    *(
        DIR + k + ".py"
        for k in (
            "__init__",
            "bench",
            "protocol",
            "replay",
            "edges",
            "count",
            "endpoints",
            "test_bench",
            "report",
        )
    ),
    *(DIR + k + ".md" for k in ("internal", "ordering", "sampling", "launch")),
    DIR + "records/archive.json",
    *(
        DIR + "records/darwin-arm64/" + k
        for k in ("summary.json", "route.public.json.z", "controller.bin")
    ),
    *(
        DIR + "edges/" + k
        for k in (
            "summary.json",
            "receipt.json",
            "hold.json.z",
            "order.csv",
            "order.json.z",
            "limits.json.z",
        )
    ),
    *(
        DIR + "records/" + mode + "/" + k
        for mode in wire.LAYOUTS
        for k in ("controller.bin", "summary.json", "frames.json.z", "route.json.z")
    ),
    *(DIR + "edges/" + mode + "/ports.json.z" for mode in wire.LAYOUTS),
]


def files():
    require(len(SOURCES) == len(set(SOURCES)), "duplicate kit source")
    items = {path: (ROOT / path).read_bytes() for path in SOURCES}
    items["README.md"] = (ROOT / DIR / "kit.md").read_bytes()
    for namespace in ("fpga", "firmware"):
        items[namespace + "/__init__.py"] = b""
    items["SHA256SUMS"] = "".join(
        f"{digest(items[p])}  {p}\n" for p in sorted(items)
    ).encode()
    return items


def build(items):
    binary = io.BytesIO()
    with zipfile.ZipFile(binary, "w", compression=zipfile.ZIP_STORED) as z:
        for name in sorted(items):
            info = zipfile.ZipInfo(PREFIX + name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, items[name])
    return binary.getvalue()


def exercise(binary, items):
    # Keep a directly runnable copy keyed by the tested archive, including
    # on filesystems where deleting temporary directory trees is restricted.
    tmp = ROOT / "build/dualpol-kit" / digest(binary)
    require(tmp.resolve() == tmp, "linked extraction")
    expected = {tmp / name: blob for name, blob in items.items()}
    folders = {p for file in expected for p in file.parents if tmp in p.parents}
    for p in tmp.rglob("*"):
        require(
            p.resolve() == p
            and (
                (p in folders and p.is_dir())
                or (p in expected and p.is_file() and p.read_bytes() == expected[p])
            ),
            "unexpected file in extracted kit",
        )
    with zipfile.ZipFile(io.BytesIO(binary)) as z:
        require(
            z.namelist() == [PREFIX + k for k in sorted(items)] and z.testzip() is None,
            "kit inventory or CRC",
        )
        for name, blob in items.items():
            target = tmp / name
            target.parent.mkdir(exist_ok=True, parents=True)
            require(z.read(PREFIX + name) == blob, "different kit input")
            if not target.exists():
                with target.open("xb") as f:
                    f.write(blob)
            require(target.read_bytes() == blob, "different local copy")

    def run(*args, expected=0):
        job = subprocess.run(
            [sys.executable, "-B", "-E", "-S", "-m", *args],
            cwd=tmp,
            timeout=1200,
            capture_output=True,
            text=True,
            check=False,
        )
        require(
            job.returncode == expected,
            "kit command " + str(args) + " " + job.stderr[-600:],
        )
        return job.stdout

    report = json.loads(run("fpga.dualpol.report"))
    require(
        report["fpga_sessions"] == 9636
        and report["asic_banks"] == 9660
        and report["totals"]["unresolved_registers"] == 170
        and not report["approved"],
        "portable evidence classification",
    )
    module = "fpga.dualpol.bench"
    for key in wire.LAYOUTS:
        demo = json.loads(run(module, "demo", key))
        first = demo["decoded"][0]
        require(
            not demo["hardware_authenticated"]
            and len(demo["decoded"]) == 10
            and first["q0"] == ("ffffffff" if key.endswith("-matched") else "00000000"),
            "wrong diagnostic",
        )
    command = [
        module,
        "plan",
        "carrytile-matched",
        "test.json",
        "--board",
        "fixture",
    ]
    prediction = json.loads(run(*command))
    saved = Path(tmp) / "test.json"
    require(prediction["sha256"] == digest(saved.read_bytes()), "plan drift")
    run(*command, expected=1)
    require(prediction["sha256"] == digest(saved.read_bytes()), "plan overwritten")
    saved.unlink()
    run("unittest", "fpga.dualpol.test_bench.Serial.test_tamper")
    print(
        "Verified four decodes, plan persistence and corruption controls in",
        tmp.relative_to(ROOT),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--exercise", action="store_true")
    args = parser.parse_args()
    content = files()
    archive = build(content)
    if args.write and not DEST.exists():
        DEST.parent.mkdir(parents=True, exist_ok=True)
        with DEST.open("xb") as f:
            f.write(archive)
    require(DEST.read_bytes() == archive, "kit changed")
    print(len(content), "files", len(archive), "bytes", digest(archive), flush=True)
    if args.exercise:
        exercise(archive, content)
