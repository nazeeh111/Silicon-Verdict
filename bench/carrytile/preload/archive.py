"""Recover the public six-layout operand-exchange test without executing an archive."""

import argparse
import gzip
import json

from asic.recurrence import archives
from bench.carrytile.proof import PREFIX
from manufacturing.records import digest, formatted, require

from . import compare, design, drive

JOB = "tile-preload"
PIN = {
    "run": "50704717358",
    "commit": "bdd1a24d959f8a779ea2b372dfd986669704bd72",
    "manifest_sha256": "e08544b76ede16754adab4c309e13b0653466fce03e1121037c7215bee62e2d0",
}
SOURCE = "a620807caf848cc758252c8cda497278236fa677"
ROOT = design.HERE / "records"


def keep(name, body, create=False, compressed=False):
    path = ROOT / name
    if create and not path.exists():
        with path.open("xb") as out:
            out.write(
                gzip.compress(body, compresslevel=9, mtime=0) if compressed else body
            )
    saved = path.read_bytes()
    require(
        (gzip.decompress(saved) if compressed else saved) == body,
        "different saved observation " + name,
    )


def read(bind=False, fetch=False, raw=False):
    if bind:
        proof, data = archives.seal(PIN["run"], PIN["commit"], JOB)
    else:
        proof = json.loads((ROOT / "manifest.json").read_bytes())
        data = archives.raw(proof, JOB, fetch) if raw or fetch else {}
    mf = archives.check(proof, JOB)
    modes = [mode for team in drive.audit.PAIRS.values() for mode in team]
    require(
        proof["pin"] == PIN
        and mf["head_sha"] == SOURCE
        and digest(formatted(mf)) == PIN["manifest_sha256"]
        and set(mf["files"])
        == {PREFIX + k + ext for k in modes for ext in (".bin", ".json")},
        "unrecognized preload run",
    )
    base = (
        data[PREFIX + "carrytile.bin"]
        if data
        else gzip.decompress((ROOT / "scans.bin.gz").read_bytes())
    )
    original = {}

    def get(mode):
        b = PREFIX + mode
        record = (
            data[b + ".json"]
            if data
            else gzip.decompress((ROOT / (mode + ".json.gz")).read_bytes())
        )
        scan = data[b + ".bin"] if data else base
        require(
            scan == base
            and digest(scan) == mf["files"][b + ".bin"]
            and digest(record) == mf["files"][b + ".json"],
            "different raw observations",
        )
        original[mode] = record
        return scan, json.loads(record)

    outcome = compare.compare(get)
    require(len(original) == 6, "incomplete set")
    outcome.update(run=PIN["run"], source=SOURCE)
    if bind:
        ROOT.mkdir(exist_ok=True)
    keep("manifest.json", formatted(proof), bind)
    keep("scans.bin.gz", base, bind, True)
    for name, record in original.items():
        keep(name + ".json.gz", record, bind, True)
    keep("findings.json", formatted(outcome), bind)
    return outcome


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    opt = parser.add_mutually_exclusive_group()
    opt.add_argument("--bind", action="store_true", help=argparse.SUPPRESS)
    opt.add_argument("--raw", action="store_true")
    opt.add_argument("--fetch", action="store_true")
    summary = read(**vars(parser.parse_args()))
    print(summary["combined"])
    print("Direct minus Neural (fs)", summary["direct_minus_neural_fs"])
    require(
        not any(row["discrepancies"] for row in summary["layouts"].values()),
        "disagreement",
    )
