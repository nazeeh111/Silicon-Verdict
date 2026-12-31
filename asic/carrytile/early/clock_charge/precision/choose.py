"""Optimize a small observation panel by learning from zero-score witnesses."""

from fractions import Fraction as F
from functools import lru_cache

from ..audit import must
from .adversary import boundary
from .panel import STAMP, lower, readings, verify


def hitter(blockers, order, budget):
    """Every strictly better selection must reject every stored point."""
    cuts = []
    for mask in sorted(set(blockers), key=lambda v: (v.bit_count(), v)):
        if not any(c & mask == c for c in cuts):
            cuts.append(mask)

    @lru_cache(maxsize=65536)
    def find(pending, left):
        if not pending:
            return ()
        if not left or not pending[0]:
            return None
        # Pairwise disjoint cuts require distinct wires.
        union = 0
        need = 0
        for cut in pending:
            if not union & cut:
                union |= cut
                need += 1
                if need > left:
                    return None
        for i in order:
            bit = 1 << i
            if pending[0] & bit:
                found = find(tuple(c for c in pending if not c & bit), left - 1)
                if found is not None:
                    return (i, *found)
        return None

    found = find(tuple(cuts), budget)
    if found is None:
        return None
    extra = [i for i in order if i not in found]
    return tuple(sorted((*found, *extra[: budget - len(found)])))


def optimize(panel, budget):
    n = len(panel.rows)
    must(type(budget) is int and 0 <= budget <= n, "budget outside wire pool")
    record = STAMP | {
        "budget": budget,
        "panel_sha256": panel.digest,
        "limit_ff": None,
        "selection": [],
        "multipliers": [],
        "zero_points": [],
    }
    if abs(panel.center) > sum(map(abs, panel.target)):
        verify(panel, budget, record)
        return record

    def heuristic(i):
        return min(
            sum(
                abs(t - sign * a)
                for t, a in zip(panel.target, panel.rows[i], strict=True)
            )
            for sign in (-1, 1)
        )

    order = sorted(range(n), key=heuristic)
    trials = []
    best = F(-1)
    while True:
        cuts = [sum(1 << i for i, v in enumerate(z) if v > best) for _, z in trials]
        selection = hitter(cuts, order, budget)
        if selection is None:
            break
        group = [panel.rows[i] for i in selection]
        radius, x, weights = boundary(panel.center, panel.target, group)
        ratios = readings(panel, x)
        must(
            max((ratios[i] for i in selection), default=0) == radius, "candidate point"
        )
        lower(panel, selection, radius, weights)
        if radius > best:
            best = radius
            record.update(
                limit_ff=str(radius),
                selection=[panel.names[i] for i in selection],
                multipliers=list(map(str, weights)),
            )
        trials.append((x, ratios))
    # A point quiet on more wires also covers every subset of those wires.
    kept = {}
    for point, ratios in trials:
        mask = sum(1 << i for i, v in enumerate(ratios) if v <= best)
        if any(q & mask == mask for q in kept):
            continue
        kept = {q: x for q, x in kept.items() if q & mask != q}
        kept[mask] = point
    record["zero_points"] = [list(map(str, point)) for point in kept.values()]
    verify(panel, budget, record)
    return record
