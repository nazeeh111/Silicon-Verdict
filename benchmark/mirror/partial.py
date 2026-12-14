"""Sharp intervals for excess cost with a separate unbounded endpoint sentinel."""

from fractions import Fraction
from itertools import chain


def require(test, name):
    if not test:
        raise ValueError(name)


def interval(costs, first, second=None):
    """Return percentage-point extremes. None means unbounded in that direction.

    Costs are inclusive intervals of positive integer fs with None meaning
    no ceiling. If second is omitted the comparison is to the best label.
    """
    require(
        costs
        and None not in costs
        and first in costs
        and (second is None or second in costs),
        "unknown label",
    )
    for lo, hi in costs.values():
        require(
            type(lo) is int and lo > 0 and (hi is None or type(hi) is int and hi >= lo),
            "invalid endpoints",
        )
    if first == second:
        return Fraction(0), Fraction(0)
    ceilings = [hi for lo, hi in costs.values() if hi is not None]
    require(ceilings, "no finite anchor")
    top = min(ceilings)
    floors = sorted(set(chain([top], (lo for lo, _ in costs.values() if lo <= top))))
    lower, upper = [], []
    for w, (floor, _) in costs.items():
        for opt in floors:
            if opt < floor:
                continue
            a, b = (opt, opt) if first == w else costs[first]
            c, d = (opt, opt) if second is None or second == w else costs[second]
            lower.append(None if d is None else Fraction(100 * (max(a, opt) - d), opt))
            upper.append(None if b is None else Fraction(100 * (b - max(c, opt)), opt))
    require(lower and upper, "empty feasibility set")
    return (
        None if None in lower else min(lower),
        None if None in upper else max(upper),
    )


def aggregate(bounds):
    require(len(bounds) > 0, "no contrasts")
    return tuple(
        None if None in side else sum(side, Fraction(0)) / len(side)
        for side in zip(*bounds, strict=True)
    )
