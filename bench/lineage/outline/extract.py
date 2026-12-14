"""Repeat the fixed three-view capacitor experiment on a verified 2×2 copy."""

import argparse
import re
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from asic.accumulator.study import pack, unpack
from manufacturing import dsp_pex
from manufacturing.density.place import insert
from manufacturing.extraction import full, macro, probe
from manufacturing.records import REV, TOP, digest, formatted, require

from . import check, sources, stage

PLAN = "ccab83128389191658d5af6cab65075f2e343d813b065d19d948b04e9da26639"
REPORTS = stage.ROOT / "capacitance"
WORK = sources.ROOT / "build/outline-pex"
NAMES = ("bare", "filler", "drawing")
SCALE = {"": 0, "a": -18, "f": -15, "p": -12, "n": -9, "u": -6, "m": -3}
BOXES = "0f6a82e710f00b69bf9635c347c5f6e0c0cd6c20aca0097ddfc26f7fefb7036a"
DIAGNOSTIC = "30953a66f04fc2bd0d74972775b56418f45e625205f31ceb4e589712bb8c505f"


def in_ff(tokens):
    """Sum printed tokens exactly by value and multiplicity. No terminal reduction."""
    total = Fraction()
    for token, n in tokens.items():
        match = full.NUMBER.fullmatch(token)
        require(
            match is not None and type(n) is int and n > 0,
            "unexpected capacitance token",
        )
        number = match[1]
        unit = token[len(number) :].lower()
        require(
            unit in SCALE and -50 <= Decimal(number).adjusted() <= 15,
            "unrecognized unit",
        )
        total += Fraction(Decimal(number)) * Fraction(10) ** (15 + SCALE[unit]) * n
    return [total.numerator, total.denominator]


def construct(original, record, boxes):
    require(
        sum(map(len, boxes.values())) == 5974
        and record["diagnostic"]["rules"]["markers"] == 0
        and record["diagnostic"]["lvs"]["identical"] is True,
        "incomplete construction",
    )
    filled, proof = insert(original, boxes)
    require(proof == record["diagnostic"]["insert"], "wrong insertion")
    items = macro.controls(record["diagnostic"], original, filled)
    require(
        tuple(items) == NAMES and len({digest(v) for v in items.values()}) == 3,
        "geometry control",
    )
    return items


def inputs(fetch=False):
    require(
        digest((stage.ROOT / "capacitance.md").read_bytes()) == PLAN,
        "changed extraction plan",
    )
    require(check.construction()["strict_construction"], "unqualified diagnostic copy")
    root = check.DEST / "devices"
    record = check.document(root / "density.json", DIAGNOSTIC)
    boxes = check.document(root / "rectangles.json", BOXES)
    _, files = sources.inspect("2x2", fetch)
    return construct(files["submission/" + TOP + ".gds"], record, boxes)


def one(kind, raw, rc, path):
    step = path / kind
    row = probe.probe(rc, raw, step, TOP)
    text = (step / "circuit.spice").read_text().splitlines()
    row["elements"] = dict(Counter(x[0] for x in text if x and x[0].isalpha()))
    lines = [
        s
        for s in (step / "run.log").read_text().splitlines()
        if re.search("error|warning", s, re.IGNORECASE)
    ]
    require(len(lines) == row["diagnostic_messages"], "missing extractor messages")
    row["diagnostic_lines"] = lines
    body = (step / "capacitors.json").read_bytes()
    table = full.verify(body, row)
    require(row["capacitors"] > 0 and row["ext_counts"]["node"] > 0, "empty circuit")
    row["sum_ff"] = in_ff(table[1])
    # Preserve multiplicity and original instance names as plain data.
    printed = [x for x in text if re.match(r"^C[0-9]+\s", x)]
    require(
        formatted(sorted(" ".join(x.split()[1:]) for x in printed)) == body,
        "SPICE order or truncation",
    )
    data = pack(printed)
    require(unpack(data) == printed, "storage damaged")
    row["rows_sha256"] = data["sha256"]
    (path / "reports" / (kind + ".json")).write_bytes(formatted(data))
    print(
        kind,
        row["elements"],
        row["signs"],
        row["sum_ff"],
        "ff",
        row["diagnostic_messages"],
        "messages",
        flush=True,
    )
    return row, table


def record():
    return {
        "protocol": PLAN,
        "gds": DIAGNOSTIC,
        "shapes": BOXES,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "evidence": "diagnostic_capacitance_only",
        "tool": probe.MAGIC,
        "pdk": REV,
        "technology": probe.PINS,
        "script": digest((probe.HERE / "probe.tcl").read_bytes()),
    }


def run(pdk, fetch):
    streams = inputs(fetch)
    rc = probe.setup(pdk)
    target = WORK / "reports"
    target.mkdir(parents=True, exist_ok=False)
    rows, tables = {}, {}
    for tag in NAMES:
        rows[tag], tables[tag] = one(tag, streams[tag], rc, WORK)
    result = {**record(), "profiles": rows, "comparison": dsp_pex.scores(tables)}
    (target / "response.json").write_bytes(formatted(result))
    print(result["comparison"], flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pdk", type=Path)
    cli.add_argument("--fetch", action="store_true")
    opts = cli.parse_args()
    if opts.pdk:
        run(opts.pdk.resolve(), opts.fetch)
    else:
        for k, v in inputs(opts.fetch).items():
            print(k, len(v), digest(v))
