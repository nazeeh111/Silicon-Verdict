"""Retrospective test of how encoding can change the test target itself."""

from fractions import Fraction

from manufacturing.records import require

from . import forecast as f


def target(table, c, k):
    return max((table[c, j, c ^ int(j < k)], j) for j in range(min(k + 1, 32)))


def resolve(pair, c, k, w, word):
    """Return the next setting and actual visibility for both possible preloads."""
    result = []
    for u, (_, j) in enumerate(pair):
        before = c ^ int(j < k)
        q = (word >> j) & 1
        needs = q != before
        encoded = q ^ (u if j < w else 0)
        want = int(needs and j < w)
        result.append((want, encoded == before))
    return tuple(result)


def profile(lanes, c, k, w):
    """Exact conditional counts over just the Q coordinates used by either query."""
    selected = sorted({j for pair in lanes for _, j in pair})
    require(len(selected) <= 8, "too many bit positions")
    counts = dict.fromkeys(
        (
            "planned",
            "one_step",
            "consistent",
            "unique",
            "multiple",
            "consistent_visible",
            "best",
            "avoidable",
            "cycle",
            "moved",
            "order_reversed",
        ),
        0,
    )
    witness = {}
    for assignment in range(1 << len(selected)):
        q = sum(1 << bit for i, bit in enumerate(selected) if assignment >> i & 1)
        states = [resolve(pair, c, k, w, q) for pair in lanes]
        # What the single-view calculation would promise with the primary targets.
        planned = all(
            j < w or (q >> j) & 1 == (c ^ int(j < k))
            for pair in lanes
            for _, j in pair[:1]
        )
        fixed = [
            [u for u, (next_u, _) in enumerate(row) if next_u == u] for row in states
        ]
        chosen = [r[0][0] for r in states]
        actual = all(row[u][1] for row, u in zip(states, chosen, strict=True))
        held = all(
            any(row[u][1] for u in choices)
            for row, choices in zip(states, fixed, strict=True)
        )
        any_visible = all(any(ok for _, ok in row) for row in states)
        unique = all(len(items) == 1 for items in fixed)
        multiple = all(fixed) and not unique
        moved = any(p[0][1] != p[u][1] for p, u in zip(lanes, chosen, strict=True))
        reversal = False
        for i in range(0, len(lanes), 2):
            x, y = lanes[i : i + 2]
            reversal |= (x[0][0] - y[0][0]) * (
                x[chosen[i]][0] - y[chosen[i + 1]][0]
            ) < 0
        flags = {
            "planned": planned,
            "one_step": actual,
            "consistent": all(fixed),
            "unique": unique,
            "multiple": multiple,
            "consistent_visible": held,
            "best": any_visible,
            "avoidable": any_visible and not actual,
            "cycle": not all(fixed),
            "moved": moved,
            "order_reversed": reversal,
        }
        for key, flag in flags.items():
            if flag:
                counts[key] += 1
                if key not in witness and key in (
                    "cycle",
                    "multiple",
                    "avoidable",
                    "moved",
                    "order_reversed",
                ):
                    a = q ^ ((1 << k) - 1)
                    witness[key] = {
                        "a": f"{a:08x}",
                        "q": f"{q:08x}",
                        "c": c,
                        "k": k,
                        "targets": lanes,
                        "first": chosen,
                        "updates": states,
                        "fixed": fixed,
                    }
    n = 1 << len(selected)
    require(
        counts["consistent"] + counts["cycle"] == n
        and counts["unique"] + counts["multiple"] == counts["consistent"]
        and counts["best"] == counts["one_step"] + counts["avoidable"]
        and counts["consistent_visible"] <= min(counts["best"], counts["consistent"]),
        "consistency identities",
    )
    return {key: Fraction(v, n) for key, v in counts.items()}, witness


def evaluate(lanes, w):
    require(len(lanes) in (2, 4), "paired lanes")
    totals = {}
    first = {}
    uniform = {}
    details = {}
    for c, k in f.CLASSES:
        pair = [[target(off, c, k), target(on, c, k)] for off, on in lanes]
        values, example = profile(pair, c, k, w)
        for name, v in values.items():
            totals[name] = totals.get(name, 0) + v * f.weight(k) / f.T
            uniform[name] = uniform.get(name, 0) + v / 66
        for key, case in example.items():
            first.setdefault(key, case)
        if any(x[0] != x[1] for x in pair):
            details[f"{c}/{k}"] = {
                "targets": pair,
                "counts": {k: str(v) for k, v in values.items()},
            }
    return {
        "uniform": {k: str(v) for k, v in totals.items()},
        "equal": {k: str(v) for k, v in uniform.items()},
        "example": first,
        "changed": details,
    }
