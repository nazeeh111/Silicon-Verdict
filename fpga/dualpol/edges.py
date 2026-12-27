"""Verify two Linux builds and a separate Darwin comparison. No device access."""

import argparse
import json
import zlib
from pathlib import Path

from fpga import serial_image
from manufacturing.records import digest, formatted, require

from . import count, replay
from . import protocol as wire

RUN = "52148657973"
COMMIT = "54f97e0848dd7f93dd6a831485b2c3d6eb75c1de"
STAGE = "dualpol-gates"
SHA = "654b0f38d5df5716d58f3bb4ae47c218c81c379bd480a2a8c3bfe645e224a39b"
REV = "81a03a9b9d4db6a72bdc1da8b3dc45fceb3c2a7f"
RECORDS = count.ARCHIVE
MAC = replay.ROOT / "darwin-arm64"


def archive(raw):
    require(digest(raw) == SHA, "unbound gate receipt")
    doc = json.loads(raw)
    m = doc["manifest"]
    require(
        m["conclusion"] == "success"
        and m["head_sha"] == REV
        and doc["pin"]["run"] == RUN
        and doc["pin"]["commit"] == COMMIT
        and doc["physical"] is doc["approved"] is False,
        "wrong gate run",
    )
    files = m["files"]
    first = replay.header((replay.ROOT / "archive.json").read_bytes())
    require(
        len(files) == 20 and all(files[k] == v for k, v in first.items()),
        "repeat differs",
    )
    return {mode: files[replay.PREFIX + mode + "/ports.bin"] for mode in wire.LAYOUTS}


def recover(fetch):
    from asic.recurrence import archives

    if fetch:
        import subprocess

        from manufacturing.records import REPOSITORY

        subprocess.run(
            ["git", "fetch", "--no-tags", REPOSITORY + ".git", COMMIT], check=True
        )
    receipt, data = archives.seal(RUN, COMMIT, STAGE)
    doc = formatted(receipt)
    hashes = archive(doc)
    files = {RECORDS / "receipt.json": doc}
    for mode, stamp in hashes.items():
        body = data[replay.PREFIX + mode + "/ports.bin"]
        require(digest(body) == stamp, "gate data changed")
        files[RECORDS / mode / "ports.json.z"] = body
    for path, body in files.items():
        require(
            path.resolve() == path and (not path.exists() or path.read_bytes() == body),
            "conflicting evidence",
        )
    for path, body in files.items():
        if not path.exists():
            path.parent.mkdir(exist_ok=True, parents=True)
            with path.open("xb") as f:
                f.write(body)


def host():
    doc = (MAC / "summary.json").read_bytes()
    report = replay.read(MAC / "route.public.json.z")
    require(
        digest(doc)
        == "8a474ccc9835acaa98f4525c9ca10a8bfad6d410992204ad43799a3eff42ff72"
        and digest(report)
        == "86611b4f6ffe549316900c0faf87ce78ef8a5ad9ec5053c7e71496389b00676d"
        and b"/Users/" not in report
        and report.count(b"OSS_CAD_SUITE/share/yosys/") == 26,
        "unrecognized host comparison",
    )
    mac = json.loads(doc)
    image = (MAC / "controller.bin").read_bytes()
    files = replay.material("carrytile-matched")
    linux = json.loads(files["summary.json"])
    require(
        mac.keys() == linux.keys()
        and all(mac[k] == linux[k] for k in mac.keys() - {"files", "route"})
        and mac["files"]["frames.json"] == digest(files["frames.json"])
        and mac["files"]["controller.bin"] == digest(image)
        and json.loads(report)["utilization"]
        == json.loads(files["route.json"])["utilization"]
        and serial_image.timing(json.loads(report)) == mac["route"],
        "different resources or responses",
    )
    difference = sum(
        a != b for a, b in zip(image, files["controller.bin"], strict=True)
    )
    require(len(image) == 104090 and difference == 12907, "changed bitstreams")
    return {
        "frames_sha256": mac["files"]["frames.json"],
        "unequal_image_bytes": difference,
        "darwin_arm64": mac["route"],
        "linux_x86_64": linux["route"],
    }


def record(mode):
    wire.order(mode)
    file = RECORDS / mode / "ports.json.z"
    seals = archive((RECORDS / "receipt.json").read_bytes())
    require(digest(file.read_bytes()) == seals[mode], "unbound gate data")
    return count.decode(file)


def check(full=False, local=None):
    if full:
        from . import probes
    raw = []
    for mode in wire.LAYOUTS:
        data = record(mode)
        _, frames = replay.audit(mode, replay.material(mode))
        if full:
            metadata, *_ = probes.prepare(mode)
            require(
                {k: v for k, v in data.items() if k not in ("banks", "samples")}
                == metadata,
                "reconstructed gate paths differ",
            )
        if local is not None:
            comparison = local / mode / "ports.json.z"
            require(
                digest(zlib.decompress(comparison.read_bytes()))
                == digest(formatted(data))
                and count.decode(comparison) == data,
                "gate replay changed",
            )
        raw.extend(count.score(mode, data, frames["sessions"]))
    require(len(raw) == 144, "incomplete targets")
    return {
        "schema": "sv-e-launch-1",
        "evidence": "functional_simulation",
        "physical": False,
        "approval": False,
        "asic_banks": 9660,
        "fpga_sessions": 9636,
        "host_comparison": host(),
        "pairs": count.summarize(raw),
        "rows": raw,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--full", action="store_true")
    p.add_argument("--recover", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--local", type=Path)
    args = p.parse_args()
    if args.fetch and not (args.recover or args.full):
        p.error("--fetch requires --full or --recover")
    if args.recover:
        recover(args.fetch)
    if args.full:
        from . import probes

        if args.fetch:
            probes.obtain(wire.LAYOUTS)
    result = check(args.full, args.local)
    path = RECORDS / "summary.json"
    body = formatted(result)
    if args.recover and not path.exists():
        with path.open("xb") as stream:
            stream.write(body)
    require(path.read_bytes() == body, "changed launch comparison")
    for key, number in result["pairs"].items():
        if key.startswith("all/"):
            print(key, number)
    print("Simulation only", digest(body))
