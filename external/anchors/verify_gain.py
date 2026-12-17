"""Replay the recalibration proof by comparing absolute scores for each of 2,040 pairs.

Use exact ratios for the calibration decisions. Bound loss sums with directed
integer rounding. No policy, scorer or gain implementation is imported here.
"""

import csv
import hashlib
import itertools
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

BASE = Path(__file__).resolve().parent / "records"
PAIR = (7, 9)
SCALE = 10**12
# Commitment over the five named source digests, including the issued sets.
INPUTS = "17617bc3d6adb5e916473e1d285efdc9feea6d28ea9432f911d1d4ee36d74ba6"


def require(ok, label):
    if not ok:
        raise ValueError("gain replay: " + label)


def measurements():
    points = {}
    for file in ("assessment.csv", "fit.csv"):
        with (BASE / file).open(encoding="ascii", newline="") as f:
            for row in csv.reader(f):
                if row[0] == "dut" or int(row[0]) < 6:
                    continue
                k = tuple(map(int, row[:4]))
                require(
                    len(row) == 7 and row[-1] == "ok" and k not in points, "reading"
                )
                points[k] = abs(Fraction(row[5])) / (Fraction(row[4]) ** 2)
    require(len(points) == 1155, "counts")
    return points


def verify_enclosure(terms, box, n=2040):
    require(len(box) == 2 and box[1] - box[0] in (0, 1), "bounds")
    # Sum each term outwards before dividing by the number of decisions.
    # The final brackets are checked at a much finer scale than the report.
    finer = 10**16
    lows = []
    highs = []
    for x in terms:
        a = x.numerator * SCALE * finer
        b = x.denominator
        lows.append(a // b)
        highs.append(-((-a) // b))
    require(
        box[0] * n * finer <= sum(lows) and sum(highs) <= box[1] * n * finer,
        "loss enclosure",
    )


def anchor(t, options):
    def ordering(a):
        v, b, c = options[a]
        return ((v - t[0]) ** 2 * 39601 + ((t[1] - b) ** 2 + (t[2] - c) ** 2) * 256, a)

    return min(options, key=ordering)


def relative(gain_step):
    return Fraction((SCALE + gain_step) ** 3, (SCALE - gain_step) ** 3)


def verify_step(z, bracket):
    a, b = bracket
    require(
        -SCALE < a < b < SCALE and b == a + 1 and relative(a) <= z < relative(b),
        "calibration crossing",
    )


def check_gain(cert):
    require(
        cert["post_hoc"] is cert["external_only"] is True
        and cert["physical_sv"] is cert["approves_fabrication"] is False,
        "scope",
    )
    require(
        cert["scale"]
        == "outward integer intervals, gain and relative regret in units of 1e-12",
        "scale",
    )

    for name in ("choices.csv", "results.json", "fit.csv", "assessment.csv"):
        require(
            hashlib.sha256((BASE / name).read_bytes()).hexdigest()
            == cert["input_sha256"][name],
            "sources",
        )
    source = dict(cert["input_sha256"])
    require(len(source) == 4, "unexpected source")
    issue = (BASE / "issue.json").read_bytes()
    source["issue.json"] = hashlib.sha256(issue).hexdigest()
    require(
        hashlib.sha256(json.dumps(source, sort_keys=True).encode()).hexdigest()
        == INPUTS,
        "input commitment",
    )
    records = measurements()
    doc = cert["reissue"]
    require(doc["radius_checked"] == "1/500", "checked radius")
    issued = json.loads(issue)
    labels = sorted({k[1:] for k in records})
    grid = [
        t
        for t in labels
        if t[0] in (73, 80, 87) and -t[1] in (193, 98, 5) and t[2] in (5, 98, 193)
    ]
    require(len(grid) == 27, "grid")
    active = [
        {i: grid[i] for i in issued["rules"][name]["set"]}
        for name in ("Decision", "Fit")
    ]
    all_anchors = active[0] | active[1]
    pairs = list(itertools.combinations(range(6, 11), 2))
    raw = [(t, pair) for t in labels if t not in grid for pair in pairs]
    require(len(raw) == 2040, "scope of bound")
    details = {}
    different = Counter()
    rules = ("Decision", "Fit", "Distance", "Center", "Speed", "Interpolate")
    with (BASE / "choices.csv").open(encoding="ascii", newline="") as choices:
        for r in csv.DictReader(choices):
            t = tuple(int(r[s]) for s in ("vdd", "vbbn", "vbbp"))
            pair = int(r["left"]), int(r["right"])
            require((t, pair) not in details, "duplicate choice")
            flags = {r[name] for name in rules}
            require(flags <= {"L", "R"}, "invalid choice")
            if len(flags) > 1:
                different[pair] += 1
            ai, bi = (anchor(t, d) for d in active)
            left, right = (records[i, *t] for i in pair)
            details[t, pair] = (
                ai,
                bi,
                left,
                right,
                r["Decision"],
                r["Fit"],
                r["Speed"],
            )
    require(list(details) == raw, "choices")
    require(
        different == {PAIR: 173}
        and cert["all_rules"]
        == {"pair": list(PAIR), "attempts": len(details), "nonunanimous": 173},
        "six-rule disagreements",
    )
    counts = Counter(
        (row[0], row[1]) for (_, pair), row in details.items() if pair == PAIR
    )
    require(
        doc["anchor_counts"] == [[a, b, n] for (a, b), n in sorted(counts.items())],
        "nearest anchor counts",
    )
    boundary = {}
    for i, j in pairs:
        for k, t in all_anchors.items():
            boundary[i, j, k] = records[j, *t] / records[i, *t]
    lo = Fraction(499, 501) ** 3
    hi = 1 / lo
    inside = sorted(
        (q, (i, j, k)) for (i, j, k), q in boundary.items() if lo <= q <= hi
    )
    require(
        [v for _, v in inside] == [(7, 9, 24), (7, 9, 12), (7, 9, 22)],
        "other pairs change",
    )
    nearest = min((max(z, 1 / z), k, z) for k, z in boundary.items() if k[:2] != PAIR)
    other = doc["nearest_other_pair"]
    require(nearest[1] == (*other["pair"], other["anchor"]), "nearest outside pair")
    verify_step(nearest[2], other["signed_gain"])
    for (z, key), given in zip(inside, doc["crossings"], strict=True):
        require(
            key[2] == given["index"] and z == Fraction(given["factor"]), "wrong trigger"
        )
        verify_step(z, given["signed_gain"])
    edges = [lo, *[z for z, _ in inside], hi]
    require(
        edges[1] * edges[3] < 1
        and edges[1] < 1 < edges[2] < edges[3]
        and doc["last_guaranteed_index"] == 22,
        "which boundary is closest",
    )

    def decide(t, pair, site, z):
        i, j = pair
        a = all_anchors[site]
        # Across the permitted box no other pair changes. Keeping their
        # original values suffices to compute the contrast.
        factor = z if pair == PAIR else 1
        return "L" if factor * records[i, *a] <= records[j, *a] else "R"

    def table(z):
        result = []
        changes = [0, 0]
        for (t, pair), (a, b, x, y, old1, old2, _) in details.items():
            pick = decide(t, pair, a, z)
            pred = decide(t, pair, b, z)
            changes[0] += pick != old1
            changes[1] += pred != old2
            if pick != pred:
                require(pair == PAIR, "unaccounted pair")
                result.append((pick, x, y))
        return result, changes

    def errors(values, z):
        return [
            ((x * z - y) if first == "L" else (y - x * z)) / min(x * z, y)
            for first, x, y in values
        ]

    require(table(1)[1] == [0, 0], "changed nominal decisions")
    require(table(lo)[0] == [], "left end")
    for (a, b), cell in zip(itertools.pairwise(edges), doc["cells"], strict=True):
        active_rows, _ = table(b)
        require(table((a + b) / 2)[0] == active_rows, "tie side")
        require(len(active_rows) == cell["active"], "active set")
        signs = {1 if flag == "L" else -1 for flag, _, _ in active_rows}
        require(
            len(signs) <= 1 and next(iter(signs), 0) == cell["direction"],
            "no uniform direction",
        )
        verify_enclosure(errors(active_rows, a), cell["left_limit"])
        verify_enclosure(errors(active_rows, b), cell["right_included"])
        if cell["direction"] != 0:
            require(
                all(
                    min(v * cell["direction"] for v in cell[k]) > 0
                    for k in ("left_limit", "right_included")
                ),
                "sign",
            )
    for name, gain in (
        ("plus_0.1_percent", 10**9),
        ("minus_0.17_percent", -1700000000),
    ):
        z = relative(gain)
        points, n = table(z)
        require(
            n == doc[name]["changed_choices"]
            and len(points) == doc[name]["disagreements"],
            "gain example",
        )
        verify_enclosure(errors(points, z), doc[name]["mean_delta"])
    orig, edits = table(1)
    item = doc["plus_0.1_percent_fixed"]
    require(
        item["changed_choices"] == edits and item["disagreements"] == len(orig),
        "fixed counts",
    )
    verify_enclosure(errors(orig, relative(10**9)), item["mean_delta"])
    costs = {}
    for (t, pair), (_, _, x, y, _, fit, fast) in details.items():
        if fit != fast:
            require(pair == PAIR and fast == "R" and fit == "L", "speed contrast")
            costs[t] = (x, y)
    speed = cert["speed_minus_fit_fixed"]
    require(len(costs) == speed["switched"] == 159, "speed switches")

    def speed_errors(k):
        return [
            (y - x * relative(-k)) / min(y, x * relative(-k)) for x, y in costs.values()
        ]

    a, b = speed["adverse_gain"]
    require(
        0 < a < b < SCALE
        and b - a == 1
        and sum(speed_errors(a)) < 0 <= sum(speed_errors(b)),
        "speed root",
    )
    verify_enclosure(speed_errors(500000000), speed["at_0.05_percent"])
    omissions = sorted(zip(speed_errors(0), costs, strict=True))
    require(
        [list(x[1]) for x in omissions[:2]] == speed["two_deletions"], "worst settings"
    )
    verify_enclosure([x[0] for x in omissions[1:]], speed["after_one"], 2030)
    verify_enclosure([x[0] for x in omissions[2:]], speed["after_two"], 2020)
    return len(details)


if __name__ == "__main__":
    n = check_gain(json.loads((BASE / "reissue.json").read_bytes()))
    print(
        n,
        "pair decisions. Three exact calibration boundaries. Wins and losses on external data only.",
    )
