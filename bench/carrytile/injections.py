"""Verify the read-pulse recordings from the immutable public evidence branch."""

import argparse
import gzip
import json

from asic.recurrence import archives
from manufacturing.records import formatted

from . import edges, proof, read
from .read import HERE, digest, require

PIN = {
    "run": "50698284622",
    "commit": "4e46e6b41cc69074fd080fc70b9534a9a49cb074",
    "manifest_sha256": "6d62beedb5366fbbd5c60510f002ff377963aa274d6c473de482f46ab7763cea",
}
SOURCE = "7d8b6ccc53c8adf619ac7c7fd34a74036b1af043"
JOB = "tile-symbolic"
ROOT = proof.ROOT / "injections"


def file(path, data, bind):
    if bind and not path.exists():
        with path.open("xb") as f:
            f.write(data)
    require(path.read_bytes() == data, "injection record drift " + path.name)


def recover(bind=False, raw=False, fetch=False):
    if bind:
        receipt, archive = archives.seal(PIN["run"], PIN["commit"], JOB)
        ROOT.mkdir(exist_ok=True)
    else:
        receipt = json.loads((ROOT / "manifest.json").read_bytes())
        archive = archives.raw(receipt, JOB, fetch) if raw or fetch else {}
    manifest = archives.check(receipt, JOB)
    modes = [m for pair in read.GROUPS.values() for m in pair]
    keys = {proof.PREFIX + m + suffix for m in modes for suffix in (".bin", ".json")}
    keys.add(proof.PREFIX + "symbolic.json")
    require(
        receipt["pin"] == PIN
        and digest(formatted(manifest)) == PIN["manifest_sha256"]
        and manifest["head_sha"] == SOURCE
        and set(manifest["files"]) == keys,
        "unexpected job",
    )
    symbolic = (proof.ROOT / "symbolic.json").read_bytes()
    require(
        digest(symbolic)
        == edges.SYMBOLIC
        == manifest["files"][proof.PREFIX + "symbolic.json"],
        "different proof",
    )
    program, clocks, reads, tests = edges.program()
    bench = (
        (HERE / "stopped.sv")
        .read_bytes()
        .replace(b"61776", str(clocks).encode())
        .replace(b"427680", str(reads).encode())
    )
    blob = ROOT / "reads.bin.gz"
    common = (
        archive[proof.PREFIX + "carrytile.bin"]
        if archive
        else gzip.decompress(blob.read_bytes())
    )
    require(
        len(common) == reads and clocks == 10992 and reads == 74304, "different capture"
    )
    bodies = {}
    for mode in modes:
        name = mode + ".json"
        base = proof.PREFIX + mode
        body = archive[base + ".json"] if archive else (ROOT / name).read_bytes()
        data = archive[base + ".bin"] if archive else common
        doc = json.loads(body)
        require(
            data == common
            and digest(data) == manifest["files"][base + ".bin"] == doc["answer_sha256"]
            and digest(body) == manifest["files"][base + ".json"],
            "different byte stream",
        )
        size = edges.validate(data, tests)
        require(
            doc["schema"] == "sv-read-pulse-1"
            and doc["mode"] == mode
            and doc["physical"] is doc["approved"] is False
            and doc["decision"] == "HOLD"
            and doc["proof"] == edges.SYMBOLIC
            and doc["steps_sha256"] == digest(program)
            and doc["bytes"] == reads
            and doc["pulses"] == clocks
            and doc["cases"] == size == 8
            and doc["histories"] == len(tests) == 688,
            "different injection",
        )
        view = json.loads((proof.ROOT / name).read_bytes())["views"]["routed"]
        stamps = {
            **view["sha256"],
            "stopped.sv": digest(bench),
            "steps.hex": digest(program),
        }
        args = [
            v if not v.startswith("-DSTEPS=") else f"-DSTEPS={reads + clocks}"
            for v in view["compile"]
        ]
        require(
            doc["bench"]["sha256"] == stamps
            and doc["bench"]["compile"] == args
            and doc["bench"]["run"] == view["run"]
            and json.loads(symbolic)["cases"][mode]["net_sha256"] == stamps["chip.v"],
            "wrong circuit or commands",
        )
        bodies[name] = body
    file(ROOT / "manifest.json", formatted(receipt), bind)
    for name, data in bodies.items():
        file(ROOT / name, data, bind)
    if bind and not blob.exists():
        file(blob, gzip.compress(common, compresslevel=9, mtime=0), True)
    require(gzip.decompress(blob.read_bytes()) == common, "compressed injection bytes")
    print(
        "Verified six routed injections,",
        len(tests),
        "histories and",
        len(common),
        "bytes per layout",
        digest(common),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    flag = cli.add_mutually_exclusive_group()
    flag.add_argument("--bind", action="store_true", help=argparse.SUPPRESS)
    flag.add_argument("--raw", action="store_true")
    flag.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    recover(args.bind, args.raw, args.fetch)
