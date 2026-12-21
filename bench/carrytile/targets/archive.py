"""Reconstruct the 25,920 routed write-retention tests with or without network access."""

import argparse
import gzip
import json

from asic.recurrence import archives
from bench.carrytile import read
from bench.carrytile.proof import PREFIX
from manufacturing.records import digest, formatted, require

from . import observe, search

JOB = "tile-retention"
PIN = {
    "run": "50709654706",
    "commit": "a7438c99c3a6927eb41dede17ee30ed9ac0399b5",
    "manifest_sha256": "2025237636becf6ed78f7ca0187e6a1209ab04cdd20b68def0a0b3d5db5e5b80",
}
SOURCE = "614607ec8a96fefd7df2f0381ec558f0b1796dc6"
ROOT = search.HERE / "records"
MODES = tuple(k for pair in read.GROUPS.values() for k in pair)
PARTS = (".bin", "-faults.bin", ".json")


def file_for(mode, part):
    # The six independent captures happened to have identical bank and
    # fault bytes. Pin each one individually before sharing storage.
    return (
        mode + ".json.gz"
        if part == ".json"
        else ("normal.bin.gz" if part == ".bin" else "forced.bin.gz")
    )


def contents(bind=False, raw=False, fetch=False):
    if bind:
        receipt, data = archives.seal(PIN["run"], PIN["commit"], JOB)
    else:
        receipt = json.loads((ROOT / "manifest.json").read_bytes())
        data = archives.raw(receipt, JOB, fetch) if raw or fetch else {}
    meta = archives.check(receipt, JOB)
    require(
        receipt["pin"] == PIN
        and digest(formatted(meta)) == PIN["manifest_sha256"]
        and meta["head_sha"] == SOURCE
        and set(meta["files"]) == {PREFIX + m + t for m in MODES for t in PARTS},
        "unknown six-layout archive",
    )
    saved = {}
    for mode in MODES:
        for part in PARTS:
            k = PREFIX + mode + part
            name = file_for(mode, part)
            body = data[k] if data else gzip.decompress((ROOT / name).read_bytes())
            require(
                digest(body) == meta["files"][k]
                and saved.setdefault(name, body) == body,
                "changed captured output " + k,
            )
    return receipt, saved


def reconstruct(bind=False, raw=False, fetch=False, netlists=False):
    receipt, saved = contents(bind, raw, fetch)

    def measurements(mode):
        banks, faults, doc = (saved[file_for(mode, part)] for part in PARTS)
        return banks, faults, json.loads(doc)

    summary = observe.analyze(measurements, raw_net=netlists, fetch=fetch and netlists)
    summary.update(
        run=PIN["run"], source=SOURCE, evidence="routed_functional_simulation"
    )
    records = {
        **saved,
        "manifest.json": formatted(receipt),
        "report.json": formatted(summary),
    }
    if bind:
        ROOT.mkdir(exist_ok=True)
    for name, body in records.items():
        path = ROOT / name
        if bind and not path.exists():
            with path.open("xb") as fp:
                fp.write(
                    gzip.compress(body, compresslevel=9, mtime=0)
                    if name.endswith(".gz")
                    else body
                )
        raw = path.read_bytes()
        require(
            (gzip.decompress(raw) if name.endswith(".gz") else raw) == body,
            "different local file " + name,
        )
    require(
        {p.name for p in ROOT.iterdir()} == set(records), "unexpected stored records"
    )
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    opt = cli.add_mutually_exclusive_group()
    opt.add_argument("--bind", action="store_true", help=argparse.SUPPRESS)
    opt.add_argument("--raw", action="store_true")
    opt.add_argument("--fetch", action="store_true")
    cli.add_argument("--netlists", action="store_true")
    result = reconstruct(**vars(cli.parse_args()))
    for key, counts in result["injections"].items():
        print(key, dict(counts))
    print(result["pins"])
    require(
        not any(g["differences"] for g in result["layouts"].values()),
        "routed discrepancies",
    )
