"""Adaptive minimax selection given six observed costs and a callable second view.

Each row's target is the larger of two positive costs. All integer times are in
femtoseconds. Eligibility of any unobserved designs must be established separately.
"""

from fractions import Fraction
from itertools import combinations


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def validate(left, order):
    require(
        len(left) >= 2 and set(order) == set(left) and len(order) == len(left),
        "permutation required",
    )
    require(
        all(type(v) is int and v > 0 for v in left.values()), "invalid observed cost"
    )


def frontier(left, seen):
    """Use only observed entries. An unseen second cost has no finite upper bound."""
    if not seen:
        return None
    rank = {k: i for i, k in enumerate(left)}
    winner = min(seen, key=lambda k: (seen[k], rank[k]))
    ceiling = seen[winner]
    lower = {k: seen.get(k, v) for k, v in left.items()}
    gap = min(v for k, v in lower.items() if k != winner) - ceiling
    return {
        "winner": winner,
        "upper_fs": ceiling,
        "lower_fs": min(lower.values()),
        "gap_fs": gap,
        "certified": gap >= 0,
        "robust_unique": gap > 50000,
    }


def visit(left, query, priority, limit):
    """Execute at most limit calls, never consulting an omitted second cost."""
    validate(left, priority)
    require(type(limit) is int and 0 <= limit <= len(left), "budget")
    if limit == 0:
        return {"choice": priority[0], "completed": [], "certificate": None}
    observed = {}
    for m in priority:
        if len(observed) == limit:
            break
        if observed and left[m] >= min(observed.values()):
            continue
        right = query(m)
        require(type(right) is int and right > 0, "invalid or missing second cost")
        observed[m] = max(left[m], right)
    proof = frontier(left, observed)
    return {
        "choice": proof["winner"],
        "completed": list(observed),
        "certificate": proof,
    }


def check(left, result, known):
    """Check one returned bound against exactly the available paired observations."""
    validate(left, list(left))
    active = result["completed"]
    require(
        list(known) == active and active and set(known) <= left.keys(),
        "wrong evidence set",
    )
    require(all(type(x) is int and x > 0 for x in known.values()), "bad second cost")
    costs = {k: max(left[k], v) for k, v in known.items()}
    descriptor = frontier(left, costs)
    require(
        result["certificate"] == descriptor
        and result["choice"] == descriptor["winner"],
        "forecast drift",
    )
    return Fraction(descriptor["upper_fs"], descriptor["lower_fs"]) - 1


def minimum(left, right):
    """Exhaust all nonempty subsets without using the stopping policy."""
    validate(left, list(right))
    validate(right, list(left))
    labels = list(left)
    values = {m: max(v, right[m]) for m, v in left.items()}
    optimum = min(values.values())
    forced = {m for m, v in left.items() if v < optimum}
    lower = max(1, len(forced))
    # A strict lower floor forces a query. The witness for the achieved
    # optimum can be among those queries, or can cost one additional call.
    exact = len(forced) + int(all(values[m] != optimum for m in forced))
    need = stable = None
    proofs = 0
    for n in range(1, len(labels) + 1):
        for subset in combinations(labels, n):
            incumbent = min(values[m] for m in subset)
            if any(v < incumbent and m not in subset for m, v in left.items()):
                continue
            require(incumbent == optimum, "invalid lower envelope")
            proofs += 1
            if need is None:
                need = n
            if (
                stable is None
                and sum(
                    (values[m] if m in subset else left[m]) <= incumbent + 50000
                    for m in labels
                )
                == 1
            ):
                stable = n
    require(need == exact and need >= lower, "minimum proof disagreement")
    if stable is not None:
        require(
            stable == sum(v <= optimum + 50000 for v in left.values()),
            "strict minimum disagreement",
        )
    require(
        (stable is not None) == (sorted(values.values())[1] - optimum > 50000),
        "robustness",
    )
    return {
        "lower_bound": lower,
        "minimum": need,
        "strict_minimum": stable,
        "proof_sets": proofs,
        "best_fs": optimum,
    }
