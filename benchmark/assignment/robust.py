"""Exact results for finite costs with common additive uncertainty.

Values are integers in the native units of the input. Distinct cells may
move separately. The same perturbed table must explain both decisions.
"""

from fractions import Fraction as Q
from itertools import combinations


def require(test, reason):
    if not test:
        raise ValueError(reason)


def names(costs):
    require(isinstance(costs, dict) and len(costs) >= 2, "at least two conditions")
    methods = sorted(next(iter(costs.values())))
    require(
        len(methods) >= 2
        and all(type(k) is str and k for k in [*methods, *costs])
        and all(
            isinstance(row, dict) and sorted(row) == methods for row in costs.values()
        ),
        "rectangular table of named methods required",
    )
    require(
        all(type(x) is int and x >= 0 for row in costs.values() for x in row.values()),
        "nonnegative integer costs only",
    )
    return methods


def worst(table):
    """Maximum additive regret for each commitment at one table."""
    return {
        k: max(row[k] - min(row.values()) for row in table.values())
        for k in sorted(next(iter(table.values())))
    }


def shortlists(costs, size, radius=0):
    """Pay for a fixed set, then choose by exact realized cost among those offered."""
    methods = names(costs)
    require(type(size) is int and 1 <= size <= len(methods), "invalid shortlist size")
    require(type(radius) in (int, Q) and radius >= 0, "invalid uncertainty")
    result = {}
    for subset in combinations(methods, size):
        gap = max(
            (
                min(row[m] for m in subset) - row[j]
                for row in costs.values()
                for j in methods
                if j not in subset
            ),
            default=None,
        )
        # A competitor already on the list cannot give positive regret.
        result[subset] = 0 if gap is None else max(0, gap + 2 * radius)
    return result


def challenge(costs, leader, rival):
    """Least uniform radius at which the specified rival can draw level.

    On a witness condition for the leader's maximum, increase the leader
    and reduce all others. Outside this condition, decrease the rival and
    increase all others. See README.md for the matching necessity argument.
    """
    methods = names(costs)
    require(
        leader in methods and rival in methods and leader != rival,
        "distinct methods required",
    )
    thresholds = {}
    for condition, row in sorted(costs.items()):
        delta = row[leader] - min(row[k] for k in methods if k != leader)
        elsewhere = max(
            z[rival] - min(z.values()) for s, z in costs.items() if s != condition
        )
        thresholds[condition] = max(
            Q(0), Q(row[rival] - row[leader], 2), Q(elsewhere - delta, 4)
        )
    active = min(thresholds, key=thresholds.get)
    radius = thresholds[active]
    witness = {
        s: {
            m: v
            + radius
            * ((1 if m == leader else -1) if s == active else (-1 if m == rival else 1))
            for m, v in row.items()
        }
        for s, row in costs.items()
    }
    regret = worst(witness)
    require(regret[rival] <= regret[leader], "missing simultaneous counterexample")
    return radius, active, thresholds, witness


def shared(costs, leader, rival):
    """As challenge(), with a single additive offset per method across rows."""
    methods = names(costs)
    require(
        leader in methods and rival in methods and leader != rival,
        "distinct methods required",
    )

    def gap(u, v):
        return max(row[u] - row[v] for row in costs.values())

    choices = {}
    for j in methods:
        if j == leader:
            continue
        # With j fixed, these signs maximize the lead over every rival term
        # simultaneously, including coincident indices. A common row shift cancels.
        signs = {m: (-1 if m in (j, rival) else 1) for m in methods}
        threshold = Q(0)
        for k in methods:
            want = gap(rival, k) - gap(leader, j)
            slope = signs[leader] - signs[j] - signs[rival] + signs[k]
            require(slope > 0, "invalid direction")
            threshold = max(threshold, Q(want, slope))
        choices[j] = threshold, signs
    key = min(choices, key=lambda j: choices[j][0])
    radius, signs = choices[key]
    bias = {m: sign * radius for m, sign in signs.items()}
    changed = {s: {m: v + bias[m] for m, v in row.items()} for s, row in costs.items()}
    result = worst(changed)
    require(result[rival] <= result[leader], "bias fails to explain rival")
    return radius, key, bias, result


def stability(costs):
    """Unique minimax winner, first possible loss of its strict lead and witnesses."""
    methods = names(costs)
    scores = worst(costs)
    winners = [k for k in methods if scores[k] == min(scores.values())]
    require(len(winners) == 1, "no unique minimax commitment")
    leader = winners[0]
    challenges = {k: challenge(costs, leader, k) for k in methods if k != leader}
    radius = min(row[0] for row in challenges.values())
    return leader, radius, challenges
