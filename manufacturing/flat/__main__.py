"""Replay the published port-preserving DSP match. A model diagnostic only."""

import argparse
import csv
import io
import json
from decimal import Decimal

from asic.accumulator.study import unpack
from manufacturing.records import digest, formatted, require

from .proof import CERT, REPORT, ROOT, generate, verify

PIN = "c900f0e4cc510dd90c6664e18f561f5cd72339fc0fe8481f9d176675642b1e83"
TABLE = ROOT / "signals.csv"


def csv_bytes(report):
    rows = io.StringIO()
    w = csv.writer(rows, lineterminator="\n")
    w.writerow(
        [
            "lane",
            "stage",
            "net",
            "magic_terminal",
            "unfilled_ff",
            "fill_ff",
            "drawing_ff",
            "fill_minus_unfilled_ff",
            "drawing_minus_unfilled_ff",
            "area_or_perimeter_changed",
        ]
    )
    values = report["loading"]
    for k, names in sorted(report["signals"].items()):
        for i, net in enumerate(names):
            phase = (
                i
                if i < len(names) - 2
                else ("launch_clock" if i == len(names) - 2 else "capture_clock")
            )
            node = values["bare"][net]["terminal"]
            a, b, c = [
                Decimal(values[x][net]["incident_ff"])
                for x in ("bare", "filler", "drawing")
            ]
            changed = any(
                p + "-" + node in report["comparisons"]["filler"]["geometry_by_node_si"]
                for p in ("a", "p")
            )
            w.writerow(
                [
                    k,
                    phase,
                    net,
                    node,
                    *[format(x, ".9f") for x in (a, b, c, b - a, c - a)],
                    int(changed),
                ]
            )
    return rows.getvalue().encode()


def original():
    require(digest(REPORT.read_bytes()) == PIN, "unrecognized study")
    data = json.loads(REPORT.read_bytes())
    witness = unpack(json.loads(CERT.read_bytes()))
    require(digest(formatted(witness)) == data["witness"], "changed certificate")
    return data, witness


def main():
    from . import repeat

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--raw",
        action="store_true",
        help="also use all archived SPICE exports and the PDK",
    )
    p.add_argument(
        "--fetch",
        action="store_true",
        help="fetch the pinned inputs to raw verification",
    )
    p.add_argument(
        "--search", action="store_true", help="repeat the net correspondence search"
    )
    opt = p.parse_args()
    data, witness = original()
    repeat.audit(opt.raw or opt.fetch, opt.fetch)
    n = verify(data, witness, opt.search)
    require(csv_bytes(data) == TABLE.read_bytes(), "selected loads differ")
    if opt.raw or opt.fetch:
        observed, new = generate(opt.fetch)
        require(
            formatted(observed) == formatted(data)
            and formatted(new) == formatted(witness),
            "changed match",
        )
    print(
        len(witness["nets"]),
        "nets with",
        data["ports"],
        "ports and",
        data["networks"]["bare"]["fingers"],
        "fingers.",
        n,
        "studied signals. HOLD.",
    )


if __name__ == "__main__":
    main()
