"""Separate the number of wires that can be reached from the number read."""

from dataclasses import dataclass
from fractions import Fraction as F
from itertools import combinations


@dataclass(frozen=True)
class Contingency:
    pool: tuple
    limit: F
    plans: dict


def responding(family, unavailable):
    """All viable smallest sets after known exclusions."""
    return {s: v for s, v in family.items() if unavailable.isdisjoint(s) and v > 0}


def intersection(family):
    if not family:
        return ()
    return tuple(sorted(set.intersection(*(set(s) for s in family))))


def recover(family, error=F(0)):
    """Smallest access pool for one known outage and exactly k surviving readings.

    The set family must include *all* successful choices of the minimum size
    together with their exact thresholds. Extra wires outside its union can
    never help a minimum-size selection. This short enumeration is intended
    for the small nonmandatory families in the checked archive.
    """
    if error < 0:
        raise ValueError("negative allowance")
    eligible = {s: v for s, v in family.items() if v > error}
    if not eligible or intersection(eligible):
        return None
    k = len(next(iter(eligible)))
    universe = sorted({x for s in eligible for x in s})
    for size in range(k + 1, len(universe) + 1):
        working = []
        for pool in combinations(universe, size):
            inside = {s: v for s, v in eligible.items() if set(s) <= set(pool)}
            if not inside or intersection(inside):
                continue
            plans = {
                lost: min(
                    (s for s in inside if lost not in s), key=lambda s: (-inside[s], s)
                )
                for lost in pool
            }
            value = min(inside[s] for s in plans.values())
            working.append(Contingency(pool, value, plans))
        if working:
            return min(working, key=lambda plan: (-plan.limit, plan.pool))
    raise ArithmeticError("full eligible union should work")


def ledger():
    """Independently derive the standby pools and losses from the exact optima."""
    from ..audit import must
    from . import cli, replay

    verified = replay.replay()
    result = {}
    for case, name in cli.CASES.items():
        small, large = verified[name]
        fixed = large.winners[0]
        surviving = {
            k: small.tested.get(tuple(v for v in fixed if v != k), F(0)) for k in fixed
        }
        plan = recover(small.tested)
        result[case] = {
            "common": list(intersection(small.tested)),
            "survivors": sum(v > 0 for v in surviving.values()),
            "lost": {k: replay.fixed(v) for k, v in surviving.items()},
            "pool": list(plan.pool) if plan else [],
            "worst_ff": replay.fixed(plan.limit if plan else F(0)),
        }
        must(
            not plan or len(plan.pool) > large.count,
            "an extra wire can cover one failure",
        )
        if plan:
            must(not recover(small.tested, plan.limit), "higher standby tolerance")
            for missing, retained in plan.plans.items():
                family = responding(small.tested, {missing})
                must(
                    retained in family and family[retained] >= plan.limit,
                    "contingency plan",
                )
    return result
