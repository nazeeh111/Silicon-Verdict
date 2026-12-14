"""Authenticate simulated pin transitions and reconstruct all three image checks."""

import argparse
import gzip
import json
from pathlib import Path

import packets as p

from bench.model import digest, dumps, loads, require, sha

STORE = p.HERE / "records"
PIN = "76c3a4a00c01f5a2988195f92f75cca602a192e6cb589c8d6e856e419170d71e"


def source(key, host):
    if key == "mask":
        base = p.product_read.ROOT / host
        signature = p.product_read.PINS[host]
        target = p.product_read.product.IMAGE
    else:
        base = p.matched_audit.HERE / host / key
        signature = p.matched_audit.PINS[host][key]
        target = p.matched_audit.matched.image(key)
    require(sha(base / "summary.json") == signature, "board metadata")
    report = loads((base / "summary.json").read_bytes())
    require(
        report["device_tested"] is report["timing_measurement"] is False
        and sha(base / target) == report["files"][target],
        "original image",
    )
    return report["files"][target], report["rtl"]


def verify_subject(key, subject, row, trace, stimulus):
    require(
        row["schema"] == "sv-register-trace-1"
        and row["key"] == key
        and row["subject"] == subject
        and row["physical"] is row["approved"] is False
        and row["evidence"] == "fpga_simulation"
        and row["board_observations"] == 0
        and row["inputs"]["pins.cpp"] == sha(p.HERE / "pins.cpp")
        and row["trace"] == digest(trace)
        and row["stimulus"] == stimulus
        and row["menu"] == p.catalog.PIN,
        "wrong controller or provenance",
    )
    if subject == "rtl":
        controller = "product.v" if key == "mask" else "snapshot.v"
        require(
            set(row["inputs"]) == {"pins.cpp", controller, "uart.v", "logic.v"}
            and all(row["inputs"][n] == sha(p.FPGA / n) for n in ("uart.v", controller))
            and all(row["inputs"]["logic.v"] == source(key, h)[1] for h in p.HOSTS)
            and "image" not in row,
            "wrong RTL",
        )
    else:
        require(
            row["image"] == source(key, subject)[0]
            and row["pcf"] == sha(p.FPGA / "icebreaker.pcf")
            and set(row["inputs"]) == {"pins.cpp", "decoded.sim.v"},
            "image mismatch",
        )


def capture(key, path):
    blobs = {}
    rows = {}
    data = p.commands(key)
    for subject in p.VARIANTS:
        folder = path / (key + "-" + subject)
        raw = (folder / "cycles.txt").read_bytes()
        row = loads((folder / "receipt.json").read_bytes())
        verify_subject(key, subject, row, raw, digest(data))
        require(
            (folder / "commands.txt").read_bytes() == data
            and gzip.decompress((folder / "cycles.txt.gz").read_bytes()) == raw
            and all(sha(folder / file) == val for file, val in row["inputs"].items()),
            "changed simulation",
        )
        if subject in p.HOSTS:
            require(
                sha(folder / "packed.bin")
                == sha(folder / "repacked.bin")
                == row["image"],
                "bitstream round trip",
            )
        blobs[subject] = raw
        rows[subject] = row
    require(len(set(blobs.values())) == 1, "different cycle traces")
    return rows, blobs["rtl"]


def extract(roots):
    require(PIN is None, "study already published")
    selected = {}
    for key in p.catalog.MODES:
        (candidate,) = [root for root in roots if (root / (key + "-rtl")).is_dir()]
        selected[key] = capture(key, candidate)
    require(
        selected["base"][1] == selected["exchange"][1], "changed arithmetic replies"
    )
    STORE.mkdir(exist_ok=False)
    doc = {}
    for key, (rows, data) in selected.items():
        detail = p.read(key, data)
        detail.pop("replies")
        label = key if key == "mask" else "dsp"
        if key != "exchange":
            with (STORE / (label + ".txt.gz")).open("xb") as f:
                f.write(gzip.compress(data, compresslevel=9, mtime=0))
        doc[key] = {"receipts": rows, "trace": label, "result": detail}
    location = STORE / "index.json"
    location.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    print("PINS", sha(location))


def sample(key, doc):
    item = doc[key]
    require(
        item["trace"] == ("mask" if key == "mask" else "dsp")
        and set(item["receipts"]) == set(p.VARIANTS),
        "incomplete panel",
    )
    blob = gzip.decompress((STORE / (item["trace"] + ".txt.gz")).read_bytes())
    signature = digest(p.commands(key))
    for subject, row in item["receipts"].items():
        verify_subject(key, subject, row, blob, signature)
    stats = p.read(key, blob)
    require(
        dumps(item["result"])
        == dumps({k: v for k, v in stats.items() if k != "replies"}),
        "wrong interpretation",
    )
    return blob, stats


def audit(rebuilt=None):
    index = STORE / "index.json"
    require(PIN and sha(index) == PIN, "unbound records")
    doc = loads(index.read_bytes())
    require(set(doc) == set(p.catalog.MODES), "incomplete inventory")
    total = [0, 0]
    for key in doc:
        blob, stats = sample(key, doc)
        if rebuilt is not None:
            require(capture(key, rebuilt)[1] == blob, "new simulation disagrees")
        total[0] += stats["requests"] * len(p.VARIANTS)
        total[1] += stats["snapshot_bytes"] * len(p.VARIANTS)
        print(
            key,
            stats["requests"],
            "frames per subject",
            stats["first_tx_and_acceptance_cycles"],
        )
    require(total == [10836, 173376], "changed scope")
    print(
        total[0],
        "simulated transactions and",
        total[1],
        "payload bytes. No device captures.",
    )
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--regenerated", type=Path)
    action.add_argument("--issue", type=Path, action="append")
    args = cli.parse_args()
    if args.issue:
        extract(args.issue)
    else:
        audit(args.regenerated)
