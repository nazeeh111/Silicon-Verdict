"""Audit the declared board images and all external UART changes without touching a device."""

import argparse
import gzip
import json
import re
from pathlib import Path

import dual as d
import paired_inputs as images

from asic.recurrence import archives
from bench.model import digest, require, sha

STORE = Path(__file__).resolve().parent / "records/paired"
PIN = "829372d8039e670bbc47dfef621c2617658a7e92b7bbc57ac9d4a076993b4a6b"
PREFIX = "audit/dual-uart/"


def subject(mode, host, row, trace, stimulus):
    require(
        row["mode"] == mode
        and row["kind"] == host
        and row["evidence"] == "fpga_simulation"
        and row["physical"] is row["approved"] is False
        and row["stimulus"] == stimulus
        and row["trace"] == digest(trace)
        and row["inputs"]["pins.cpp"] == digest(d.driver()),
        "wrong controller, trace or inputs",
    )
    if host == "rtl":
        require(
            "image" not in row
            and row["rtl"] == digest(d.paired.graph(mode))
            and row["inputs"]
            == {
                "mixed.v": sha(d.HERE.parent / "mixed.v"),
                "uart.v": sha(d.HERE.parent / "uart.v"),
                "logic.v": row["rtl"],
                "pins.cpp": digest(d.driver()),
            },
            "source identity",
        )
    else:
        require(
            host in (images.REMOTE, images.LOCAL)
            and row["image"] == sha(images.ROOT / host / mode / d.paired.IMAGE)
            and row["pcf"] == sha(d.HERE.parent / "icebreaker.pcf")
            and set(row["inputs"]) == {"pins.cpp", "decoded.sim.v"}
            and re.fullmatch("[a-f0-9]{64}", row["inputs"]["decoded.sim.v"]),
            "decoded record",
        )


def replay(raw=False, fetch=False, repeated=None):
    key = "paired-sweep"
    path = STORE / (key + ".json")
    require(sha(path) == PIN, "unknown sweep")
    doc = json.loads(path.read_bytes())
    report = archives.check(doc, key)
    images.verify(raw, fetch)
    inputs = d.drive(d.vectors())
    stimulus = digest(inputs)
    total = 0
    events = 0
    hashes = {}
    known = set()
    for mode in d.oracle.ASSIGNMENTS:
        compressed = STORE / (mode + ".txt.gz")
        data = gzip.decompress(compressed.read_bytes())
        facts = d.check(mode, data)
        for host in d.KINDS:
            folder = mode + "-" + host
            rec = STORE / folder / "receipt.json"
            record = json.loads(rec.read_bytes())
            subject(mode, host, record, data, stimulus)
            require(facts == record["score"], "wrong event summary")
            if host != "rtl":
                known.add(record["image"])
            hashes[PREFIX + folder + "/cycles.txt.gz"] = sha(compressed)
            hashes[PREFIX + folder + "/receipt.json"] = sha(rec)
            total += facts["reads"]
            events += facts["payload_bytes"]
            if repeated and (repeated / folder).exists():
                base = repeated / folder
                now = json.loads((base / "receipt.json").read_bytes())
                require(
                    (base / "commands.txt").read_bytes() == inputs
                    and gzip.decompress((base / "cycles.txt.gz").read_bytes()) == data
                    and all(sha(base / n) == v for n, v in now["inputs"].items())
                    and {k: v for k, v in now.items() if k != "compiler"}
                    == {k: v for k, v in record.items() if k != "compiler"},
                    "different replay",
                )
        print(mode, "per simulation", facts)
    require(
        report["files"] == hashes
        and len(known) == 4
        and (total, events) == (10638, 170208),
        "incomplete subjects",
    )
    if repeated:
        actual = {p.name for p in repeated.iterdir() if p.is_dir()}
        require(
            actual
            in (
                {k + "-darwin-arm64" for k in d.oracle.ASSIGNMENTS},
                {k + "-" + v for k in d.oracle.ASSIGNMENTS for v in d.KINDS},
            ),
            "missing additional subjects",
        )
    if raw or fetch:
        archives.raw(doc, key, fetch)
    print(
        total,
        "simulated requests",
        events,
        "state bytes. Physical board observations 0.",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--regenerated", type=Path)
    args = cli.parse_args()
    replay(args.raw or args.fetch, args.fetch, args.regenerated)
