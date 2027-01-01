"""Ordered table validation and the prospectively specified comparison rules."""

import sys
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import decision
import robust as r

need = r.need


def declared(order, seeds, table=None):
    """Always use the declaration, never JSON object order, as the tie key."""
    labels = [str(v) for v in seeds]
    need(
        2 <= len(order) == len(set(order)) <= 32
        and 1 <= len(labels) == len(set(labels)) <= 64,
        "menu size",
    )
    need(all(type(m) is str and m for m in order), "invalid name")
    if table is None:
        return {m: {s: [] for s in labels} for m in order}
    need(
        set(table) == set(order)
        and all(set(row) == set(labels) for row in table.values()),
        "missing or extra design or seed",
    )
    need(
        all(type(v) is list for row in table.values() for v in row.values()),
        "use explicit lists",
    )
    return {m: {s: table[m][s] for s in labels} for m in order}


def weakest(jobs):
    return min(
        (m for m in jobs if not all(jobs[m].values())),
        key=lambda name: max(
            (a + b for paths in jobs[name].values() for a, b in paths), default=0
        ),
    )


def next_seed(jobs, name):
    return [name, next(s for s, p in jobs[name].items() if not p)]


def priority(jobs, order, policy=decision.DEFAULT):
    out = decision.blocks(jobs, policy)
    # A row already disqualified may be preventing a complete candidate
    # from certifying. It may matter even when some other rows are unseen.
    for name in order:
        if all(jobs[name].values()):
            continue
        if not out[name]:
            return next_seed(jobs, name)
        for m, row in jobs.items():
            if not out[m] and all(row.values()):
                worst, _ = r.extreme(
                    r.envelope(row), r.envelope(jobs[name]), policy.band, policy.local
                )
                if worst > 1 + policy.excess:
                    return next_seed(jobs, name)
    return next_seed(jobs, next(m for m in order if not all(jobs[m].values())))


def scalar_stop(jobs):
    largest = {
        m: max((a + b for lines in row.values() for a, b in lines), default=0)
        for m, row in jobs.items()
    }
    return next(
        (
            m
            for m, row in jobs.items()
            if all(row.values()) and largest[m] == min(largest.values())
        ),
        None,
    )


def replay(data, kind, metrics, policy=decision.DEFAULT):
    order = list(data)
    menu = declared(order, list(data[order[0]]))
    if kind in {"lut", "depth"}:
        order = sorted(order, key=lambda m: metrics[m][kind])
    need(
        kind
        in {"lut", "depth", "nominal", "adaptive", "declared", "enumerate", "scalar"},
        "rule",
    )
    queries = []
    while True:
        if kind == "scalar":
            name = scalar_stop(menu)
            if name:
                state = "certified"
                break
            step = next_seed(menu, weakest(menu))
        elif kind == "enumerate":
            left = [
                (m, s) for m, line in menu.items() for s, v in line.items() if not v
            ]
            if not left:
                report = decision.stage(menu, policy, proof=False)
                name, state = report["choice"], report["status"]
                break
            step = list(left[0])
        else:
            report = decision.stage(menu, policy, proof=False)
            name, state = report["choice"], report["status"]
            if state != "continue":
                break
            if kind == "adaptive":
                step = report["next"]
            elif kind == "nominal":
                step = next_seed(menu, weakest(menu))
            else:
                step = priority(menu, order, policy)
        m, s = step
        need(not menu[m][s] and data[m][s], "job absent or repeated")
        menu[m][s] = data[m][s]
        queries.append(step)
    first = queries[0][0] if kind != "enumerate" else None

    def cost(label):
        if label is not None:
            return r.assessment(data, label, policy.band, policy.local)["excess"]
        return None

    beyond = cost(name)
    if kind != "scalar" and name is not None:
        need(Q(beyond) <= policy.excess, "failed decision")
    return {
        "queries": queries,
        "jobs": len(queries),
        "decision": state,
        "choice": name,
        "full_excess": beyond,
        "preference": first,
        "first_excess": cost(first),
    }
