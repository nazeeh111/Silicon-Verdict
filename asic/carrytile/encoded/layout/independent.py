"""Independent integer replay of target selection, coverage, switching costs and losses."""

import csv
import hashlib
import io
import json
import zlib
from fractions import Fraction
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODES = ("carrytile", "carryfliptile")
PROGRAMS = (0, 8, 32)
CORNERS = ("tt", "ss", "ff")
CLASSES = list(product(range(2), range(33)))
DATA = ROOT / "analysis"
TABLE = ROOT.parents[1] / "bypass/records/directions/classes.csv"
BITS = (1 << 32) - 1


def check(cond, what):
    if not cond:
        raise ValueError(what)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def columns(raw):
    return list(csv.DictReader(io.StringIO(raw.decode("ascii"))))


def load_slots(path, expected):
    stream = zlib.decompressobj()
    raw = stream.decompress(path.read_bytes(), 2 * 1024 * 1024)
    check(
        stream.eof and not stream.unused_data and sha(raw) == expected, "changed slots"
    )
    rows = columns(raw)
    check(len(rows) == 4608, "absent directions")
    by = {}
    for line in rows:
        layout, corner = line["layout"], line["corner"]
        c, lane, bit, e = [int(line[n]) for n in ("carry", "lane", "bit", "initial")]
        key = layout, corner, c, lane, bit, e
        slack = Fraction(line["slack_s"]) * 10**15
        period = 125000000 - round(slack)
        check(
            period == int(line["period_fs"]) and key not in by,
            "duplicate pin or reconstruction",
        )
        check(
            abs(
                Fraction(line["required_s"])
                - Fraction(line["arrival_s"])
                - Fraction(line["slack_s"])
            )
            <= Fraction(1, 10**12),
            "slack consistency",
        )
        by[key] = period
    return by


def decisions(records, forecasts, weights):
    total = sum(weights)
    predicted = sum(w * x for x, w in zip(forecasts, weights, strict=True))
    d = sum(w * r[0] for r, w in zip(records, weights, strict=True))
    n = sum(w * r[1] for r, w in zip(records, weights, strict=True))
    oracle = sum(w * min(pair) for w, pair in zip(weights, records, strict=True))
    costs = sum(
        w * pair[int(g > 0)]
        for pair, g, w in zip(records, forecasts, weights, strict=True)
    )
    fixed = (d, n)[int(predicted > 0)] - min(d, n)
    wrong = sum(
        w
        for pair, g, w in zip(records, forecasts, weights, strict=True)
        if pair[int(g > 0)] > min(pair)
    )
    mae = sum(
        w * abs(g - pair[0] + pair[1])
        for w, g, pair in zip(weights, forecasts, records, strict=True)
    )
    return (
        Fraction(fixed, total),
        Fraction(costs - oracle, total),
        Fraction(wrong, total),
        Fraction(mae, total),
    )


def select(pins, layout, t, c, k):
    # One independently constructed pair of operands has exactly the
    # desired propagation count. Inspect the bits of its two modular sums.
    a = 0x3BB83D55
    q = a ^ ((1 << k) - 1)
    first = (a + q + c) & BITS
    last = (a + q + int(not c)) & BITS
    res = []
    for lane in (0, 1):
        choices = []
        for bit in range(32):
            if ((first ^ last) >> bit) & 1:
                up = (first >> bit) & 1
                choices.append((pins[layout, t, c, lane, bit, up], bit))
        res.append(max(choices))
    return res


