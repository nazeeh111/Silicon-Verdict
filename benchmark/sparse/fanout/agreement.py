"""Exact error radii for common circuit rankings, winners and frozen choices.

All period differences are in integer fs. Store twice each radius to avoid
rounding and make the closed-interval boundary explicit. No sampling model.
"""

import argparse
import csv
import json
from itertools import combinations, pairwise
from pathlib import Path

from .. import choices, measure
from ..program import CONTROLS, need, sha
from . import audit

PAIRED = "5c23c869e0d093b33fe61a9b866007c897a97f6595b667560fe5083fbf6ef639"
TABLE = audit.ROOT / "agreement.csv"
PANELS = {
    "trees": ("original_tt_both", "revised_tt_both"),
    "mapping": ("ideal", "revised_tt_both"),
    "pins": ("revised_tt_left", "revised_tt_right"),
    "libraries": tuple("revised_" + c + "_both" for c in ("tt", "ss", "ff")),
    "six": tuple(
        "revised_" + c + "_" + p for c in ("tt", "ss", "ff") for p in ("left", "right")
    ),
}


def solve(values, selected):
    """Rows are jobs and columns are matched contexts. Lower is faster."""
    jobs = sorted(values)
    n = len(jobs)
    need(n > 0 and selected in jobs, "no candidate")
    data = [values[x] for x in jobs]
    need(
        len(data[0]) > 0
        and all(
            len(v) == len(data[0]) and all(type(t) is int and t > 0 for t in v)
            for v in data
        ),
        "incomplete panel",
    )
    ids = range(n)
    columns = list(zip(*data, strict=True))
    # At radius r, i must precede j if some t_j - t_i > 2r.
    edges = [[max(v[j] - v[i] for v in columns) for j in ids] for i in ids]
    excess = [max(v[j] - min(v) for v in columns) for j in ids]
    win = min(excess)
    winners = [j for j in ids if excess[j] == win]
    pair = max([0] + [min(edges[i][j], edges[j][i]) for i, j in combinations(ids, 2)])

    def graph(bound):
        order = []
        left = set(ids)
        while left:
            forced = {
                j: [i for i in sorted(left) if edges[i][j] > bound]
                for j in sorted(left)
            }
            free = [j for j in sorted(left) if not forced[j]]
            if not free:
                # Follow incoming edges in a fixed order and find a repeated vertex.
                j = min(left)
                trail = []
                while j not in trail:
                    trail.append(j)
                    j = forced[j][0]
                return [], list(reversed(trail[trail.index(j) :] + [j]))
            take = free[0]
            order.append(take)
            left.remove(take)
        return order, []

    steps = sorted({0} | {v for line in edges for v in line if v > 0})
    low, high = 0, len(steps) - 1
    while low < high:
        k = (low + high) // 2
        if graph(steps[k])[0]:
            high = k
        else:
            low = k + 1
    limit = steps[low]
    order, _ = graph(limit)
    need(limit >= win and limit >= pair and len(order) == n, "inconsistent bound")
    # Any winning job at the smaller bound has no incoming forced edge here.
    order.remove(winners[0])
    order.insert(0, winners[0])
    # A concrete set of simultaneous fits in half-femtoseconds.
    fitted = []
    for col in columns:
        running = 0
        line = []
        for j in order:
            running = max(running, 2 * col[j] - limit)
            need(abs(2 * col[j] - running) <= limit, "infeasible fit")
            line.append(running)
        fitted.append(line)
    # At any smaller radius the returned cycle would have to be strict.
    cycle = [] if limit == 0 else graph(limit - 1)[1]
    need(
        limit == 0
        or (
            len(cycle) > 2
            and cycle[0] == cycle[-1]
            and min(edges[i][j] for i, j in pairwise(cycle)) == limit
        ),
        "missing tight cycle",
    )
    path = [
        (
            jobs[i],
            jobs[j],
            next(k for k, v in enumerate(columns) if v[j] - v[i] == edges[i][j]),
            edges[i][j],
        )
        for i, j in pairwise(cycle)
    ]
    return {
        "order_2r_fs": limit,
        "winner_2r_fs": win,
        "choice_2r_fs": excess[jobs.index(selected)],
        "pair_2r_fs": pair,
        "best": [jobs[j] for j in winners],
        "ranking": [jobs[j] for j in order],
        "cycle": path,
        "fit_2fs": fitted,
    }


def read_csv(file):
    with Path(file).open(newline="") as f:
        return list(csv.DictReader(f))


