"""Recover or verify the four E-series controllers without opening hardware."""

import argparse
import json
import zlib
from pathlib import Path

from fpga import serial_image
from manufacturing.records import digest, formatted, require

from . import protocol as wire

RUN = "52143540591"
COMMIT = "51f8a830db599ddb686039383e23c9f23466573c"
SOURCE = "eae725d07a7c1e9bb9b77892cfffc18271ba46f4"
SEAL = "9677400c3e908274705c76f0ec263ecb56ef3cabdaffe0ce20ea23bdbff8b15d"
ROOT = Path(__file__).resolve().parent / "records"
STAGE = "dualpol-board"
PREFIX = "audit/offset-reports/"
COUNT = 2409
PINS = (0, 1, 2, 3, 4, 5, 6, 23, 25, 25)


def read(path):
    if path.suffix == ".z":
        decoder = zlib.decompressobj()
        data = decoder.decompress(path.read_bytes(), 1_000_000)
        require(decoder.eof and not decoder.unused_data, "wrong compressed record")
        return data
    return path.read_bytes()


def location(mode, name):
    tail = ".z" if name in ("frames.json", "route.json") else ""
    return ROOT / mode / (name + tail)


def header(blob):
    require(digest(blob) == SEAL, "board evidence changed")
    receipt = json.loads(blob)
    record = receipt["manifest"]
    require(
        record["head_sha"] == SOURCE
        and record["conclusion"] == "success"
        and receipt["physical"] is receipt["approved"] is False
        and receipt["pin"]["commit"] == COMMIT
        and receipt["pin"]["run"] == RUN
        and set(record["files"])
        == {PREFIX + m + "/" + n for m in wire.LAYOUTS for n in serial_image.ARTIFACTS},
        "unexpected archive",
    )
    return record["files"]


def recover(fetch):
    """Use the Git evidence commit, preserving every existing local byte."""
    from asic.recurrence import archives

    if fetch:
        import subprocess

        from manufacturing.records import REPOSITORY

        subprocess.run(
            ["git", "fetch", "--no-tags", REPOSITORY + ".git", COMMIT], check=True
        )
    pin, data = archives.seal(RUN, COMMIT, STAGE)
    summary = formatted(pin)
    header(summary)
    items = {ROOT / "archive.json": summary}
    for mode in wire.LAYOUTS:
        for name in serial_image.ARTIFACTS:
            items[location(mode, name)] = data[PREFIX + mode + "/" + name]
    for path, blob in items.items():
        require(
            path.resolve() == path and (not path.exists() or read(path) == blob),
            "existing bytes differ or linked path",
        )
    for path, blob in items.items():
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                out.write(zlib.compress(blob, 9) if path.suffix == ".z" else blob)


def material(mode):
    wire.order(mode)
    return {name: read(location(mode, name)) for name in serial_image.ARTIFACTS}


def audit(mode, data):
    hashes = header((ROOT / "archive.json").read_bytes())
    require(
        set(data) == set(serial_image.ARTIFACTS)
        and all(digest(v) == hashes[PREFIX + mode + "/" + k] for k, v in data.items()),
        "image or record differs",
    )
    summary = json.loads(data["summary.json"])
    frames = json.loads(data["frames.json"])
    require(
        summary["layout"] == mode
        and summary["schema"] == "sv-dualpol-image-1"
        and summary["evidence"] == "fpga_simulation"
        and summary["approved"] is summary["device_tested"] is False
        and summary["timing_measurements"] == 0
        and summary["seed"] == serial_image.SEED
        and summary["frames"] == len(frames["sessions"]) == COUNT
        and summary["top"]
        == {
            "pads": serial_image.PINS,
            "clock": "CLK",
            "registers": 516,
            "synchronizers": 2,
        }
        and summary["route"] == serial_image.timing(json.loads(data["route.json"]))
        and summary["files"]
        == {k: digest(v) for k, v in data.items() if k != "summary.json"}
        and (
            summary["session_controls"],
            summary["pin_controls_each"],
            summary["pin_replies_each"],
        )
        == (9, 5, 10),
        "layout, timing or evidence class",
    )
    sessions = frames["sessions"]
    require(
        frames["decoded"] == frames["logic"] == [sessions[i] for i in PINS],
        "pin mismatch",
    )
    tx, rx = (list(map(bytes.fromhex, col)) for col in zip(*sessions, strict=True))
    require(
        all(int.from_bytes(p[2:4], "little") == i for i, p in enumerate(tx)),
        "sequence gap",
    )
    wire.verify_run(mode, tx, rx)
    return summary, frames


def verify(mode, *, full=False, local=None):
    data = material(mode)
    summary, frames = audit(mode, data)
    result = {
        "mode": mode,
        "image": digest(data["controller.bin"]),
        "evidence": "fpga_simulation",
        "device_tested": False,
        "frames": len(frames["sessions"]),
        "decoded": len(frames["decoded"]),
        **summary["route"],
    }
    if full:
        from . import build

        require(
            summary["sources"]
            == {k: digest(v) for k, v in build.sources(mode).items()},
            "different RTL, testbench or clock schedule",
        )
        result["matching_historical_pairs"] = build.crosscheck(mode, frames["sessions"])
    if local is not None:
        # A byte-for-byte comparison is stronger than a matching frame transcript.
        for name in serial_image.ARTIFACTS:
            require(
                (local / mode / name).read_bytes() == data[name],
                "local build differs " + mode + "/" + name,
            )
        result["identical_files"] = len(data)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--recover", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--full", action="store_true")
    p.add_argument("--local", type=Path)
    args = p.parse_args()
    if args.fetch and not args.recover:
        p.error("--fetch requires --recover")
    if args.recover:
        recover(args.fetch)
    for key in wire.LAYOUTS:
        print(
            json.dumps(verify(key, full=args.full, local=args.local), sort_keys=True),
            flush=True,
        )
