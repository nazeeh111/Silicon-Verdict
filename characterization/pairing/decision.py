"""Exact regret decisions from all one-coordinate deletions of a binary table.

Work in counts, never estimated probabilities. The unit of loss is the caller's
unit of cost per trial. No independence assumption is made about the input bits.
"""

import json
import re
from dataclasses import dataclass
from fractions import Fraction as F
from itertools import product


def require(flag, message):
    if not flag:
        raise ValueError(message)


def number(value):
    if type(value) is int:
        return F(value)
    if isinstance(value, F):
        return value
    require(
        type(value) is str and re.fullmatch(r"-?\d+(?:\.\d+|/[1-9]\d*)?", value),
        "Use exact integers or decimal or fraction strings",
    )
    return F(value)


def count(x):
    require(type(x) is int and x >= 0, "A count must be a nonnegative integer")
    return x


def cells(n):
    require(type(n) is int and 2 <= n <= 12, "Supply 2 through 12 binary columns")
    return tuple("".join(t) for t in product("01", repeat=n))


def sign(key):
    return 1 - 2 * (key.count("1") % 2)


def margins(table):
    """Include every wildcard exactly once, including counts of zero."""
    require(type(table) is dict and len(table) >= 4, "Missing table")
    keys = cells((len(table) - 1).bit_length())
    require(set(table) == set(keys), "Missing or extra cell")
    out = {}
    for s in keys:
        value = count(table[s])
        for j in range(len(s)):
            k = s[:j] + "*" + s[j + 1 :]
            out[k] = out.get(k, 0) + value
    return dict(sorted(out.items()))


@dataclass(frozen=True)
class Family:
    base: dict
    low: int
    high: int
    size: int

    def table(self, q):
        require(type(q) is int and self.low <= q <= self.high, "Infeasible count")
        return {k: v + sign(k) * q for k, v in self.base.items()}

    def meter(self, names):
        require(
            type(names) in (list, tuple)
            and all(type(s) is str for s in names)
            and len(set(names)) == len(names)
            and set(names).issubset(self.base),
            "Expected distinct, known counter events",
        )
        return sum(self.base[k] for k in names), sum(sign(k) for k in names)