def load():
    need(sha(audit.ROOT / "scores.json") == PAIRED, "clock scores")
    need(sha(measure.FOLDER / "predictions.json") == choices.PIN, "predictions")
    forecast = json.loads((measure.FOLDER / "predictions.json").read_bytes())
    tables = {}
    for name, folder, rule in (
        ("original", measure.FOLDER, "connected"),
        ("revised", audit.ROOT, "branch"),
    ):
        for r in read_csv(folder / "timing.csv"):
            if r["interpretation"] != rule:
                continue
            key = (r["run"], r["case"], r["label"])
            tab = forecast["cohorts"][key[0]][key[1]]
            job = r["job"]
            need(job == tab["available"].get(key[2], ""), "changed menu")
            if not job:
                continue
            need(
                int(r["ideal_fs"]) == forecast["screen"][job]["ideal"]["period_fs"],
                "mapped period",
            )
            times = {"ideal": int(r["ideal_fs"])}
            for c, s in measure.PHYSICAL:
                val = r[c + "_" + s + "_fs"]
                times[name + "_" + c + "_" + s] = int(val) if val else None
            seen = tables.setdefault(job, {})
            need(
                all(seen[k] == v for k, v in times.items() if k in seen),
                "inconsistent alias",
            )
            seen.update(times)
    need(set(tables) == set(forecast["screen"]), "missing job")
    return forecast, tables


def panels():
    forecast, tables = load()
    for role in measure.ROLES:
        for name, tab in forecast["cohorts"][role].items():
            jobs = set(tab["available"].values())
            picks = {
                k: tab["available"][row["chosen"]] for k, row in tab["ballots"].items()
            }
            restricted = {
                job
                for label, job in tab["available"].items()
                if label in (*CONTROLS, "sparse")
            }
            for kind, contexts in PANELS.items():
                values = {j: [tables[j][c] for c in contexts] for j in sorted(jobs)}
                missing = sum(t is None for v in values.values() for t in v)
                yield (
                    {
                        "run": role,
                        "task": name,
                        "panel": kind,
                        "sources": len(jobs),
                        "missing": missing,
                        "pick": picks["ideal"],
                        "unit_pick": picks["unit"],
                        "sparse_pick": picks["sparse"],
                    },
                    values,
                    restricted,
                )


def rows(explain=None):
    for info, values, restricted in panels():
        answer = {}
        if not info["missing"]:
            answer = solve(values, info["pick"])

            def regret(picked, values=values):
                return max(
                    t - min(v[j] for v in values.values())
                    for j, t in enumerate(values[picked])
                )

            answer["unit_2r_fs"] = regret(info["unit_pick"])
            answer["sparse_2r_fs"] = regret(info["sparse_pick"])
            subset = solve({k: values[k] for k in restricted}, info["sparse_pick"])
            answer["limited_choice_2r_fs"] = subset["choice_2r_fs"]
            answer["limited_winner_2r_fs"] = subset["winner_2r_fs"]
        if explain == [info["run"], info["task"], info["panel"]]:
            print(
                json.dumps(
                    {
                        **info,
                        "contexts": PANELS[info["panel"]],
                        "values": values,
                        **answer,
                    },
                    indent=2,
                )
            )
        if answer:
            answer.pop("fit_2fs")
            answer["cycle"] = " ".join(
                f"{a}>{b}@{k}={gap}" for a, b, k, gap in answer["cycle"]
            )
            for k in ("best", "ranking"):
                answer[k] = " ".join(answer[k])
        yield {**info, **answer}


def verify(save=False, explain=None):
    table = list(rows(explain))
    need(len(table) == len(PANELS) * 2 * 32, "row count")
    csv_data = measure.encode(table)
    if save:
        with TABLE.open("xb") as stream:
            stream.write(csv_data)
    need(TABLE.read_bytes() == csv_data, "agreement drift")
    return table


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--show", nargs=3, metavar=("RUN", "TASK", "PANEL"))
    args = cli.parse_args()
    table = verify(args.record, args.show)
    if args.show:
        need(
            any(args.show == [r["run"], r["task"], r["panel"]] for r in table),
            "unknown panel",
        )
    else:
        for role in measure.ROLES:
            for name in PANELS:
                ready = [
                    r
                    for r in table
                    if not r["missing"] and r["panel"] == name and r["run"] == role
                ]
                print(
                    role,
                    name,
                    len(ready),
                    *(
                        (
                            k,
                            max(x[k + "_2r_fs"] for x in ready),
                            sum(x[k + "_2r_fs"] > 50000 for x in ready),
                        )
                        for k in ("order", "winner", "choice")
                    ),
                )
