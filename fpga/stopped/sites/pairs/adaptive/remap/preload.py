"""Test every constant preload without changing the fixed operand orders."""

import argparse
import csv
import io
import json
from collections import Counter
from pathlib import Path

from ....check import MODES, need, sha
from .. import lower
from . import guards, record

HERE = Path(__file__).resolve().parent
REVISION = "c9304646431d5e4d800ae500e3a81abe05302a96"
PLAN = "7e3d4180667a77ede32d3360cc83c23eb6308f40ecef05c26e8e18479b2b6016"
NAMES = ("original", "exchanged", "remap", "remap_exchange")
PRICES = (5, 5, 8, 12)
WIDTH = 65536


def orders():
    need(sha((HERE / "preload-plan.md").read_bytes()) == PLAN, "preload plan")
    source = (HERE.parents[1] / "order.json").read_bytes()
    previous = (HERE.parents[1] / "minimum.json").read_bytes()
    need(
        sha(source)
        == "60868789a6cfe85591d696e534a81a6f6256883e5da0091a6d8bf602480c2cf4"
        and sha(previous)
        == "bca58cd95abaeec8921cc7932353c951db408143ba1b4514cbf1f48e35af8938",
        "orders",
    )
    m = json.loads(previous)
    choices = {
        "short": m["objectives"]["diagnose"]["inputs"],
        "order": json.loads(source)["diagnose"][:5],
        "protected": m["diagnosis_multicover"][0]["inputs"],
        "correcting": m["diagnosis_multicover"][1]["inputs"],
    }
    need(
        tuple(map(len, choices.values())) == PRICES
        and all(len(set(x)) == len(x) and max(x) < 256 for x in choices.values()),
        "cost",
    )
    return choices


def populations():
    for k, name in enumerate(NAMES):
        mode = MODES[k % 2]
        if k < 2:
            data = lower.columns(mode)
            traces = data[:42] + data[43:]
        else:
            traces = [t[:8] for p, t in guards.read(mode, record.BASE / mode)]
        rows = list(dict.fromkeys(traces))
        need(len(rows) == (486, 426, 453, 397)[k], "class count")
        yield name, rows


def equalities(rows, x):
    masks = {}
    ids = [tuple(v[x] for v in row) for row in rows]
    for j, word in enumerate(ids):
        masks[word] = masks.get(word, 0) | (1 << j)
    return tuple(masks[w] for w in ids)


def distance(selected, count):
    """Bits in a set refer to classes. Count matches in parallel, then
    select the largest match count over all other classes in that image."""
    size = len(selected)
    need(size <= 15, "four counter planes")
    all_cases = (1 << count) - 1
    minimum = size
    ties = 0
    pending = 0
    for i, answers in enumerate(zip(*selected, strict=True)):
        other = all_cases ^ (1 << i)
        same = other
        ones = twos = fours = eights = 0
        for peers in answers:
            same &= peers
            carry = ones & peers
            ones ^= peers
            carry, twos = twos & carry, twos ^ carry
            carry, fours = fours & carry, fours ^ carry
            eights ^= carry
        if not i:
            detect = not same
        if same:
            pending += 1
            ties += same.bit_count()
            minimum = 0
        elif minimum:
            active = other
            best = 0
            for plane in (eights, fours, twos, ones):
                best *= 2
                if active & plane:
                    active &= plane
                    best += 1
            minimum = min(minimum, size - best)
    need(ties % 2 == 0 and len(selected[0]) == count, "tie symmetry")
    return minimum, ties // 2, pending, int(detect)


def full(rows, q):
    base = q * 256
    by_row = [tuple(c[base : base + 256] for c in r) for r in rows]
    freq = Counter(by_row)
    return (
        len(freq),
        sum(n * (n - 1) // 2 for n in freq.values()),
        sum(n for n in freq.values() if n > 1),
        int(freq[by_row[0]] == 1),
    )


def scan(name, rows, lists):
    controls = {x for seq in lists.values() for x in seq}
    for q in (1, 0, *range(2, 256)):
        values = {a: equalities(rows, 256 * q + a) for a in controls}
        if q % 64 == 0:
            print(name, "Q", q, flush=True)
        group = []
        for label, seq in lists.items():
            result = distance([values[x] for x in seq], len(rows))
            group.append((name, q, label, *result))
        if q == 1:
            print(group, flush=True)
        yield group, full(rows, q)


def generate():
    order = orders()
    summaries = {q: {label: [] for label in order} for q in range(256)}
    by_order = []
    all_rows = []
    for name, rows in populations():
        for values, row in scan(name, rows, order):
            q = values[0][1]
            all_rows.append((name, q, *row))
            by_order.extend(values)
            for _, _, label, d, *_ in values:
                summaries[q][label].append(d)
    for label in order:
        values = [min(summaries[q][label]) for q in range(256)]
        print(
            label,
            sorted(Counter(values).items()),
            "Q0/Q1",
            values[:2],
            "best",
            max(values),
            "first",
            values.index(max(values)),
            flush=True,
        )

    def encode(header, data):
        f = io.StringIO()
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header.split())
        w.writerows(sorted(data))
        return f.getvalue().encode("ascii")

    return {
        "orders.csv": encode(
            "image q order minimum_distance tied_pairs unresolved_classes detects",
            by_order,
        ),
        "rows.csv": encode(
            "image q distinct_codes tied_pairs unresolved_classes detects", all_rows
        ),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    for filename, blob in generate().items():
        file = HERE / filename
        if args.record:
            with file.open("xb") as f:
                f.write(blob)
        need(file.read_bytes() == blob, "constant preload result")
        print(filename, sha(blob))
