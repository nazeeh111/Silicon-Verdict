"""Find a common implementation or prove which extra counter is necessary.

A scenario is a complete cost model shared by every candidate. Costs may also be
intervals within one scenario. Decisions must cover every allowed scenario.
"""

import json
import math
from fractions import Fraction as F

from .decision import (
    cheapest,
    complete,
    count,
    difference,
    interval,
    number,
    require,
    unique,
)


def regret_lines(family, scenarios):
    require(type(scenarios) is dict and scenarios, "Supply a nonempty set of scenarios")
    names = None
    lines = {}
    for label, menu in scenarios.items():
        require(
            type(label) is str and label and type(menu) is dict and len(menu) >= 2,
            "Expected named scenarios with two or more circuits",
        )
        require(all(type(k) is str and k for k in menu), "Invalid candidate")
        if names is None:
            names = sorted(menu)
            lines = {name: {(F(0), F(0))} for name in names}
        require(sorted(menu) == names, "Same choices required in every scenario")
        bounds = {name: difference(costs, family) for name, costs in menu.items()}
        for name in names:
            u, v = bounds[name][1]
            for other in names:
                if name != other:
                    s, t = bounds[other][0]
                    lines[name].add((u - s, v - t))
    # A possible regret compares competitors within the same scenario. Taking a
    # global maximum of one and a global minimum of the other would be invalid.
    return {name: sorted(rows) for name, rows in lines.items()}


def limits(rows, a, b, cap):
    """Intersection of all affine regret constraints with integer [a,b]."""
    for base, slope in rows:
        if slope > 0:
            b = min(b, (cap - base) // slope)
        elif slope < 0:
            a = max(a, -((cap - base) // (-slope)))
        elif base > cap:
            return None
    return (a, b) if a <= b else None


def clash(a, b, allowed):
    """A closest pair of feasible counts with no common acceptable action.

    To cover [i,j] a single interval must start by i and reach j. Its furthest
    possible end changes only at a left endpoint. The distance to the first
    uncovered j therefore attains a minimum just before such an endpoint or at b.
    """
    spans = [v for v in allowed.values() if v is not None]
    # Also include the start of each possible uncovered run so tied zero
    # distances return the earliest witness, even for an empty menu of spans.
    probes = (
        {a, b} | {x - 1 for x, y in spans if x > a} | {y + 1 for x, y in spans if y < b}
    )
    pairs = []
    for i in sorted(probes):
        last = max((y for x, y in spans if x <= i), default=a - 1)
        j = max(i, last + 1)
        if j <= b:
            pairs.append((j - i, i, j))
    return min(pairs) if pairs else None


def coverage(lines, a, b, cap):
    return {name: limits(rows, a, b, cap) for name, rows in lines.items()}


def worst(lines, a, b):
    return {
        k: max(c + m * q for c, m in rows for q in (a, b)) for k, rows in lines.items()
    }


def risk(lines, a, b, diameter):
    """Best guaranteed regret with any compatible q interval of this diameter.

    Every positive candidate threshold is an integer multiple of 1/scale.
    Bisection needs only the bit length of the scaled costs, never one step
    per possible count. A diameter of zero means the exact workload is known.
    """
    scale = math.lcm(
        *(x.denominator for rows in lines.values() for pair in rows for x in pair)
    )
    left = -1
    right = int(min(worst(lines, a, b).values()) * scale)
    while right > left + 1:
        mid = (left + right) // 2
        pair = clash(a, b, coverage(lines, a, b, F(mid, scale)))
        if pair is None or pair[0] > diameter:
            right = mid
        else:
            left = mid
    return F(right, scale)


def advise(given, scenarios, budget, counter_error, reading=None):
    f = complete(given)
    a, b = interval(f, reading)
    error = count(counter_error)
    cap = number(budget)
    require(cap >= 0, "Regret budget must be nonnegative")
    lines = regret_lines(f, scenarios)
    allowed = coverage(lines, a, b, cap)
    current = worst(lines, a, b)
    pair = clash(a, b, allowed)
    max_gain = len(f.base) // 2
    floor = risk(lines, a, b, 0)
    optimal = risk(lines, a, b, 2 * error // max_gain)
    best = min(current.values())
    eligible = [k for k, v in current.items() if v <= cap]
    result = {
        "schema": "sv-menu-advice-1",
        "conditional_on_supplied_costs": True,
        "trials": f.size,
        "all_zero_count": [a, b],
        "possibilities": b - a + 1,
        "regret_budget": str(cap),
        "eligible": eligible,
        "minimax_now": [k for k, v in current.items() if v == best],
        "worst_loss": {k: str(v) for k, v in current.items()},
        "acceptable_counts": allowed,
        "best_guarantee": {
            "now": str(best),
            "one_counter": str(optimal),
            "exact_table": str(floor),
        },
    }
    if pair is None:
        require(eligible, "Expected a common choice")
        return dict(result, status="decisive")
    d, i, j = pair
    result["witness_counts"] = [i, j]
    result["witness_tables"] = [f.table(i), f.table(j)]
    if not d:
        return dict(result, status="cost_uncertainty")
    need = 2 * error // d + 1
    report = {
        "count_error": error,
        "needed_gain": need,
        "max_count_error": (max_gain * d - 1) // 2,
        "separation": d,
    }
    if need > max_gain:
        return dict(result, status="counter_too_noisy", counter=report)
    meter = cheapest(f, a, b, need)
    c, m = f.meter(meter["events"])
    achieved = risk(lines, a, b, 2 * error // abs(m))
    require(optimal <= achieved <= cap, "Selected counter missed the regret budget")
    report.update(
        meter,
        offset=c,
        slope=m,
        opposing_readings=[c + m * i, c + m * j],
        guarantee=str(achieved),
    )
    return dict(result, status="count", counter=report)


def evaluate(text):
    doc = json.loads(text, object_pairs_hook=unique)
    fields = {"schema", "margins", "scenarios", "regret_budget", "counter_error"}
    require(
        type(doc) is dict
        and set(doc) in (fields, fields | {"reading"})
        and doc["schema"] == "sv-menu-v1",
        "Unexpected menu request",
    )
    return advise(
        doc["margins"],
        doc["scenarios"],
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
    except (ValueError, OSError) as e:
        p.error(str(e))
