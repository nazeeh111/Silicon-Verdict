"""Exact visibility, coverage, and choice cost under uniform pairs of operands.

Every input triple is counted once per independent layout and corner.
A score is conditional on a selected transition, not a delay measurement.
"""

import argparse
import csv
import io
import zlib
from collections import Counter, defaultdict
from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
from typing import NamedTuple

from manufacturing.records import digest, formatted, require

from . import design, review

PLAN = "126c67fe760f1b5db91383088d0de520f1b9516bb774248189be65ad79b9c437"
PIN = "3e3d8e1e38b850c036bf30af01ca674e72fa7972"
TABLE = "50f85a4924fee80706437636790894a6ad83d00dd30c9c28d1ee82452c81beca"
N = 4096
WIDTH = 32
TOTAL = 1 << (2 * WIDTH + 1)
MARGIN = 50000
HOME = review.HOME


class Path(NamedTuple):
    fs: int
    bit: int
    initial: int


class Selection(NamedTuple):
    a: Path
    b: Path
    selector: int
    positions: int


def select(lanes, c, k):
    """Maximum duration, then larger bit. A direction at the bit is necessary."""

    def peak(raw):
        return max(
            (p for p in raw if p.bit <= k and p.initial == (c ^ int(p.bit < k))),
            default=None,
        )

    a, b = map(peak, lanes)
    if a is None or b is None:
        return None
    selector = (a.initial ^ c) + 2 * (b.initial ^ c)
    return Selection(a, b, selector, len({a.bit, b.bit}))


def seen(selection, q):
    return all(((q >> p.bit) & 1) == p.initial for p in selection[:2])


def population(width, k):
    require(1 <= width <= 32 and 0 <= k <= width, "operand class")
    return 1 << (2 * width - min(k + 1, width))


def inputs(n=N):
    require(type(n) is int and 0 <= n <= N, "sample size")
    for j in range(n):
        row = sha256(f"sv-visible-reference-v1/{j}".encode("ascii")).digest()
        yield (
            int.from_bytes(row[:4], "big"),
            int.from_bytes(row[4:8], "big"),
            row[8] & 1,
        )


def input_bytes():
    return b"".join(
        a.to_bytes(4, "big") + q.to_bytes(4, "big") + bytes([c]) for a, q, c in inputs()
    )


@lru_cache(maxsize=1)
def sources():
    raw = zlib.decompress((HOME / "timing/endpoints.csv.z").read_bytes())
    require(digest(raw) == TABLE, "endpoint table changed")
    rows = defaultdict(lambda: [[], []])
    for item in csv.DictReader(raw.decode("ascii").splitlines()):
        mode, corner = item["mode"], item["corner"]
        require(item["launch"] in ("rise", "fall"), "direction")
        c = int(item["launch"] == "fall")
        key = mode, corner, c, item["query"]
        points = rows[key][int(item["lane"])]
        p = Path(int(item["period_fs"]), int(item["bit"]), int(item["end_initial"]))
        require(
            p.initial in (0, 1) and p.fs > 0 and p.bit == len(points), "endpoint order"
        )
        points.append(p)
    expected = {
        (m, t, c, q)
        for m in review.project.MODES
        for t in review.LABELS
        for c in (0, 1)
        for q in review.QUERIES
    }
    require(
        expected == set(rows)
        and all(len(l) == WIDTH for banks in rows.values() for l in banks),
        "endpoint inventory",
    )
    return {key: tuple(tuple(b) for b in value) for key, value in rows.items()}


def row(mode, corner, carry, k):
    pools = sources()
    pair = select(pools[mode, corner, carry, "arithmetic-0"], carry, k)
    if pair is None:
        return None
    bypass = pools[mode, corner, carry, f"bypass-{pair.selector}"]
    matched = mode.endswith("-matched")
    for lane, p in enumerate(pair[:2]):
        before = (1 << k) - 1 + carry
        after = (1 << k) - 1 + 1 - carry
        require(
            ((before >> p.bit) & 1) == p.initial != ((after >> p.bit) & 1),
            "arithmetic transition",
        )
        actual = bypass[lane][p.bit]
        expected = carry ^ (int(matched) & (pair.selector >> lane))
        require(actual.initial == expected, "reported bypass transition")
    joint = all(
        bypass[lane][p.bit].initial == p.initial for lane, p in enumerate(pair[:2])
    )
    require(joint == (matched or pair.selector == 0), "wrong bypass eligibility")
    return pair, joint


def add(total, weight, gap, choice):
    """Retain integer numerators. choice is the signed unconditional gap."""
    total["weight"] += weight
    total["gap_fs"] += weight * gap
    total["loss_fs"] += weight * max(0, gap if choice <= 0 else -gap)
    total["reversal"] += weight * int(
        min(abs(choice), abs(gap)) > MARGIN and gap * choice < 0
    )


def pack(s):
    w = s["weight"]
    return {
        "weight": str(w),
        **{
            dest: str(Fraction(s[src], w)) if w else None
            for src, dest in (
                ("loss_fs", "mean_excess_fs"),
                ("gap_fs", "mean_gap_fs"),
                ("reversal", "reversal_rate"),
            )
        },
    }


