"""Evaluate the frozen polarity policies using all six extracted settings."""

import argparse

from benchmark.product.sources import put

from ..accumulate import learn
from ..accumulate import score as shared
from ..accumulate import sensitivity as bounds
from ..program import canonical, need, sha
from . import evidence as E
from . import frame as F
from . import placements, policy, route

BUDGETS = (0, 5, 10, 25)


def lifetime(table, ref, other):
    # A repeated source shares all six timing errors with itself. The same
    # cancellation holds at arbitrary radius, with no need for a witness.
    if ref == other:
        return {"same_choice": True, "endpoints": {str(r): [0, 0] for r in BUDGETS}}
    x = bounds.Bounds(
        table, ref, other, {k: k for k in table}, bounds.PARTITIONS["free"]
    )
    end = {}
    cert = {}
    for r in BUDGETS:
        lo, hi = x.interval(r * bounds.PS)
        end[str(r)] = [lo["value_quarter_fs"], hi["value_quarter_fs"]]
        cert[str(r)] = {"low": lo, "high": hi}
    return {
        "same_choice": False,
        "endpoints": end,
        "witness": cert,
        "first_tie_quarter_fs": x.erase,
    }


def cohort(rows, rule):
    n = len(rows)
    if not rows:
        return {"complete": 0}
    selected = [v[rule + "_fs"] for v in rows]
    gain = [v["mapped_fs"] - v[rule + "_fs"] for v in rows]
    cap = max(selected)

    def mean(xs):
        return {"sum_fs": sum(xs), "tasks": len(xs)}

    return {
        "complete": n,
        "mean": mean(selected),
        "max_fs": cap,
        "costliest": [
            r["task"] for v, r in zip(selected, rows, strict=True) if v == cap
        ],
        "different_source": sum(r[rule] != r["mapped"] for r in rows),
        "different_map": sum(r[rule + "_changed_map"] for r in rows),
        "minimax": sum(r[rule + "_fs"] == r["best_fs"] for r in rows),
        "loss_over_50ps": sum(v > 50000 for v in selected),
        "help": sum(x > 0 for x in gain),
        "equal": gain.count(0),
        "hurt": sum(x < 0 for x in gain),
        "most_costly_switch_fs": max([0, *(-x for x in gain)]),
        "reduction": mean(gain),
        "without_pair": {
            str(i): mean([v for v, r in zip(gain, rows, strict=True) if r["pair"] != i])
            for i in range(8)
        },
    }


