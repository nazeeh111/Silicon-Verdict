"""Finite witnesses for a worst-case lower bound on timing-table queries.

A query returns one source's corner periods for one pin assignment.
Here the target is the vector of four exact sums of paired losses
with every task eligible. The positive times are synthetic integers.
This module uses only the frozen ballots, never the routed results.
"""

import json

from ...program import need, sha
from .place import BALLOTS
from .predict import PRED, RULES


def costs(table):
    # Compute the largest shortfall using the full set of competitors.
    return {
        s: max(
            x - y for other in table.values() for x, y in zip(vals, other, strict=True)
        )
        for s, vals in table.items()
    }


def example():
    two = {"A": [11, 10], "B": [10, 12]}
    three = {**two, "C": [7, 14]}
    pair = costs(two)
    full = costs(three)
    need(pair["A"] < pair["B"] and full["A"] > full["B"], "missing candidate example")
    return {"periods": three, "two_losses": pair, "three_losses": full}


def corner_order(timing):
    # Preserve fast < typical < slow, including every modified cell.
    return all(t[c + 4] < t[c] < t[c + 2] for c in range(2) for t in timing.values())


def lower_bound(choices):
    """One common input, then one indistinguishable alternative per query."""
    hidden = []
    checks = []
    for name, case in choices["cases"].items():
        vote = case["votes"]
        a = vote["mapped"]["chosen"]
        rule = next((k for k in RULES if vote[k]["chosen"] != a), None)
        if rule is None:
            continue
        b = vote[rule]["chosen"]
        # tt-L, tt-R, ss-L, ss-R, ff-L, ff-R in that order.
        table = {j: [11] * 6 for j in case["jobs"]}
        table[a] = [11, 11, 10, 10, 11, 11]
        table[b] = [10, 10, 11, 11, 10, 10]
        # Add one constant per column. All regrets are invariant.
        shift = [5, 5, 10, 10, 0, 0]
        table = {
            j: [t + x for t, x in zip(line, shift, strict=True)]
            for j, line in table.items()
        }
        need(corner_order(table), "corner order")
        base = costs(table)
        need(base[a] == base[b] == 1, "nominal gap")
        checks.append(name)
        for j in case["jobs"]:
            for side in (0, 1):
                c = (2 if j == b else 0) + side
                new = 12 if j in (a, b) else 8
                alternative = {k: list(t) for k, t in table.items()}
                alternative[j][c] = new + shift[c]
                need(corner_order(alternative), "corner order after change")
                result = costs(alternative)
                need(
                    result[a] - result[b] in (-1, 1)
                    and [
                        (u, i % 2)
                        for u in table
                        for i in range(6)
                        if alternative[u][i] != table[u][i]
                    ]
                    == [(j, side)],
                    "pivot",
                )
                hidden.append((j, side))
    need(
        sorted(checks) == choices["required"] and len(hidden) == len(set(hidden)),
        "completeness",
    )
    return len(hidden)


def verify():
    need(sha(PRED) == BALLOTS, "ballot digest")
    doc = json.loads(PRED.read_bytes())
    bound = lower_bound(doc)
    requested = 2 * sum(len(doc["cases"][k]["jobs"]) for k in doc["required"])
    need(bound == requested == 220, "upper and lower bounds differ")
    print(example())
    print("Synthetic witness for each of", bound, "source and pin queries.")
    return bound


if __name__ == "__main__":
    verify()
