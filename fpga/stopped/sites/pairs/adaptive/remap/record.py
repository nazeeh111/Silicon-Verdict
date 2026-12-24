"""Portable records for alternative mapping, timing, pin simulation and logic."""

import argparse
import gzip
import io
import json
import re
import tarfile
import tempfile
import zlib
from pathlib import Path

from ..... import build
from ....check import MODES, formatted, need, sha
from . import columns, formal, model, score
from . import synthesis as s

BASE = s.HERE / "records"
TABLES = (
    "columns.bin.gz",
    "second-disabled.bin.z",
    "index.json",
    "readback.json",
    "score.json",
)
OBSERVED = (
    "post.v",
    "image.bin",
    "burst.pcf",
    "clocks.json",
    "tools.json",
    "observe.log",
    "arm.bin",
    "serial.bin",
    "held.bin",
    "arithmetic.json",
    "inputs.json",
    "pins.txt",
    "pins_tb.sv",
    "burst.json",
    "clock.json",
    "mapped-record.json",
    "probe-record.json",
)
MEMBERS = (*OBSERVED, "route.json", "formal.json", "inverted.log", "unaltered.log")


def safe_route(raw):
    """Keep every timing field, converting absolute HDL source paths to basenames."""

    def clean(item):
        if isinstance(item, list):
            return list(map(clean, item))
        if isinstance(item, dict):
            return {k: clean(v) for k, v in item.items()}
        if isinstance(item, str) and item.startswith("/"):
            return Path(item).name
        return item

    return formatted(clean(json.loads(raw)))


def archive(files, *, observations=False):
    allowed = (*OBSERVED, "route.json") if observations else MEMBERS
    need(set(files) == set(allowed), "unregistered file")
    out = io.BytesIO()
    with (
        gzip.GzipFile(fileobj=out, filename="", mode="wb", mtime=0) as compressed,
        tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as t,
    ):
        for name in sorted(files):
            val = files[name]
            if name not in ("image.bin", "arm.bin", "serial.bin", "held.bin"):
                need(
                    not re.search(
                        r"/(?:Users|home|private|var/folders|tmp)/",
                        val.decode("ascii"),
                    ),
                    "local path in " + name,
                )
            info = tarfile.TarInfo(name)
            info.mode = 0o644
            info.size = len(val)
            t.addfile(info, io.BytesIO(val))
    return out.getvalue()


def read(blob, *, observations=False):
    allowed = (*OBSERVED, "route.json") if observations else MEMBERS
    dec = zlib.decompressobj(31)
    plain = dec.decompress(blob, 8_000_001)
    need(
        dec.eof
        and not dec.unused_data
        and not dec.unconsumed_tail
        and len(plain) <= 8_000_000,
        "package size",
    )
    results = {}
    with tarfile.open(fileobj=io.BytesIO(plain), mode="r:") as t:
        for entry in t:
            need(
                entry.isreg()
                and entry.name in allowed
                and entry.name not in results
                and 0 < entry.size <= 3_000_000,
                "archive member",
            )
            results[entry.name] = t.extractfile(entry).read()
    need(set(results) == set(allowed), "missing member")
    return results


def stage(mode, pins, formal_root, trial_root, out, *, origin="macos"):
    files = {name: (pins / name).read_bytes() for name in OBSERVED}
    files["route.json"] = safe_route((pins / "route.json").read_bytes())
    files["formal.json"] = (formal_root / "formal.json").read_bytes()
    for label in ("inverted", "unaltered"):
        files[label + ".log"] = (formal_root / label / "solve.log").read_bytes()
    compressed = archive(files)
    need(read(compressed) == files, "readback")
    need(not out.exists(), "choose a new evidence directory")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        s.put(work, "experiment.tar.gz", compressed)
        for name in TABLES:
            s.put(work, name, (trial_root / name).read_bytes())
        doc = review(mode, work, origin=origin)
        # Stage in ordinary temporary storage. Never overwrite an existing
        # acquisition. Publish the receipt only after every file reads back.
        out.mkdir(exist_ok=False)
        for key, digest in doc["inputs"].items():
            s.put(out, key, (work / key).read_bytes())
            need(sha((out / key).read_bytes()) == digest, "partial evidence")
        s.put(out, "receipt.json", formatted(doc))
    return doc


