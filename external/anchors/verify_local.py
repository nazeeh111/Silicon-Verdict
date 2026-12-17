"""Check local calibration scenarios through explicit per-setting channel changes.

This independent path considers full cost pairs and every possible set of
preserved comparisons. It neither imports the local error producer nor uses
its relative-regret function or policy implementations.
"""

import hashlib
import json
from fractions import Fraction as F
from itertools import combinations, product

from . import verify_gain as base

B = base.BASE
require = base.require
GAIN = (F(499, 500), F(501, 500))
FACTORS = tuple(v / (w * w) for v, w in (GAIN, GAIN[::-1]))


def reconstruct():
    earlier = (B / "reissue.json").read_bytes()
    sealed = json.loads(earlier)
    base.check_gain(sealed)
    order = [b["index"] for b in sealed["reissue"]["crossings"]]
    plan = json.loads((B / "issue.json").read_bytes())
    costs = base.measurements()
    grid = list(product((73, 80, 87), (-193, -98, -5), (5, 98, 193)))
    known = [{i: grid[i] for i in plan["rules"][r]["set"]} for r in ("Decision", "Fit")]
    points = [t[1:] for t in costs if t[0] == 7 and t[1:] not in grid]
    require(len(points) == 204, "target census")
    sites = [(t, *[d[base.anchor(t, d)] for d in known]) for t in points]
    result = {}
    for mask in range(8):
        flags = tuple(map(int, format(mask, "03b")))
        shifts = {grid[k]: flag for k, flag in zip(order, flags, strict=True)}

        def choose(anchor, i, j, changes=shifts):
            def score(n):
                value = costs[n, *anchor]
                if anchor in changes and n in (7, 9):
                    step = changes[anchor] if n == 7 else 1 - changes[anchor]
                    value *= FACTORS[step]
                return value

            return i if score(i) <= score(j) else j

        for pick, k in zip(flags, order, strict=True):
            require(
                choose(grid[k], 7, 9) == (9 if pick else 7),
                "requested comparison unreachable",
            )

        signs = []
        table = []
        for t, da, fa in sites:
            for i, j in combinations(range(6, 11), 2):
                d = choose(da, i, j)
                f = choose(fa, i, j)
                if d == f:
                    continue
                require((i, j) == (7, 9), "unbudgeted comparison")
                signs.append(d)
                x, y = costs[d, *t], costs[f, *t]

                def difference(one, two, x=x, y=y):
                    u = x * one
                    v = y * two
                    return u / min(u, v) - v / min(u, v)

                table.append(
                    (difference(*FACTORS), difference(1, 1), difference(*FACTORS[::-1]))
                )
        result[flags] = (signs, table)

    nominal = tuple(int(costs[7, *grid[k]] > costs[9, *grid[k]]) for k in order)
    require(nominal == (1, 0, 0), "nominal choices")
    return hashlib.sha256(earlier).hexdigest(), order, result


def minimums(order, rows):
    # Independently evaluate all eight guard subsets against every bad
    # assignment. Each bad word must disagree with a preserved comparison.
    def minimum(allow_equal):
        orig = (1, 0, 0)
        bad = [
            {k for k, c, r in zip(order, codes, orig, strict=True) if c != r}
            for codes, (signs, table) in rows.items()
            if (
                sum(x[0] for x in table) < 0
                if allow_equal
                else sum(x[0] for x in table) <= 0
            )
        ]
        valid = []
        for bits in product((True, False), repeat=len(order)):
            keep = {k for k, b in zip(order, bits, strict=True) if b}
            if all(p & keep for p in bad):
                valid.append(sorted(keep))
        return sorted(s for s in valid if len(s) == min(map(len, valid)))

    return minimum(True), minimum(False)


def verify(doc, prepared):
    digest, order, rows = prepared
    weak, strict = minimums(order, rows)
    expected = {
        "gain_certificate_sha256": digest,
        "scope": "post hoc, external readings, errors may differ by setting",
        "approves_fabrication": False,
        "project_devices": 0,
        "scale": 10**12,
        "radius": 2000000000,
        "anchor_order": order,
        "assignments": [],
        "all_minimum_weak": weak,
        "all_minimum_strict": strict,
    }
    for (codes, (chosen, table)), given in zip(
        rows.items(), doc["assignments"], strict=True
    ):
        entry = {
            "choose09": list(codes),
            "decision_07": chosen.count(7),
            "decision_09": chosen.count(9),
        }
        for col, k in enumerate(("lower", "nominal", "upper")):
            box = given[k]
            require(
                all(type(v) is int for v in box)
                and (box[1] - box[0] == 1 if table else box == [0, 0]),
                "enclosure",
            )
            base.verify_enclosure([x[col] for x in table], box)
            entry[k] = box
        expected["assignments"].append(entry)
    require(
        json.dumps(doc, sort_keys=True) == json.dumps(expected, sort_keys=True),
        "setting uncertainty record",
    )
    return weak, strict


if __name__ == "__main__":
    print(
        "Direct channel adjustments for all eight attainable decisions.",
        verify(json.loads((B / "local-errors.json").read_bytes()), reconstruct()),
    )