def analyze(screen, tasks, routed):
    need(screen.keys() == routed.keys() and len(screen) == 160, "placements missing")
    trials = []
    timetable = []
    comparisons = []
    approximate = {}
    aliases = []
    for i, v in F.TASKS:
        name = F.name(i, v)
        t = tasks[name]
        table = {j: shared.periods(routed[j]) for j in t["jobs"]}
        bad = sorted(j for j, p in table.items() if p is None)
        cost = learn.loss(table) if not bad else {}
        use = {}
        kept = set()
        for j, times in table.items():
            base = screen[j]
            first = use.setdefault(base["map"], j)
            if first == j:
                kept.add(j)
            else:
                aliases.append(
                    {
                        "task": name,
                        "first": first,
                        "next": j,
                        "map": base["map"],
                        "same_periods": bool(times and times == table[first]),
                        "same_layouts": all(
                            routed[j]["sides"][k]["def_sha256"]
                            == routed[first]["sides"][k]["def_sha256"]
                            for k in ("left", "right")
                        ),
                    }
                )
            timetable.append(
                {
                    "task": name,
                    "job": j,
                    "map": base["map"],
                    "issues": " ".join(routed[j]["issues"]),
                    "status": "excluded" if bad else "complete",
                    "first": first,
                    "mapped_fs": base["ideal"]["period_fs"],
                    "mapped_limit_violations": base["ideal"]["limit_violations"],
                    "ticks": base["logic"]["ticks"],
                    "area_um2": base["area_um2"],
                    **dict(zip(learn.COLUMNS, times or [None] * 6, strict=True)),
                    "loss_fs": cost.get(j),
                }
            )
        subset = shared.pair_rows(name, t, screen, table)
        for z in subset:
            z["representatives"] = int(z["a"] in kept and z["b"] in kept)
        comparisons.extend(subset)
        choices = {rule: t["votes"][rule]["chosen"] for rule in policy.RULES}
        need(all(k in table for k in choices.values()), "unregistered pick")
        mapped = choices["mapped"]
        result = {
            "task": name,
            "pair": i,
            "variant": v,
            "status": "excluded" if bad else "complete",
            "invalid": " ".join(bad),
            "best_fs": min(cost.values()) if cost else None,
            "best_sources": " ".join(
                k for k, z in cost.items() if z == min(cost.values())
            ),
        }
        if not bad:
            approximate[name] = {}
        for rule, chosen in choices.items():
            result[rule] = chosen
            result[rule + "_fs"] = cost.get(chosen)
            result[rule + "_reduction_fs"] = (
                None if bad else cost[mapped] - cost[chosen]
            )
            result[rule + "_changed_map"] = int(t["maps"][chosen] != t["maps"][mapped])
            result[rule + "_disqualified"] = int(chosen in bad)
            if not bad and rule != "mapped":
                result0 = lifetime(table, mapped, chosen)
                need(
                    result0["endpoints"]["0"]
                    == [4 * (cost[mapped] - cost[chosen])] * 2,
                    "radius zero",
                )
                approximate[name][rule] = result0
        trials.append(result)
    need(len(trials) == 16 and len(comparisons) == 720 and len(aliases) == 3, "census")
    ok = [t for t in trials if t["status"] == "complete"]
    stats = {r: cohort(ok, r) for r in policy.RULES}
    summary = {
        "schema": "sv-polarity-result-1",
        "physical": False,
        "approved": False,
        "scope": "isolated routed ASIC estimates",
        "layout_sources": len(timetable),
        "complete": len(ok),
        "excluded": [t["task"] for t in trials if t not in ok],
        "primary": "incomplete"
        if len(ok) != 16
        else "lower"
        if stats["agreement"]["reduction"]["sum_fs"] > 0
        else "failed",
        "rules": stats,
        "disqualified": {
            r: sum(x[r + "_disqualified"] for x in trials) for r in policy.RULES
        },
        "pairs": shared.pair_score(comparisons),
        "map_pairs": shared.pair_score(
            [x for x in comparisons if x["representatives"]]
        ),
        "aliases": aliases,
        "context_headers": learn.COLUMNS,
        "freeze": route.FORECAST,
        "before": route.REGISTERED,
        "layout_source": placements.SOURCE,
        "archives": {k: sha(canonical(E.load(k))) for k in F.PLACE},
    }
    if ok:
        summary["reduction_quarter_fs"] = {
            r: {
                str(radius): [
                    sum(
                        case[r]["endpoints"][str(radius)][z]
                        for case in approximate.values()
                    )
                    for z in (0, 1)
                ]
                for radius in BUDGETS
            }
            for r in policy.RULES
            if r != "mapped"
        }
    return summary, {
        "summary.json": canonical(summary),
        "tasks.csv": shared.csv_data(trials),
        "timing.csv": shared.csv_data(timetable),
        "pairs.csv": shared.csv_data(comparisons),
        "sensitivity.json": canonical(approximate),
    }


def verify(capture=False):
    screen, tasks = route.inputs()
    summary, files = analyze(screen, tasks, placements.read(screen))
    for k, b in files.items():
        path = E.RECORDS / k
        need(
            (capture and not path.exists()) or path.read_bytes() == b,
            "score changed " + k,
        )
    for k, b in files.items():
        path = E.RECORDS / k
        if capture and not path.exists():
            put(path, b)
        need(path.read_bytes() == b, "save failed")
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    result = verify(cli.parse_args().record)
    print("Decision", result["primary"], "complete", result["complete"], "of 16")
    for rule, t in result["rules"].items():
        if t["complete"]:
            print(rule, t["mean"], "help/equal/hurt", t["help"], t["equal"], t["hurt"])
    print(result["pairs"])
    print("HOLD. No hardware measured.")
