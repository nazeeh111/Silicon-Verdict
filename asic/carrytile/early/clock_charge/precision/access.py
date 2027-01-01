"""Choose access before one known outage, then choose the surviving reads."""

from fractions import Fraction as F
from itertools import combinations

from ..audit import must
from . import access_check, panel
from .adversary import boundary
from .choose import hitter
from .extremal import access_cap


def shrink(groups, k):
    """Retain an inclusion-minimal family with empty intersection."""
    family = sorted(set(groups))
    if not k:
        return {}
    for group in tuple(reversed(family)):
        rest = [g for g in family if g != group]
        if rest and not set.intersection(*map(set, rest)):
            family = rest
    use = sorted(set.union(*map(set, family)))
    must(len(use) <= access_cap(k), "access bound")
    return {i: next(g for g in family if i not in g) for i in use}


def proposal(n, k, capacity, cuts):
    """Seek a plan that defeats every known point after every single loss."""
    full = range(n)
    # When the access theorem applies we can search the full pool and
    # compress any positive result. Otherwise search actual pool choices.
    reduce = bool(k and capacity >= access_cap(k))
    if not k:
        return {0: ()} if not cuts else None
    for group in [tuple(full)] if reduce else combinations(full, capacity):
        mask = sum(1 << j for j in group)
        answers = {}
        for lost in group:
            remaining = mask ^ (1 << lost)
            local = [cut & remaining for cut in cuts]
            order = [i for i in group if i != lost]
            plan = hitter(local, order, k)
            if plan is None:
                break
            answers[lost] = plan
        else:
            return shrink(answers.values(), k) if reduce else answers
    return None


def optimize(data, k, capacity):
    record = access_check.inventory(data, k, capacity) | {
        "limit_ff": None,
        "pool": [],
        "responses": {},
        "zero_points": [],
    }
    if abs(data.center) > sum(map(abs, data.target)):
        access_check.verify(data, k, capacity, record)
        return record

    # The same target-zero point can rule out responses to many outages.
    # Cache by the selected physical wires, not by their role in a plan.
    best = F(-1)
    cache = {}
    saved = {}
    while True:
        cuts = [
            sum(1 << i for i, v in enumerate(ratios) if v > best)
            for _, _, _, ratios in cache.values()
        ]
        draft = proposal(len(data.rows), k, capacity, cuts)
        if draft is None:
            break
        previous = len(cache)
        for group in draft.values():
            if group in cache:
                continue
            rows = [data.rows[i] for i in group]
            e, point, weights = boundary(data.center, data.target, rows)
            ratios = panel.readings(data, point)
            must(max((ratios[i] for i in group), default=0) == e, "response point")
            panel.lower(data, group, e, weights)
            cache[group] = (e, point, weights, ratios)
        low = min(cache[g][0] for g in draft.values())
        must(low > best or len(cache) > previous, "no access progress")
        if low > best:
            best = low
            saved = draft

    must(best >= 0, "empty access problem")
    record["limit_ff"] = str(best)
    if best:
        record["pool"] = [data.names[i] for i in sorted(saved)]
        for lost, group in saved.items():
            bound, _, weights, _ = cache[group]
            record["responses"][data.names[lost]] = {
                "selection": [data.names[i] for i in group],
                "bound_ff": str(bound),
                "multipliers": list(map(str, weights)),
            }

    maximal = {}
    for _, point, _, ratios in cache.values():
        mask = sum(1 << i for i, v in enumerate(ratios) if v <= best)
        if any(other & mask == mask for other in maximal):
            continue
        maximal = {q: x for q, x in maximal.items() if q & mask != q}
        maximal[mask] = point
    record["zero_points"] = [list(map(str, x)) for x in maximal.values()]
    access_check.verify(data, k, capacity, record)
    return record
