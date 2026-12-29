"""Verify the isolated process outcomes without loading all three SPICE nets."""

import argparse
from decimal import Decimal

from manufacturing.records import require

from . import device, stage
from .report import table

OUTPUT = stage.HERE / "process-results.md"
LIMIT = 10_961_425_440
EXPECTED = {"flipflop": False, "reference": True, "width": False}
SHORT = {"carryfliptile-f8", "carryfliptile-f32"}


def audit(mode, doc, selection):
    require(
        selection["mode"] == doc["mode"] == mode
        and doc["decision"] == selection["decision"] == "HOLD"
        and doc["physical"] is doc["integrated"] is doc["approved"] is False,
        "stream identity",
    )
    m2 = selection["copy"]["layers"]["M2"]
    margin = m2["total_nm2"] - LIMIT
    require(
        m2["edge_nm"] == 420
        and m2["reached"] is (margin >= 0)
        and (margin < 0) is (mode in SHORT)
        and m2["count"] == len(selection["levels"]["M2"]),
        "original density decision",
    )
    for label in ("bare", "filler"):
        row = doc["layouts"][label]
        markers = row["drc"]
        failures = {"M2.j", "M3.j", "M4.j", "TM1.c"}
        if label == "filler":
            failures = {"M2.j"} if margin < 0 else set()
        require(
            markers["violations"] == {k: {doc["top"]: 1} for k in failures}
            and markers["markers"] == len(failures)
            and markers["gds"] == doc["streams"][label] == selection["streams"][label],
            "rule outcomes",
        )
        require(
            set(row["devices"]) == set(EXPECTED)
            and all(row["devices"][k]["match"] is x for k, x in EXPECTED.items()),
            "device comparisons",
        )
    sums = [Decimal(doc["numeric"][k]["sum_fF"]) for k in device.NETS]
    require(
        sum(doc["networks"][k]["capacitors"] for k in device.NETS) > 0
        and all(x.is_finite() for x in sums)
        and 0 < sums[1] < sums[0] < sums[2],
        "network totals",
    )
    order, w = stage.split(mode)
    job = device.RUNS[mode]
    return [
        "Direct" if order == "carrytile" else "Neural",
        w,
        m2["count"],
        f"{Decimal(margin) / 1_000_000:+.6f}",
        doc["layouts"]["filler"]["drc"]["markers"],
        *(f"{v:.5f}" for v in sums),
        f"[{job}]({device.delivery.ROOT_URL}{job})",
    ]


def make():
    require(set(device.PINS) == set(device.RUNS) == set(stage.MODES), "registrations")
    return table(
        [
            "First lane",
            "Bits",
            "M2 islands",
            "Margin (µm²)",
            "Markers",
            "Bare (fF)",
            "Fill (fF)",
            "Drawing (fF)",
            "Run",
        ],
        [audit(m, *device.headers(m)) for m in stage.MODES],
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--table", action="store_true", help="print the exact result table"
    )
    args = cli.parse_args()
    output = make()
    if args.table:
        print(output)
    else:
        require(OUTPUT.read_text().count(output) == 1, "process table")
        print(
            "Verified six process packets, 12 rule reports and 36 device comparisons. HOLD"
        )
