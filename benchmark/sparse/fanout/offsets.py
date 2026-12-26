"""Smallest constant error per source that permits a common timing ranking."""

import argparse
import json
from itertools import pairwise

from .. import measure
from ..program import need, sha
from . import agreement as A

TABLE = A.TABLE.with_name("offsets.csv")
LEDGER = "0161349bcd5bd6be15f7bfdfac64805f84329d59953e336b56e87add1c4573bb"


def fit(values):
    """Exact in half-femtoseconds. Each circuit gets one offset shared by all contexts."""
    keys = sorted(values)
    vectors = [values[k] for k in keys]
    n = len(keys)
    need(
        n >= 1
        and len(vectors[0]) > 0
        and all(
            len(a) == len(vectors[0]) and all(type(v) is int and v > 0 for v in a)
            for a in vectors
        ),
        "incomplete panel",
    )
    ids = range(n)
    gap = [
        [max(x - y for x, y in zip(a, b, strict=True)) for b in vectors]
        for a in vectors
    ]
    full = (1 << n) - 1

    def feasible(cap):
        # State invariant: smallest possible last potential among feasible
        # orders on exactly this subset ending at that vertex.
        dp = [{} for _ in range(full + 1)]
        for i in ids:
            dp[1 << i][i] = (0, -1)
        for mask in range(1, full):
            for i, (last, _) in dp[mask].items():
                for j in ids:
                    if (mask >> j) & 1:
                        continue
                    value = max(0, last + gap[i][j])
                    if value > cap:
                        continue
                    dest = dp[mask | 1 << j]
                    if j not in dest or dest[j] > (value, i):
                        dest[j] = (value, i)
        if not dp[full]:
            return None
        order = []
        mask = full
        j = min(dp[full])
        while mask:
            order.append(j)
            state = dp[mask][j]
            mask ^= 1 << j
            j = state[1]
        return list(reversed(order))

    low = 0
    high = (n - 1) * max(max(row) for row in gap)
    while low < high:
        mid = (low + high) // 2
        if feasible(mid) is None:
            low = mid + 1
        else:
            high = mid
    order = feasible(low)
    need(
        order is not None and (not low or feasible(low - 1) is None), "nonminimal bound"
    )
    q = {order[0]: 0}
    for i, j in pairwise(order):
        q[j] = max(0, q[i] + gap[i][j])
    need(max(q.values()) == low and min(q.values()) == 0, "range mismatch")
    delta = {keys[i]: 2 * q[i] - low for i in order}
    names = [keys[i] for i in order]
    verify_witness(values, low, names, delta)
    return {"shared_2r_fs": low, "order": names, "offsets_2fs": delta}


def verify_witness(values, width, order, delta):
    need(
        type(width) is int
        and width >= 0
        and len(order) == len(values)
        and set(order) == set(values) == set(delta),
        "jobs",
    )
    need(
        all(type(v) is int and abs(v) <= width for v in delta.values()),
        "offset magnitude",
    )
    for i, j in pairwise(order):
        need(
            all(
                2 * x + delta[i] <= 2 * y + delta[j]
                for x, y in zip(values[i], values[j], strict=True)
            ),
            "incompatible fit",
        )


def paired(show=None):
    need(sha(A.TABLE) == LEDGER, "reference radii")
    rows = A.read_csv(A.TABLE)
    for (info, values, _), base in zip(A.panels(), rows, strict=True):
        keys = ("run", "task", "panel")
        need(
            all(info[k] == base[k] for k in keys)
            and str(info["missing"]) == base["missing"],
            "misaligned panel",
        )
        item = {k: info[k] for k in (*keys, "sources", "missing")}
        if info["missing"]:
            yield item
            continue
        result = fit(values)
        start = int(base["order_2r_fs"])
        limit = result["shared_2r_fs"]
        need(start <= limit, "shared fit outside independent model")
        if show == [info[k] for k in keys]:
            print(
                json.dumps(
                    {
                        **item,
                        "contexts": A.PANELS[info["panel"]],
                        "values": values,
                        "independent_2r_fs": start,
                        **result,
                    },
                    indent=2,
                )
            )
        yield {
            **item,
            "independent_2r_fs": start,
            "shared_2r_fs": limit,
            "change_2r_fs": limit - start,
            "order": " ".join(result["order"]),
            "offsets_2fs": " ".join(
                str(result["offsets_2fs"][k]) for k in result["order"]
            ),
        }


def replay(save=False, show=None):
    table = list(paired(show))
    need(len(table) == 320, "panel coverage")
    data = measure.encode(table)
    if save:
        with TABLE.open("xb") as f:
            f.write(data)
    need(TABLE.read_bytes() == data, "shared radius drift")
    return table


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--show", nargs=3, metavar=("RUN", "TASK", "PANEL"))
    args = cli.parse_args()
    result = replay(args.record, args.show)
    if args.show:
        need(
            any(
                args.show == [r["run"], r["task"], r["panel"]] and not r["missing"]
                for r in result
            ),
            "no complete panel",
        )
    else:
        for role in measure.ROLES:
            for panel in A.PANELS:
                test = [
                    x
                    for x in result
                    if x["run"] == role and x["panel"] == panel and not x["missing"]
                ]
                print(
                    role,
                    panel,
                    len(test),
                    sum(x["change_2r_fs"] > 0 for x in test),
                    sum(x["shared_2r_fs"] > 50000 for x in test),
                    max(x["shared_2r_fs"] for x in test),
                )
