"""Freeze complete simulated interventions, losses, addresses and expected bytes."""

import argparse
import csv
import io
import json
import zlib
from collections import Counter
from hashlib import sha256
from pathlib import Path

from .. import controller as c
from .. import study

HERE = Path(__file__).resolve().parent
STUDY = "94a583e9c250a504b8674258455ab036b39d75207c11fa32fa94a1aa5c7c1cc8"
POLICIES = ("joint", "healthy")
PARTS = 3
RECORD = HERE / "expected.csv.z"
FIELDS = (
    "path",
    "image",
    "part",
    "policy",
    "case",
    "first",
    "second",
    "erasure",
    "probe",
    "input",
    "ten_bytes",
)


def predictions():
    src = (c.HERE / "study.json").read_bytes()
    c.need(sha256(src).hexdigest() == STUDY, "development basis")
    totals = json.loads(src)["methods"]
    lib = c.Library()
    number = 0
    clean = Counter()
    for idx, image in enumerate(lib.images):
        assignment = {
            j: i + idx * c.FIRST for i, g in enumerate(image.groups) for j in g
        }
        c.need(len(assignment) == 862 and 42 not in assignment, "class coverage")
        for case, (first, second) in enumerate(image.labels):
            if case == 42:
                continue
            i = assignment[case]
            for name in POLICIES:
                path = study.replay(lib, name, i)
                clean[name] += len(path.spent)
                for erased in range(len(path.spent) + 1):
                    number += 1
                    probes = (
                        path if not erased else study.replay(lib, name, i, erased - 1)
                    )
                    c.need(
                        len(probes.spent) == len(path.spent) + bool(erased),
                        "recovery cost",
                    )
                    for j, x in enumerate(probes.spent, 1):
                        actual = image.values(case, x)
                        c.need(
                            len(actual) == 10
                            and actual[:8] == bytes(b[x] for b in lib.classes[i]),
                            "prediction identity",
                        )
                        yield (
                            number,
                            image.mode,
                            case % PARTS,
                            name,
                            case,
                            first,
                            second,
                            erased,
                            j,
                            x,
                            actual.hex(),
                        )
    c.need(
        all(clean[n] == totals[n]["all"]["clean"]["labels"]["sum"] for n in POLICIES),
        "scope changed",
    )


def generate():
    out = io.StringIO()
    csvout = csv.writer(out, lineterminator="\n")
    csvout.writerow(FIELDS)
    active = {}
    for row in predictions():
        csvout.writerow(row)
        _, mode, part, name, _, _, _, loss, probe, *_ = row
        key = f"{mode}.{part}"
        stats = active.setdefault(key, Counter())
        stats["total"] += 1
        stats["paths"] += int(probe == 1)
        stats["erasures"] += int(probe == loss)
        stats[name] += 1
    raw = out.getvalue().encode("ascii")
    report = {
        "format": "CSV in zlib, one row per issued address",
        "sha256": sha256(raw).hexdigest(),
        "bytes": len(raw),
        "panels": active,
        "transactions": sum(x["total"] for x in active.values()),
        "paths": sum(x["paths"] for x in active.values()),
        "erasures": sum(x["erasures"] for x in active.values()),
        "physical": False,
        "decision": "HOLD",
    }
    return raw, (json.dumps(report, sort_keys=True, indent=2) + "\n").encode("ascii")


def inventory():
    raw = (HERE / "schedule.json").read_bytes()
    expected = json.loads(raw)
    dec = zlib.decompressobj()
    data = dec.decompress(RECORD.read_bytes(), expected["bytes"] + 1)
    c.need(
        dec.eof
        and not dec.unconsumed_tail
        and not dec.unused_data
        and len(data) == expected["bytes"]
        and sha256(data).hexdigest() == expected["sha256"],
        "prediction archive",
    )
    return data, raw


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--export", type=Path)
    args = ap.parse_args()
    raw, report = generate()
    if args.record:
        with RECORD.open("xb") as f:
            f.write(zlib.compress(raw, 9))
        with (HERE / "schedule.json").open("xb") as f:
            f.write(report)
    c.need(inventory() == (raw, report), "frozen tests")
    print(report.decode("ascii"))
    if args.export:
        with args.export.open("xb") as f:
            f.write(raw)


if __name__ == "__main__":
    main()
