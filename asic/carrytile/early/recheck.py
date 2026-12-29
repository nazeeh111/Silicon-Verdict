"""Verify the revised geometry and deduplicate only byte-identical bare SPICE."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from ..encoded.layout import device
from ..encoded.layout import edge_archive as archive
from . import boundary, process, process_reports, revised

SOURCE = "cee5bc81d742c5e9eac76418ac3b87c6b562fe5a"
RUN = 52528662339
ARTIFACT = 18147563701
SIZE = 8533613
ZIP = "5cc348682919e69e9f9172e200e03f057290d565d903d161798ac6fac1a7ce5c"
STORE = boundary.OUT / "checks"
MODE = revised.MODE
MARKER = b"Same bare extraction as the first direct bypass device check.\n"


def earlier():
    folder = process_reports.ROOT
    require(
        process_reports.manifest(folder) == process_reports.REVIEW.read_bytes(),
        "first process binding",
    )
    parts = device.recover((folder / (MODE + ".xz")).read_bytes())
    return parts["bare"]


def validate(rows, *, full=False):
    require(sorted(rows) == sorted(archive.FIELDS), "device records")
    info, _, _ = revised.identity()
    raw = rows["identity"]
    require(formatted(info) == raw, "different layout inputs")
    net = json.loads(rows["networks"])
    require(
        net["identity"] == digest(raw)
        and net["decision"] == "HOLD"
        and net["approved"] is net["physical"] is net["integrated"] is False,
        "network source",
    )
    old, _ = process_reports.check(MODE)
    archive.check_layout_rows(rows, info, old)
    bare = earlier()
    same = archive.verify_networks(rows, net, digest(bare), full=full)
    require((rows["bare"] == bare) is same, "control bytes")
    for key in ("bare", "filler"):
        rec = json.loads(rows[key + "-checks"])
        result = {name: t["match"] for name, t in rec["devices"].items()}
        require(
            result == {"reference": True, "width": False, "flipflop": False},
            "device fault control",
        )
        print(
            key,
            "DRC markers",
            rec["drc"]["markers"],
            "devices",
            result,
            "capacitors",
            net["networks"][key]["capacitors"],
            flush=True,
        )
    return same


def record(rows, packet, hashes, same):
    return formatted(
        {
            "schema": "sv-direct-recheck-1",
            "mode": MODE,
            "revision": SOURCE,
            "run": RUN,
            "artifact": ARTIFACT,
            "attempt": 1,
            "received_sha256": ZIP,
            "received_bytes": SIZE,
            "member_sha256": hashes,
            "content_sha256": {k: digest(v) for k, v in rows.items()},
            "shared_bare": same,
            "archive_sha256": digest(packet),
            "decision": "HOLD",
            "physical": False,
            "approved": False,
            "integrated": False,
            "measurements": 0,
            "evidence": "extraction_and_deck_checks",
        }
    )


def collect(folder):
    if (folder / "networks.xz").exists() or (folder / "record.json").exists():
        return
    rows, hashes = archive.receive_job(SOURCE, RUN, ARTIFACT, SIZE, ZIP)
    same = validate(rows)
    short = {**rows, "bare": MARKER} if same else rows
    keys = dict(zip(device.NAMES, (short[k] for k in archive.FIELDS), strict=True))
    packet = process.compact(keys)
    require(archive.expand(packet) == short, "machine archive")
    note = record(rows, packet, hashes, same)
    write(folder, {"networks.xz": packet, "record.json": note})
    print(
        "Verified first public checks", len(packet), "bytes", digest(note), flush=True
    )


def recover(folder=STORE):
    packet = (folder / "networks.xz").read_bytes()
    raw = (folder / "record.json").read_bytes()
    note = json.loads(raw)
    require(digest(packet) == note["archive_sha256"], "archive digest")
    rows = archive.expand(packet)
    same = rows["bare"] == MARKER
    if same:
        rows["bare"] = earlier()
    require(
        record(rows, packet, note["member_sha256"], same) == raw, "content mismatch"
    )
    return rows, same


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--full", action="store_true")
    opts = cli.parse_args()
    if opts.out:
        collect(opts.out)
    data, matched = recover(opts.out or STORE)
    require(validate(data, full=opts.full) == matched, "bare replay mismatch")
    print("Bare SPICE byte equality", matched, "HOLD", flush=True)
