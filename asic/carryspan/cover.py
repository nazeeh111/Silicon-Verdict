"""Minimum operand counts for the *signed endpoint* constraints.

This optimizer only reads path directions. An acceptance experiment must
separately test the internal pins for each selected operand and layout.
"""

from itertools import combinations

from manufacturing.comparison import CORNERS
from manufacturing.records import require

from . import stage

WORD = 2**32
SIGNS = {"rise": 0, "fall": 1}


def clause(bit, initial, end):
    require(type(bit) is int and 0 <= bit < 32, "wrong bit")
    require(all(type(s) is int and s in (0, 1) for s in (initial, end)), "wrong level")
    return bit + 1, (1 << bit) - 1 + ((initial ^ end) << bit)


def accepts(req, word):
    width, value = req
    return word % (1 << width) == value


def envelope(all_rows):
    """Return disjoint maximal-length requirements, shortest first."""
    unique = sorted(set(all_rows))
    require(
        unique
        and all(
            type(n) is int and 1 <= n <= 32 and type(v) is int and 0 <= v < 2**n
            for n, v in unique
        ),
        "bad class",
    )
    result = [
        p for p in unique if not any(q[0] > p[0] and accepts(p, q[1]) for q in unique)
    ]
    require(
        all(not accepts(a, b[1]) for a, b in combinations(result, 2)),
        "intersecting lower bound",
    )
    require(
        all(any(accepts(p, q[1]) for q in result) for p in unique),
        "uncovered input class",
    )
    return result


def matrix(lanes, private):
    require(lanes and all(lane for lane in lanes), "no data")
    if private:
        rows = [envelope(signal) for signal in lanes]
        size = max(map(len, rows))
        trials = [
            [lane[j if j < len(lane) else 0][1] for lane in rows] for j in range(size)
        ]
    else:
        rows = [envelope(p for signal in lanes for p in signal)]
        trials = [[q] * len(lanes) for _, q in rows[0]]
    for j, signal in enumerate(lanes):
        require(
            all(any(accepts(p, row[j]) for row in trials) for p in signal),
            "missing trial",
        )
    return {"disjoint": rows, "count": len(trials), "q": trials}


def signed(table, carry):
    rows = []
    for j, (a, b) in enumerate(
        zip(*[table[v] for v in ("arithmetic", "bypass")], strict=True)
    ):
        require(
            a["end"] == b["end"] == j and int(b["end_direction"]) == carry,
            "terminal assignment",
        )
        rows.append(clause(j % 32, carry, int(a["end_direction"])))
    return rows


def panels(cases):
    ordinary = stage.stimuli()
    require(len(ordinary) == 104, "wrong panel")
    out = {}
    for label, values in {
        "reference": ordinary[:32],
        "prior": ordinary[:68],
        "extended": ordinary,
    }.items():
        words = {a ^ q for a, q in values}
        out[label] = {
            "trials": len(values),
            "missing": {
                c: [
                    j
                    for j, t in enumerate(cols)
                    if not any(accepts(t, w) for w in words)
                ]
                for c, cols in cases.items()
            },
        }
    return out


def plan(paths, lanes, sign):
    carry = SIGNS[sign]
    width = lanes * 32
    classes = {}
    for corner in CORNERS:
        inputs = {v: paths[corner][v][sign][:width] for v in ("arithmetic", "bypass")}
        rules = signed(inputs, carry)
        require(len(rules) == width, "incomplete path population")
        classes[corner] = rules
    grouped = [
        [
            rule
            for conditions in classes.values()
            for rule in conditions[j * 32 : (j + 1) * 32]
        ]
        for j in range(lanes)
    ]
    broadcast = matrix(grouped, False)
    private = matrix(grouped, True)
    return {
        "a": 0,
        "initial_carry": carry,
        "settings": [15, 143],
        "classes": classes,
        "broadcast": broadcast,
        "private": private,
        "high_masks": {
            c: sorted({v for n, v in items if n == 32}) for c, items in classes.items()
        },
        "panels": panels(classes),
    }


def describe(mode, sign, item):
    b, p = item["broadcast"]["count"], item["private"]["count"]
    missed = {
        label: sum(map(len, data["missing"].values()))
        for label, data in item["panels"].items()
    }
    print(mode, sign, "broadcast", b, "private", p, "missed", missed, flush=True)
    return {
        "broadcast": b,
        "private": p,
        "missed": missed,
        "two_masks": [k for k, v in item["high_masks"].items() if len(v) == 2],
    }
