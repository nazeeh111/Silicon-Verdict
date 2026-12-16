"""Independent integer replay of the common-table sensitivity calculation.

Each comparison uses one realization of all costs. The checker enumerates
corners, retaining a set of attainable pairs of running maximum regrets.
It does not import the optimizer or the registered scoring implementation.
"""

import json
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "asic/fourway/records"
METHODS = ("binary", "direct", "signed", "skew")
ROUTING = {
    "four": {
        6: "direct",
        7: "signed",
        8: "signed",
        9: "direct",
        10: "binary",
        11: "skew",
        12: "skew",
        13: "binary",
    },
    "exchange4": {
        6: "signed",
        7: "direct",
        8: "direct",
        9: "signed",
        10: "skew",
        11: "binary",
        12: "binary",
        13: "skew",
    },
}
PIN = "0597dab369bc02d453c109263fa0bb63ca86398438304b5b6c97c4eacd634e5c"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def read():
    data = (HERE / "results.json").read_bytes()
    need(sha256(data).hexdigest() == PIN, "unknown table")
    package = json.loads(data)
    need(
        package["physical"] is package["approved"] is False
        and package["outcome"] == "HOLD",
        "not a simulation",
    )
    rows = {}
    for name, mapping in ROUTING.items():
        data = (BASE / name / (name + ".json")).read_bytes()
        need(sha256(data).hexdigest() == package["inputs"][name], "wrong assignment")
        val = json.loads(data)
        need(
            val["physical"] is val["approved"] is False and val["mode"] == name,
            "not assigned",
        )
        for view in ("tt", "ss", "ff"):
            cells = val["answers"]["static"][view]["registers"]["held_max"]
            samples = {m: [] for m in METHODS}
            for index, item in cells.items():
                n = int(index) // 8
                if n in mapping:
                    need(
                        type(item["fs"]) is int and item["fs"] > 0,
                        "invalid data endpoint",
                    )
                    samples[mapping[n]].append(item["fs"])
            need(all(len(v) == 16 for v in samples.values()), "incomplete copy")
            rows[name + "/" + view] = {m: max(a) for m, a in samples.items()}
    return package, rows


def pairs(row, lead, other):
    v = min(row.values())
    return row[lead] - v, row[other] - v


def compare(rows, leader, other, radius, shared):
    """Units here are quarter femtoseconds, including the input table."""
    methods = sorted(next(iter(rows.values())))
    signs = list(product((-radius, radius), repeat=len(methods)))

    def point(row, z):
        return {m: row[m] + d for m, d in zip(methods, z, strict=True)}

    if shared:
        for z in signs:
            a, b = zip(
                *(pairs(point(row, z), leader, other) for row in rows.values()),
                strict=True,
            )
            if max(a) >= max(b):
                return True
        return False
    possible = {(0, 0)}
    for row in rows.values():
        increments = {pairs(point(row, z), leader, other) for z in signs}
        possible = {(max(a, c), max(b, d)) for a, b in possible for c, d in increments}
    return any(a >= b for a, b in possible)


def regret(rows):
    result = {m: 0 for m in next(iter(rows.values()))}
    for row in rows.values():
        for m in row:
            result[m] = max(result[m], *(row[m] - v for v in row.values()))
    return result


def menus(rows, records):
    sets = {tuple(x["subset"]): x for x in records}
    need(len(records) == len(sets) == 15, "incomplete menus")
    for n in range(1, 5):
        for s in combinations(METHODS, n):
            entry = sets[s]

            def evaluate(q, s=s):
                value = 0
                for row in rows.values():
                    for signs in product((-q, q), repeat=4):
                        changed = {
                            k: row[k] + v for k, v in zip(METHODS, signs, strict=True)
                        }
                        value = max(
                            value, min(changed[m] for m in s) - min(changed.values())
                        )
                return value

            for rad, k in ((0, "worst_fs"), (100000, "worst_at_25ps_fs")):
                need(evaluate(rad) == 4 * entry[k], "wrong list loss")
            lim = entry["twice_zero_loss_radius_fs"]
            if entry["worst_fs"] > 0 or n == 4:
                need(lim is None, "spurious finite limit")
            else:
                need(
                    type(lim) is int
                    and lim >= 0
                    and evaluate(2 * lim) == 0
                    and evaluate(2 * lim + 1) > 0,
                    "incorrect menu boundary",
                )