def audit(mode, corner):
    doc = review.delivered(mode)
    order = 1 if doc["methods"][0] == "default" else -1
    costs = [
        max(
            p.fs
            for c in (0, 1)
            for p in sources()[mode, corner, c, "arithmetic-0"][lane]
        )
        for lane in (0, 1)
    ]
    choice = order * (costs[0] - costs[1])
    matched = mode.endswith("-matched")
    balances = defaultdict(Counter)
    counts = Counter()
    records = {}

    def register(item, weight, visible, family):
        counts[family + "_total"] += weight
        if item is None:
            counts[family + "_unranked"] += weight
            return
        selection, joint = item
        gap = order * (selection.a.fs - selection.b.fs)
        add(balances[family], weight, gap, choice)
        add(balances[family + "_visible"], visible, gap, choice)
        add(balances[family + "_weighted"], visible << selection.positions, gap, choice)
        add(balances[family + "_joint"], visible * int(joint), gap, choice)
        if family == "exact":
            add(balances["equal_classes"], 1, gap, choice)

    classes = []
    for c in (0, 1):
        for k in range(WIDTH + 1):
            item = row(mode, corner, c, k)
            weight = population(WIDTH, k)
            visible = weight >> item[0].positions if item else 0
            records[c, k] = item
            register(item, weight, visible, "exact")
            if item:
                t, can = item
                fields = [
                    t.a.bit,
                    t.a.initial,
                    t.a.fs,
                    t.b.bit,
                    t.b.initial,
                    t.b.fs,
                    t.selector,
                    visible,
                    visible * int(can),
                ]
            else:
                fields = [""] * 7 + [0, 0]
            classes.append([mode, corner, c, k, weight, *fields])
    for a, q, c in inputs():
        p = a ^ q
        k = (p ^ (p + 1)).bit_length() - 1
        entry = records[c, k]
        active = 0
        if entry:
            sel, _ = entry
            before, after = a + q + c, a + q + 1 - c
            require(
                all(
                    ((before >> w.bit) & 1) == w.initial != ((after >> w.bit) & 1)
                    for w in sel[:2]
                ),
                "sample mismatch",
            )
            active = int(all((q ^ after) & (1 << w.bit) for w in sel[:2]))
            require(bool(active) == seen(sel, q), "sample visibility")
        register(entry, 1, active, "sample")
    require(
        counts["exact_total"] == TOTAL and counts["sample_total"] == N,
        "population size",
    )
    require(balances["exact"] == balances["exact_weighted"], "failed inverse weighting")
    for family in ("exact", "sample"):
        require(
            balances[family]["weight"] + counts[family + "_unranked"]
            == counts[family + "_total"],
            "denominator",
        )
        if matched:
            require(
                balances[family + "_joint"] == balances[family + "_visible"],
                "selector mismatch",
            )
    return {
        "unconditional_gap_fs": choice,
        "unranked": {k: str(counts[k + "_unranked"]) for k in ("exact", "sample")},
        "groups": {k: pack(v) for k, v in balances.items()},
    }, classes


def generate():
    require(
        digest((design.HERE / "population.md").read_bytes()) == PLAN,
        "registration text",
    )
    rows = io.StringIO()
    writer = csv.writer(rows, lineterminator="\n")
    writer.writerow(
        ["layout", "corner", "carry", "k", "total", "bit0", "start0", "period0_fs", "bit1", "start1", "period1_fs", "selector", "visible", "joint"]
    )
    findings = {}
    for mode in review.project.MODES:
        by_corner = {}
        for corner in review.LABELS:
            by_corner[corner], data = audit(mode, corner)
            writer.writerows(data)
        findings[mode] = by_corner
    table = rows.getvalue().encode("ascii")
    result = {
        "schema": "sv-write-population-1",
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "evidence": "endpoint_direction_model",
        "registration": PIN,
        "endpoints": TABLE,
        "rows": digest(table),
        "sample": digest(input_bytes()),
        "sample_size": N,
        "population": str(TOTAL),
        "layouts": findings,
    }
    return result, table


def display(report):
    def pct(s, n):
        return f"{100 * int(s) / int(n):.4f}%"

    for m, x in report["layouts"].items():
        g = x["tt"]["groups"]
        print(
            m,
            "rankable",
            pct(g["exact"]["weight"], TOTAL),
            "arithmetic",
            pct(g["exact_visible"]["weight"], g["exact"]["weight"]),
            "joint",
            pct(g["exact_joint"]["weight"], g["exact"]["weight"]),
            "mean loss in ps",
            *[
                round(float(Fraction(g[k]["mean_excess_fs"])) / 1000, 6)
                for k in (
                    "exact",
                    "exact_visible",
                    "sample",
                    "sample_visible",
                    "sample_weighted",
                    "equal_classes",
                )
            ],
        )
    print("Model only. No observed failures. HOLD.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    report, table = generate()
    target = HOME / "population"
    if args.record:
        design.write(target, {"summary.json": formatted(report), "classes.csv": table})
    require(
        (target / "summary.json").read_bytes() == formatted(report)
        and (target / "classes.csv").read_bytes() == table,
        "weights or outputs changed",
    )
    display(report)
