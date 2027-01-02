"""Optimal fixed access when the instrument retains actual positive readings.

An acquired option gives y with C <= y <= f*C. Scores remain fixed. The
exact bound is stored squared, so a square-root boundary never uses float.
"""

from fractions import Fraction as Q
from itertools import combinations
from math import isqrt

from .data import ONE, digest, require, validate


def box(p):
    validate(p)
    n = len(p["names"])
    require(
        p.get("coupling") == "separate" and p.get("ranked", n) == n,
        "meter needs independent scale ranges for all ranked rows",
    )
    a = Q(p["shared_ppm"], ONE)
    b = Q(p["local_ppm"], ONE)
    return tuple(
        [max(k + m * x for k, m in row) for row in p["lines"]]
        for x in ((1 - a) * (1 - b), (1 + a) * (1 + b))
    )


def factor(w):
    require(type(w) is int and 0 <= w <= ONE, "reading uncertainty in ppm")
    return 1 + Q(w, ONE)


def worst(l, u, mask, f):
    # The two smallest posterior lower endpoints suffice to describe
    # all rival choices in the adversary's optimality condition.
    best = Q(1)
    for i, low in enumerate(l):
        other = min(v for k, v in enumerate(u) if i != k)
        for j, next_low in enumerate(l):
            if j == i:
                continue
            caps = [(other / low) ** 2, (u[i] / next_low) ** 2]
            if i in mask:
                caps.append(f * other / next_low)
            if j in mask:
                caps.append(f * u[i] / low)
            if i in mask and j in mask:
                caps.append(f * f)
            best = max(best, min(caps))
    return best


def panels(p):
    # One test grants the two endpoints, with no extra data on reuse.
    states = {frozenset(): (0, ())}
    for t, (i, j, *_, cost) in enumerate(p["tests"]):
        for mask, (spent, ids) in list(states.items()):
            if spent + cost <= p["budget"]:
                m = mask | {i, j}
                v = spent + cost, (*ids, t)
                if m not in states or v < states[m]:
                    states[m] = v
    return states


def ceiling(squared):
    # ceil(1e6*(sqrt(squared)-1))
    k = isqrt(squared.numerator * ONE**2 // squared.denominator)
    return k - ONE + int(Q(k * k, ONE**2) < squared)


def plan(p, w, lost=0):
    require(
        type(lost) is int and 0 <= lost <= len(p["names"]), "invalid channel losses"
    )
    l, u = box(p)
    f = factor(w)
    cache = {}

    def loss(m):
        masks = [
            m.difference(drop) for drop in combinations(sorted(m), min(len(m), lost))
        ]
        for kept in masks:
            if kept not in cache:
                cache[kept] = worst(l, u, kept, f)
        return max(cache[kept] for kept in masks)

    score, cost, _, ids, mask = min(
        (loss(m), c, len(m), v, sorted(m)) for m, (c, v) in panels(p).items()
    )
    return {
        "format": "readings-1",
        "input": digest(p),
        "ppm": w,
        "lost": lost,
        "square": str(score),
        "upper_ppm": ceiling(score),
        "tests": list(ids),
        "read": mask,
        "cost": cost,
    }


def choose(p, doc, values, ppm, lost):
    from .read_meter import verify

    verify(p, doc, ppm, lost)
    l, u = box(p)
    f = factor(doc["ppm"])
    require(
        type(values) is dict
        and set(values) <= {p["names"][i] for i in doc["read"]}
        and len(doc["read"]) - len(values) <= doc["lost"],
        "unexpected reading or missing channels beyond the allowance",
    )
    for i in doc["read"]:
        name = p["names"][i]
        if name not in values:
            continue
        require(type(values[name]) in (str, int), "exact decimal or fraction required")
        y = Q(values[name])
        l[i], u[i] = max(l[i], y / f), min(u[i], y)
        require(l[i] <= u[i], "reading contradicts the model")
    r, i = min(
        (max(Q(1), v / min(a for j, a in enumerate(l) if j != idx)), idx)
        for idx, v in enumerate(u)
    )
    require(r * r <= Q(doc["square"]), "posterior violates plan")
    return {
        "choice": p["names"][i],
        "conditional_ratio": str(r),
        "upper_ppm": ceiling(r * r),
    }
