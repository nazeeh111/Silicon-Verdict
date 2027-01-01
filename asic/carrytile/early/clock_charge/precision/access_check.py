"""Verify access plans using bounds per outage and a shared set of zero points."""

from functools import lru_cache
from itertools import combinations

from ..audit import must
from . import panel
from .extremal import access_cap


def inventory(data, k, capacity):
    n = len(data.rows)
    must(type(k) is int and 0 <= k <= n, "invalid reading budget")
    must(type(capacity) is int and 1 <= capacity <= n, "invalid access budget")
    return panel.STAMP | {
        "schema": "sv-wire-access-proof-v1",
        "panel_sha256": data.digest,
        "budget": k,
        "capacity": capacity,
    }


def blocked(n, k, p, masks):
    """Every permitted pool has at least one outage with no strictly better response.

    Mark unavailable wires quiet in every mask. Any selection then tests
    only its available part, of size at most k. The independent inclusion
    and exclusion checker handles all such selections.
    """
    full = (1 << n) - 1

    @lru_cache(maxsize=65536)
    def defeated(usable):
        return panel.covered(n, k, [m | (full ^ usable) for m in masks])

    # If all n fail after losing j, every smaller pool fails too. A
    # pool omitting j has no response even before an outage.
    if any(defeated(full ^ (1 << j)) for j in range(n)):
        return True
    if p == n or (k and p >= access_cap(k)):
        # The generator may compress a full-pool plan using the access
        # theorem. Demand the upper proof against all n wires in this case.
        return False
    for group in combinations(range(n), p):
        pool = sum(1 << i for i in group)
        if not any(defeated(pool ^ (1 << lost)) for lost in group):
            return False
    return True


def verify(data, k, capacity, record):
    header = inventory(data, k, capacity)
    must(
        type(record) is dict
        and record.keys()
        == header.keys() | {"pool", "responses", "limit_ff", "zero_points"},
        "access fields",
    )
    must(
        all(
            type(record[key]) is type(value) and record[key] == value
            for key, value in header.items()
        ),
        "access identity",
    )
    names = record["pool"]
    plans = record["responses"]
    points = record["zero_points"]
    must(
        type(names) is list
        and all(type(x) is str for x in names)
        and names == sorted(set(names))
        and len(names) <= capacity
        and set(names) <= set(data.names),
        "invalid access pool",
    )
    must(
        type(plans) is dict and set(names) == plans.keys() and type(points) is list,
        "outage inventory",
    )
    if record["limit_ff"] is None:
        must(
            abs(data.center) > sum(map(abs, data.target)) and not points and not names,
            "unbounded access claim",
        )
        return None
    radius = panel.exact(record["limit_ff"])
    must(radius >= 0 and bool(names) == bool(radius), "access limit")
    if radius:
        bounds = []
        for lost, answer in plans.items():
            must(
                type(answer) is dict
                and answer.keys() == {"selection", "multipliers", "bound_ff"},
                "response fields",
            )
            group = answer["selection"]
            must(
                type(group) is list
                and all(type(x) is str for x in group)
                and group == sorted(set(group))
                and len(group) <= k
                and set(group) <= set(names) - {lost},
                "infeasible response",
            )
            bound = panel.exact(answer["bound_ff"])
            must(bound >= radius, "response below claimed limit")
            panel.lower(
                data,
                [data.names.index(name) for name in group],
                bound,
                panel.vector(answer["multipliers"], len(group)),
            )
            bounds.append(bound)
        must(min(bounds) == radius, "incorrect worst response")
    quiet = []
    for point in points:
        ratios = panel.readings(data, panel.vector(point, len(data.target)))
        quiet.append(sum(1 << i for i, v in enumerate(ratios) if v <= radius))
    must(
        blocked(len(data.rows), k, capacity, quiet),
        "an improving access plan was not excluded",
    )
    return radius