def replay(data=DATA):
    views = json.loads((data / "views.json").read_bytes())
    scored = json.loads((data / "results.json").read_bytes())
    check(
        views["physical"] is scored["physical"] is False
        and scored["measurements"] == 0
        and scored["decision"] == views["decision"] == "HOLD",
        "scope",
    )
    check(
        sha((data / "views.json").read_bytes()) == scored["timing_summary"],
        "changed views",
    )
    slots = load_slots(data / "slots.csv.z", views["endpoint_csv"])
    labels = (data / "classes.csv").read_bytes()
    check(sha(labels) == scored["classes"], "class table")
    classes = {
        (v["layout"], v["corner"], int(v["carry"]), int(v["k"])): v
        for v in columns(labels)
    }
    check(len(classes) == 1188, "lost class")
    moments = [(1 << (63 - k)) if k < 32 else (1 << 32) for _, k in CLASSES]
    check(sum(moments) == 1 << 65, "input mass")
    spec = json.loads((ROOT / "forecast.json").read_bytes())
    check(
        spec["coefficient"] == "0"
        and sha(TABLE.read_bytes()) == spec["training_classes"],
        "frozen rule",
    )
    prior = {
        (r["layout"], r["corner"], int(r["carry"]), int(r["k"])): int(r["gap_fs"])
        for r in columns(TABLE.read_bytes())
    }
    allcosts = {}
    for t, width in product(CORNERS, PROGRAMS):
        targets = []
        for i, order in enumerate(MODES):
            mode = order + "-f" + str(width)
            records = []
            rules = {
                name: []
                for name in (
                    "matched",
                    "same",
                    "pool",
                    "calibrated",
                    "always_direct",
                    "always_neural",
                )
            }
            bits = []
            for (c, k), count in zip(CLASSES, moments, strict=True):
                item = classes[mode, t, c, k]
                row = select(slots, mode, t, c, k)
                loc = [b for _, b in row]
                bits.append(loc)
                check(
                    loc == [int(item["bit0"]), int(item["bit1"])]
                    and int(item["cases"]) == count,
                    "target mismatch",
                )
                pair = [row[i][0], row[1 - i][0]]
                check(
                    pair == [int(item["direct_fs"]), int(item["neural_fs"])]
                    and pair[0] - pair[1] == int(item["gap_fs"]),
                    "order",
                )
                records.append(pair)
                gaps = [
                    prior[slot + "-" + variant, t, c, k]
                    for slot in (order, MODES[1 - i])
                    for variant in ("matched", "tagged")
                ]
                for rule, v in zip(
                    rules,
                    (
                        gaps[0],
                        Fraction(sum(gaps[:2]), 2),
                        Fraction(sum(gaps), 4),
                        Fraction(sum(gaps[2:]), 2),
                        -1,
                        1,
                    ),
                    strict=True,
                ):
                    rules[rule].append(v)
                    if not rule.startswith("always"):
                        check(
                            Fraction(item[rule + "_forecast_fs"]) == v,
                            "incorrect forecast",
                        )
            actual = scored["layouts"][mode + "/" + t]
            peaks = [
                max(
                    v
                    for key, v in slots.items()
                    if key[0] == mode and key[1] == t and key[3] == lane
                )
                for lane in [i, 1 - i]
            ]
            check(peaks[0] - peaks[1] == actual["peak_gap_fs"], "peak")
            for objective, w in (("uniform", moments), ("equal", [1] * 66)):
                summary = actual[objective]
                gap = Fraction(
                    sum(m * (r[0] - r[1]) for r, m in zip(records, w, strict=True)),
                    sum(w),
                )
                check(gap == Fraction(summary["actual_gap_fs"]), "wrong mean")
                for rule, items in rules.items():
                    fields = summary["rules"][rule]
                    values = decisions(records, items, w)
                    for j, key in enumerate(
                        (
                            "whole_excess_fs",
                            "selectable_excess_fs",
                            "wrong_mass",
                            "mae_fs",
                        )
                    ):
                        if rule.startswith("always") and key == "mae_fs":
                            continue
                        check(values[j] == Fraction(fields[key]), "selection mismatch")
                        allcosts.setdefault(
                            (t + "/" + objective, rule, key), []
                        ).append(values[j])
            targets.append(bits)
        for rule, masks in (
            ("fitted", (23, 121, 55, 127)),
            ("none", (0,) * 4),
            ("low7", (127,) * 4),
            ("low8", (255,) * 4),
        ):
            measured = [0, 0, 0]
            for n, m in enumerate(moments):
                # Explicit census over the distinct Q bits in this target set.
                allbits = targets[0][n] + targets[1][n]
                unique = sorted(set(allbits))
                initial = CLASSES[n][0]
                for state in product((0, 1), repeat=len(unique)):
                    sample = dict(zip(unique, state, strict=True))
                    good = [
                        (mask >> bit) & 1
                        or sample[bit] == (initial ^ int(bit < CLASSES[n][1]))
                        for bit, mask in zip(allbits, masks, strict=True)
                    ]
                    for j, part in enumerate((good[:2], good[2:], good)):
                        if all(part):
                            measured[j] += m // (1 << len(unique))
            fractions = [Fraction(x, 1 << 65) for x in measured]
            known = scored["coverage"][str(width) + "/" + t][rule]
            check(
                fractions == list(map(Fraction, known["fraction"]))
                and known["met"] == (fractions[2] >= Fraction(199, 200)),
                "policy coverage",
            )
    for (key, rule, metric), values in allcosts.items():
        check(
            len(values) == 6
            and sum(values) / 6
            == Fraction(scored["totals"][key]["rules"][rule][metric]),
            "aggregate",
        )
    print(
        "Verified",
        len(slots),
        "paths,",
        len(classes),
        "classes,",
        len(allcosts),
        "aggregates and 108 coverage fractions.",
    )


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path, default=DATA)
    replay(cli.parse_args().folder)