def verify_pins(mode, raw, root, *, origin="macos"):
    image, logic = model.identity(mode, origin)
    for name, value in raw.items():
        s.put(root, name, value)
    need(
        sha(raw["image.bin"]) == image and sha(raw["post.v"]) == logic,
        "image",
    )
    mapped = json.loads(raw["mapped-record.json"])
    src = build.sources(mode)
    need(
        mapped["mode"] == mode
        and mapped["freeze"] == s.FREEZE
        and mapped["plan"] == s.PLAN
        and mapped["probes"] == s.PROBES
        and mapped["map"] == s.PROGRAM
        and mapped["route"] == s.ROUTE
        and mapped["source"]
        == {k: sha(src[k]) for k in ("core.v", "uart.v", "session.v", "burst.pcf")}
        and mapped["decoded"] == logic
        and mapped["image"] == image
        and mapped["clocks"] == sha(raw["clocks.json"])
        and mapped["tools"] == sha(raw["tools.json"])
        and not mapped["cells"].get("SB_CARRY")
        and mapped["cells"]["SB_LUT4"] > 0
        and mapped["timing"] == build.timing(json.loads(raw["route.json"]))
        and mapped["physical"] is mapped["approved"] is False
        and mapped["decision"] == "HOLD",
        "route report",
    )
    need(
        raw["burst.pcf"] == src["burst.pcf"]
        and json.loads(raw["clocks.json"])["flops"] == {"CLK": 389, "BURST": 144},
        "pins or clocks",
    )
    pin_files = ("held.bin", "serial.bin", "arm.bin", "arithmetic.json", "inputs.json")
    expected = {
        **mapped,
        "probe": {k: sha(raw[k]) for k in pin_files},
        "fixture": sha(raw["pins_tb.sv"]),
        "stimulus": sha(raw["pins.txt"]),
        "log": sha(raw["observe.log"]),
    }
    need(formatted(expected) == raw["probe-record.json"], "passive verification")
    runs = {}
    for key, invert in (("inverted", True), ("unaltered", False)):
        report = raw[key + ".log"]
        formal.verify_result(report.decode("ascii"), invert)
        runs[key] = {
            "source": sha(formal.harness(mode, root, invert, origin=origin)),
            "query": formal.proof.query(invert),
            "outcome": "counterexample" if invert else "proved",
            "log": sha(report),
        }
    need(
        formatted(
            {
                "mode": mode,
                "logic": logic,
                "image": image,
                "proofs": runs,
                "physical": False,
                "approved": False,
                "decision": "HOLD",
            }
        )
        == raw["formal.json"],
        "formal replay",
    )
    return mapped


def review(mode, store, export=None, *, origin="macos"):
    files = {k: sha((store / k).read_bytes()) for k in (*TABLES, "experiment.tar.gz")}
    raw = read((store / "experiment.tar.gz").read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        mapped = verify_pins(mode, raw, root, origin=origin)
        trial = model.Trial(mode, root, origin=origin)
        verdict = score.compute(mode, root, store, origin=origin)
        need(
            formatted(verdict) == (store / "score.json").read_bytes(), "transfer score"
        )
        if export:
            export.mkdir(parents=True, exist_ok=False)
            for key, v in raw.items():
                s.put(export, key, v)
            with (export / "samples.bin").open("xb") as fp:
                columns.verify(trial, store, sink=fp)
    return {
        "mode": mode,
        "inputs": files,
        "members": {k: sha(v) for k, v in raw.items()},
        "timing": mapped["timing"],
        "cases": len(trial.cases),
        "shared": len(trial.panel),
        "image": mapped["image"],
        "logic": mapped["decoded"],
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def verify(mode, folder=None, export=None, *, origin="macos"):
    need(folder is not None or origin == "macos", "explicit native evidence folder")
    root = BASE / mode if folder is None else folder
    result = review(mode, root, export, origin=origin)
    need((root / "receipt.json").read_bytes() == formatted(result), "recorded manifest")
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("--stage", nargs=3, type=Path, metavar=("PINS", "FORMAL", "TABLES"))
    ap.add_argument("--export", type=Path)
    args = ap.parse_args()
    if args.stage:
        stage(args.mode, *args.stage, BASE / args.mode)
    result = verify(args.mode, export=args.export)
    print(
        args.mode,
        result["shared"],
        "shared sites,",
        result["cases"],
        "simulated cases. HOLD",
    )