def complete(given):
    require(
        type(given) is dict and given and all(type(k) is str for k in given),
        "Expected wildcard counts",
    )
    keys = cells(len(next(iter(given))))
    require(len(given) == len(keys) * len(keys[0]) // 2, "Wrong margin inventory")
    base = {keys[0]: 0}
    for s in keys[1:]:
        # Every earlier neighbour gives the same intercept. This also checks all
        # redundant equations and includes zero counts.
        for i, bit in enumerate(s):
            if bit == "1":
                edge = s[:i] + "*" + s[i + 1 :]
                require(edge in given, "Missing " + edge)
                value = count(given[edge]) - base[s[:i] + "0" + s[i + 1 :]]
                require(
                    base.setdefault(s, value) == value, "Inconsistent margin " + edge
                )
    low = max(-b for k, b in base.items() if sign(k) == 1)
    high = min(b for k, b in base.items() if sign(k) == -1)
    require(
        low <= high and sum(base.values()) > 0, "No nonempty workload has those margins"
    )
    return Family(base, low, high, sum(base.values()))


def unsafe(lo, hi, c, m):
    """Integer interval where c + m*q > 0. Return None for the empty set."""
    if m > 0:
        lo = max(lo, (-c) // m + 1)
    elif m < 0:
        hi = min(hi, -((-c) // (-m)) - 1)
    elif c <= 0:
        return None
    return (lo, hi) if lo <= hi else None


def difference(cost, family):
    require(
        type(cost) is dict and cost.keys() == family.base.keys(),
        "Expected every cost cell",
    )
    low = {}
    high = {}
    for key, v in cost.items():
        if type(v) in (tuple, list):
            require(len(v) == 2, "Expected a lower and upper cost")
            a, b = map(number, v)
        else:
            a = b = number(v)
        require(a <= b, "Reversed bounds on " + key)
        low[key], high[key] = a, b

    def line(vals):
        return (
            sum(family.base[s] * v for s, v in vals.items()) / family.size,
            sum(sign(s) * v for s, v in vals.items()) / family.size,
        )

    return line(low), line(high)


def interval(family, reading):
    if reading is None:
        return family.low, family.high
    require(
        type(reading) is dict and set(reading) == {"events", "count", "error"},
        "Expected events, count and error in reading",
    )
    r = count(reading["count"])
    e = count(reading["error"])
    c, m = family.meter(reading["events"])
    if m < 0:
        r, c, m = -r, -c, -m
    a, b = family.low, family.high
    if m:
        a = max(a, -((c - r + e) // m))
        b = min(b, (r + e - c) // m)
    require(
        a <= b and (m or abs(c - r) <= e), "Reading incompatible with input summaries"
    )
    return a, b


def cheapest(family, a, b, needed):
    """Minimize worst-case increments among binary event counters."""
    choices = []
    for slope, q in ((1, b), (-1, a)):
        table = family.table(q)
        ranked = sorted((w, s) for s, w in table.items() if sign(s) == slope)
        chosen = ranked[:needed]
        choices.append((sum(w for w, _ in chosen), sorted(s for _, s in chosen)))
    increments, keys = min(choices)
    return {"events": keys, "worst_increments": increments}


def assess(given, cost, limit=0, error=0, reading=None):
    """The cost difference is left minus right, so larger favors right."""
    f = complete(given)
    a, b = interval(f, reading)
    cap = number(limit)
    require(cap >= 0, "Negative regret budget")
    noise = count(error)
    (l0, l1), (u0, u1) = difference(cost, f)
    lo, qlo = min((l0 + l1 * q, q) for q in (a, b))
    hi, qhi = max((u0 + u1 * q, q) for q in (a, b))
    regret = {"left": max(F(0), hi), "right": max(F(0), -lo)}
    safe = [key for key, v in regret.items() if v <= cap]
    left_bad = unsafe(a, b, u0 - cap, u1)
    right_bad = unsafe(a, b, -l0 - cap, -l1)
    result = {
        "size": f.size,
        "all_zero_count": [a, b],
        "alternatives": b - a + 1,
        "mean_difference": [str(lo), str(hi)],
        "witnesses": [f.table(qlo), f.table(qhi)],
        "regret": {k: str(v) for k, v in regret.items()},
        "budget": str(cap),
        "eligible": safe,
        "conditional_on_supplied_costs": True,
    }
    if safe:
        return dict(result, status="decisive")
    i, j = left_bad, right_bad
    if max(i[0], j[0]) <= min(i[1], j[1]):
        return dict(
            result, status="cost_uncertainty", same_table=f.table(max(i[0], j[0]))
        )
    x, y = (i[1], j[0]) if i[1] < j[0] else (i[0], j[1])
    distance = abs(x - y)
    max_gain = len(f.base) // 2
    info = {
        "opposing_counts": [x, y],
        "max_count_error": (max_gain * distance - 1) // 2,
        "error": noise,
        "minimum_gain": 2 * noise // distance + 1,
    }
    if info["minimum_gain"] > max_gain:
        return dict(result, status="counter_too_noisy", counter=info)
    meter = cheapest(f, a, b, info["minimum_gain"])
    c, m = f.meter(meter["events"])
    info.update(meter, offset=c, slope=m, opposing_readings=[c + x * m, c + y * m])
    return dict(result, status="count", counter=info)


def unique(items):
    d = dict(items)
    require(len(items) == len(d), "Duplicate JSON key")
    return d


def evaluate(text):
    doc = json.loads(text, object_pairs_hook=unique)
    required = {"schema", "margins", "differences", "regret_budget", "counter_error"}
    require(
        type(doc) is dict
        and set(doc) in (required, required | {"reading"})
        and doc["schema"] == "sv-pair-risk-v1",
        "Unexpected decision fields",
    )
    return assess(
        doc["margins"],
        doc["differences"],
        doc["regret_budget"],
        doc["counter_error"],
        doc.get("reading"),
    )


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("request", type=Path)
    args = p.parse_args()
    try:
        print(json.dumps(evaluate(args.request.read_text()), indent=2, sort_keys=True))
    except (ValueError, OSError, ZeroDivisionError) as e:
        p.error(str(e))