def percent(costs, name, ratio):
    """Bound every row from above and require an exact equality on at least one."""
    fields = ratio.split("/")
    need(
        len(fields) in (1, 2) and all(x.isascii() and x.isdecimal() for x in fields),
        "malformed ratio",
    )
    n, d = int(fields[0]), int(fields[1]) if len(fields) == 2 else 1
    need(d > 0, "zero denominator")
    gaps = []
    for row in costs.values():
        base = min(row.values())
        need(base > 0, "nonpositive period")
        gaps.append(n * base - 100 * d * (row[name] - base))
    need(min(gaps) == 0, "wrong relative percentage")


def via_row(table, row, i, k, q):
    """Require the loss of i in one specified row to match all k losses."""

    def vectors(name):
        values = table[name]
        for signs in product((-q, q), repeat=len(values)):
            point = {m: v + s for (m, v), s in zip(values.items(), signs, strict=True)}
            yield pairs(point, i, k)

    outside = max(min(b for _, b in vectors(name)) for name in table if name != row)
    return any(a >= b and a >= outside for a, b in vectors(row))


def via_method(table, i, k, j, q):
    """For the common offset model, check the exact witness comparator."""
    for directions in product((-q, q), repeat=len(METHODS)):
        z = dict(zip(METHODS, directions, strict=True))
        possible = max(row[i] - row[j] + z[i] - z[j] for row in table.values())
        if all(
            row[k] + z[k] - row[m] - z[m] <= possible
            for row in table.values()
            for m in METHODS
        ):
            return True
    return False


def verify(costs, doc):
    need(
        doc["costs_fs"] == costs and doc["worst_fs"] == regret(costs),
        "wrong costs or regret",
    )
    high = doc["leader"]
    need(set(doc["challenges"]) == set(METHODS) - {high}, "missing rival")
    for m in METHODS:
        percent(costs, m, doc["relative_pct"][m])
    quad = {s: {m: 4 * v for m, v in row.items()} for s, row in costs.items()}
    for rival, test in doc["challenges"].items():
        for shared in (False, True):
            record = test["shared"] if shared else test
            radius = record["radius_quarter_fs"]
            need(type(radius) is int and radius > 0, "wrong threshold units")
            need(compare(quad, high, rival, radius, shared), "upper certificate failed")
            need(
                not compare(quad, high, rival, radius - 1, shared),
                "lower certificate failed",
            )
            if shared:
                j = record["comparator"]
                need(
                    j in METHODS
                    and j != high
                    and via_method(quad, high, rival, j, radius),
                    "wrong comparator",
                )
                stress = record["bias_quarter_fs"]
                need(set(stress) == set(METHODS), "missing offset")
                changed = {
                    s: {m: v + stress[m] for m, v in row.items()}
                    for s, row in quad.items()
                }
            else:
                bounds = record["all_bounds_quarter_fs"]
                need(
                    set(bounds) == set(quad)
                    and record["active"] in bounds
                    and bounds[record["active"]] == radius,
                    "wrong active row",
                )
                for s, v in bounds.items():
                    need(
                        type(v) is int
                        and v >= radius
                        and via_row(quad, s, high, rival, v)
                        and not via_row(quad, s, high, rival, v - 1),
                        "wrong row threshold",
                    )
                changed = record["table_quarter_fs"]
            need(set(changed) == set(quad), "different scenarios")
            for s, row in changed.items():
                need(
                    set(row) == set(METHODS)
                    and all(
                        type(row[m]) is int and abs(row[m] - quad[s][m]) <= radius
                        for m in METHODS
                    ),
                    "outside box",
                )
            score = regret(changed)
            if shared:
                need(
                    max(z[high] - z[record["comparator"]] for z in changed.values())
                    == score[high],
                    "inactive comparator",
                )
            else:
                need(
                    pairs(changed[record["active"]], high, rival)[0] == score[high],
                    "inactive row",
                )
            need(
                score == record["loss_quarter_fs"] and score[high] == score[rival],
                "witness is not a tie",
            )
    limits = {m: q["radius_quarter_fs"] for m, q in doc["challenges"].items()}
    need(
        min(limits.values()) == doc["first_tie_quarter_fs"]
        and sorted(k for k, v in limits.items() if v == min(limits.values()))
        == doc["closest"],
        "wrong first challenger",
    )
    menus(quad, doc["menus"])


def main():
    package, costs = read()
    verify(costs, package["full"])
    for c in ("ff", "tt", "ss"):
        verify(
            {k: v for k, v in costs.items() if k.endswith("/" + c)},
            package["per_corner"][c],
        )
    print(
        "Checked 384 endpoint periods, 60 shortlists, 24 tie thresholds and all 24 witnesses. HOLD"
    )


if __name__ == "__main__":
    main()
