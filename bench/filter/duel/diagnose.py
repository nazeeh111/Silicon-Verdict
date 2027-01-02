"""Explain a forecast contradiction while allowing any common reading gain."""

from fractions import Fraction as Q
from itertools import combinations

from . import check, solver
from .data import ONE, require, validate


def analyze(p, values, ppm):
    """Smallest inconsistent subset and tight factor, no post hoc certification."""
    validate(p)
    labels = p["names"]
    require(type(ppm) is int and 0 <= ppm <= ONE, "declared error in ppm")
    require(
        type(values) is dict and values and set(values) <= set(labels),
        "named readings required",
    )
    require(
        all(type(t) in (str, int) and Q(t) > 0 for t in values.values()),
        "need positive exact readings",
    )
    y = {i: Q(values[k]) for i, k in enumerate(labels) if k in values}
    parts = solver.Solver(p).parts
    cells = list(check.stripes(p))
    cap = 1 + Q(ppm, ONE)

    def feasible(ids, r, strict=False):
        # Eliminate the conversion gain: max C_i/y_i <= f min C_i/y_i.
        # Strict self-edges also detect a spurious lower bound below 1.
        edges = [(i, j, r * y[i] / y[j], strict) for i in ids for j in ids]
        return check.exists(len(labels), edges, cells)

    def gap(ids):
        best = None
        for left, right, (low, high) in parts:
            lower = [solver.scale(low[i], 1 / y[i]) for i in ids]
            upper = [solver.scale(high[i], 1 / y[i]) for i in ids]
            xs = {left, right}
            for curves in (lower, upper):
                xs.update(solver.breaks(curves, left, right))
            for x in xs:
                a = max(solver.value(t, x) for t in lower)
                b = min(solver.value(t, x) for t in upper)
                candidate = max(Q(1), a / b), a, x
                if best is None or candidate < best:
                    best = candidate
        price, gain, x = best
        require(
            feasible(ids, price) and not feasible(ids, price, True), "incorrect minimum"
        )
        return price, gain, x

    price, gain, x = gap(tuple(y))
    sets = []
    require(feasible(tuple(y), cap) == (price <= cap), "declared test")
    if price > cap:
        for k in range(2, len(y) + 1):
            sets = [
                [labels[i] for i in group]
                for group in combinations(y, k)
                if not feasible(group, cap)
            ]
            if sets:
                break
        require(sets, "missing conflict")
    return {
        "result": "HOLD" if sets else "COMPATIBLE ONLY",
        "permitted_ppm": ppm,
        "minimum_factor": str(price),
        "first_compatible_ppm": int(-(-(price - 1) * ONE // 1)),
        "one_conversion_at_minimum": str(gain),
        "scale_at_minimum": None if p.get("coupling") == "separate" else str(x),
        "smallest_conflicts": sets,
        "certified_choice": None,
    }
