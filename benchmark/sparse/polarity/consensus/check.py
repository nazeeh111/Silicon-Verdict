"""Reconstruct the admissions, six periods, regret, search comparisons and census.

No calls to the campaign's scorer, optimizer, placement or projection programs.
"""

import json
import zlib
from datetime import datetime
from fractions import Fraction

from ...fir.audit import timing
from ..audit import COLS, digest, features, need, regret
from ..bounds.cases import FILES
from ..verify_results import RADII, score_bound
from . import audit

ROOT = audit.HOME
OUT = ROOT / "records"
PIN = "fa436ce55d2f95b5e775f90978df4386c88e2848cbe1e8ae7ec934b83699e1d4"
FROZEN = "d158cdeafa686be36d1e448e621e8745c0add86b"
SEARCH = ("reference", "margin", "simulation", "scenarios")
HISTORICAL = ("mapped", "agreement", "arithmetic", "filter", "pooled")


def read(path):
    return json.loads(path.read_bytes())


def indexed(path, key):
    original = audit.rows(path)
    data = {r[key]: r for r in original}
    need(len(data) == len(original), "duplicate row")
    return data


def evidence(doc):
    catalog = OUT / "runs.json"
    need(digest(catalog.read_bytes()) == PIN, "unbound public runs")
    records = read(catalog)
    need(
        records["choices"] == FROZEN
        and records["approved"] is records["physical"] is False
        and set(records["batches"]) == set(records["attempts"]) == set("abcdefghi"),
        "unknown origin",
    )
    seen = set()
    order = sorted(doc["cases"])
    complete = {}
    for i, letter in enumerate("abcdefghi"):
        data = json.loads(zlib.decompress((OUT / (letter + ".json.z")).read_bytes()))
        pin = records["batches"][letter]
        run = pin["run"]
        receipt = data["receipt"]
        manifest = receipt["manifest"]
        raw = json.dumps(manifest, sort_keys=True, indent=2).encode() + b"\n"
        need(
            records["attempts"][letter] == [run]
            and run not in seen
            and receipt["pin"]
            == {k: pin[k] for k in ("run", "commit", "manifest_sha256")}
            and digest(raw) == pin["manifest_sha256"]
            and manifest["head_sha"] == pin["revision"]
            and manifest["html_url"]
            == "https://github.com/nazeeh111/Silicon-Verdict/actions/runs/" + run
            and manifest["path"] == ".github/workflows/reproduce.yml"
            and manifest["conclusion"] == "success"
            and manifest["run_attempt"] == 1
            and datetime.fromisoformat(manifest["created_at"])
            > datetime.fromisoformat(pin["committed_at"])
            > datetime.fromisoformat("2026-12-27T08:02:44Z"),
            "late, failed or duplicate run",
        )
        seen.add(run)
        (artifact,) = manifest["artifacts"]
        jobs = {
            j
            for name in order[4 * i : (None if i == 8 else 4 * i + 4)]
            for j in doc["cases"][name]["jobs"]
        }
        items = manifest["files"]
        prefix = "audit/sparse/records/"
        need(
            artifact["name"] == f"audit-process-consensus-{letter}-" + pin["revision"]
            and data["phase"] == data["tools"]["phase"] == letter
            and data["physical"]
            is data["approved"]
            is receipt["physical"]
            is receipt["approved"]
            is False
            and data["tools"]["published"] == FROZEN
            and digest((ROOT / "freeze.json").read_bytes())
            == data["tools"]["prediction"]
            and digest((ROOT / "decisions.json").read_bytes())
            == data["tools"]["choices"]
            and data["results"].keys() == jobs
            and items.keys()
            == {prefix + j + ".json" for j in jobs | {"summary", "tools"}}
            and items[prefix + "summary.json"] == audit.seal(data["results"])
            and items[prefix + "tools.json"] == audit.seal(data["tools"])
            and complete.keys().isdisjoint(jobs),
            "report or projection mismatch",
        )
        complete.update(data["results"])
    need(len(complete) == 370, "source count")
    return complete


def ledger(doc, maps, routed, tasks, clocks, witnesses):
    verified = 0
    limits = {str(k): [0, 0] for k in RADII}
    observed = {}
    need(
        doc["cases"].keys() == tasks.keys() and routed.keys() == clocks.keys(),
        "row inventory",
    )
    for name, trial in doc["cases"].items():
        row = tasks[name]
        jobs = trial["jobs"]
        bad = [k for k in jobs if routed[k]["issues"]]
        need(
            row["state"] == ("disqualified" if bad else "complete")
            and row["invalid"].split() == bad
            and row["pair"] == name[1]
            and row["variant"] == name[3]
            and int(row["leaders"]) == len(trial["votes"]["mapped"]["ties"]),
            "task state",
        )
        matrix, first = {}, {}
        for k in jobs:
            m, data, point = maps[k], routed[k], clocks[k]
            need(
                point["task"] == name
                and point["map"] == data["map"] == m["map"]
                and point["source"] == data["source"] == m["source"]
                and point["first"] == first.setdefault(m["map"], k)
                and int(point["mapped_fs"]) * 1000 == features(m)[0]
                and int(point["mapped_limit_violations"])
                == m["ideal"]["limit_violations"]
                and int(point["ticks"]) == m["logic"]["ticks"]
                and point["issues"].split() == data["issues"],
                "misidentified candidate",
            )
            if k in bad:
                need(not any(point[c] for c in COLS), "unqualified timing supplied")
            else:
                matrix[k] = timing(data, m, {**point, "status": "complete"}, 34)
                verified += len(COLS)
        base = name + "-" + trial["votes"]["mapped"]["chosen"]
        cost = regret(matrix) if not bad else {}
        for k in jobs:
            need(
                clocks[k]["loss_fs"] == ("" if bad else str(cost[k])),
                "wrong source loss",
            )
        need(row["best_fs"] == ("" if bad else str(min(cost.values()))), "wrong oracle")
        for policy, vote in trial["votes"].items():
            k = name + "-" + vote["chosen"]
            need(
                k == row[policy]
                and int(row[policy + "_changed_map"])
                == int(maps[k]["map"] != maps[base]["map"])
                and row[policy + "_fs"] == ("" if bad else str(cost[k]))
                and row[policy + "_reduction_fs"]
                == ("" if bad else str(cost[base] - cost[k])),
                "loss contrast differs " + policy,
            )
        if not bad:
            observed[name] = matrix
            proof = witnesses.pop(name)
            score_bound(matrix, base, row["scenarios"], proof)
            for k, prior in limits.items():
                limits[k] = [
                    a + b for a, b in zip(prior, proof["endpoints"][k], strict=True)
                ]
    need(not witnesses, "unused sensitivity data")
    return verified, observed, limits


def statistics(rows, policy):
    if not rows:
        return {"complete": 0}
    values = {r["task"]: int(r[policy + "_fs"]) for r in rows}
    gap = {r["task"]: int(r["mapped_fs"]) - values[r["task"]] for r in rows}
    extra = [values[r["task"]] - int(r["best_fs"]) for r in rows]
    n = len(rows)

    def total(a):
        return {"sum_fs": sum(a), "tasks": len(a)}

    return {
        "complete": n,
        "mean": total(list(values.values())),
        "max_fs": max(values.values()),
        "costliest": sorted(k for k, v in values.items() if v == max(values.values())),
        "different_source": sum(r["mapped"] != r[policy] for r in rows),
        "different_map": sum(int(r[policy + "_changed_map"]) for r in rows),
        "minimax": extra.count(0),
        "loss_over_50ps": sum(v > 50000 for v in values.values()),
        "help": sum(v > 0 for v in gap.values()),
        "equal": sum(v == 0 for v in gap.values()),
        "hurt": sum(v < 0 for v in gap.values()),
        "most_costly_switch_fs": -min(0, min(gap.values())),
        "reduction": total(list(gap.values())),
        "without_pair": {
            str(i): total([v for k, v in gap.items() if k[1] != str(i)])
            for i in range(8)
        },
        "excess_fs": sum(extra),
        "max_excess_fs": max(extra),
        "mean_saving_fs": str(Fraction(sum(gap.values()), n)),
    }


def inspect_pairs(rows, plans, observed, clocks):
    all_ids = set(range(len(rows)))
    need(len(rows) == len(plans) == 1665, "comparison count")
    groups = {k: {i for i, p in enumerate(plans) if int(p[k])} for k in SEARCH}
    unique = set()
    results = {}
    for i, (r, p) in enumerate(zip(rows, plans, strict=True)):
        task = p["task"]
        a, b = [task + "-" + p[k] for k in ("first", "second")]
        if all(clocks[k]["first"] == k for k in (a, b)):
            unique.add(i)
        x = int(clocks[a]["mapped_fs"]) - int(clocks[b]["mapped_fs"])
        outcome = {
            k: "" for k in ("reversal", "tie", "large_reversal", "delta_typical_fs")
        }
        if task in observed:
            y = max(observed[task][a][:2]) - max(observed[task][b][:2])
            sign = (x < 0 < y) or (x > 0 > y)
            outcome = {
                "reversal": str(int(sign)),
                "tie": str(int(x == 0 or y == 0)),
                "large_reversal": str(int(sign and abs(x) > 50000 and abs(y) > 50000)),
                "delta_typical_fs": str(y),
            }
            results[i] = (
                task,
                sign,
                (x == 0 or y == 0),
                outcome["large_reversal"] == "1",
            )
        need(
            r
            == {
                **{
                    k: p[k]
                    for k in (
                        "task",
                        "first",
                        "second",
                        *SEARCH,
                        "opposed",
                        "predicted_reversals",
                    )
                },
                "delta_mapped_fs": str(x),
                "first_per_map": str(int(i in unique)),
                **outcome,
            },
            "altered pair observation",
        )

    def total(ids):
        used = [results[k] for k in ids if k in results]
        return {
            "pairs": len(ids),
            "scored": len(used),
            "reversals": sum(x[1] for x in used),
            "ties": sum(x[2] for x in used),
            "above_50ps": sum(x[3] for x in used),
            "tasks_with_reversal": len({x[0] for x in used if x[1]}),
        }

    both = {
        u + "-" + v: total(groups[u] & groups[v])
        for j, u in enumerate(SEARCH)
        for v in SEARCH[j + 1 :]
    }
    groups["all"] = all_ids
    groups["only_scenarios"] = groups["scenarios"] - groups["margin"]
    groups["only_margin"] = groups["margin"] - groups["scenarios"]
    return {
        "joint": both,
        "all": {k: total(v) for k, v in groups.items()},
        "first_per_map": {k: total(v & unique) for k, v in groups.items()},
        "simulation_fill": sum(
            plans[i]["opposed"] == "0" for i in groups["simulation"]
        ),
    }


def history(rows, current):
    old = ROOT.parent
    need(
        all(digest((old / k).read_bytes()) == h for k, h in FILES.items()),
        "historical inputs",
    )
    need(set(rows) == {f"p{i}v{j}" for i in range(8) for j in range(8)}, "64 tasks")
    pilot = read(old / "predictions.json")["tasks"]
    later = read(old / "remaining/decisions.json")["cases"]
    inputs = indexed(old / "records/timing.csv", "job")
    inputs.update(indexed(old / "remaining/records/timing.csv", "job"))
    complete = []
    for name, r in rows.items():
        original = (pilot | later)[name]
        stage = (
            "pilot"
            if name in pilot
            else "consensus"
            if name in current
            else "selective"
        )
        need(r["study"] == stage, "wrong date of observation")
        if name in current:
            need(r["state"] == current[name]["state"], "changed census state")
        else:
            need(r["state"] == "complete", "missing previous observation")
            times = {k: [int(inputs[k][c]) for c in COLS] for k in original["jobs"]}
            costs = regret(times)
        for m in HISTORICAL:
            need(r[m] == original["votes"][m]["chosen"], "retrospective change")
            want = current[name][m + "_fs"] if name in current else str(costs[r[m]])
            need(r[m + "_fs"] == want, "census loss")
        if r["state"] == "complete":
            complete.append(r)
    totals = {}
    previous = read(old / "remaining/records/summary.json")["rules"]
    for k, n in (("remaining", 48), ("pooled_tasks", 64)):
        group = [r for r in complete if n == 64 or r["task"] in later]
        totals[k] = None
        if len(group) == n:
            sums = {m: sum(int(r[m + "_fs"]) for r in group) for m in HISTORICAL}
            for m in HISTORICAL[1:]:
                need(
                    int(previous[k][m]["all_eligible_sum_fs"])
                    == sums["mapped"] - sums[m],
                    "wrong sign",
                )
            totals[k] = {"tasks": n, "sum_loss_fs": sums}
    return totals


def run():
    doc, maps = audit.check()
    routed = evidence(doc)
    tasks = indexed(OUT / "tasks.csv", "task")
    clocks = indexed(OUT / "timing.csv", "job")
    verified, observed, limits = ledger(
        doc, maps, routed, tasks, clocks, read(OUT / "sensitivity.json")
    )
    selected = [r for k, r in sorted(tasks.items()) if k in observed]
    rules = {}
    for key, subset in (
        ("all", selected),
        ("unique", [r for r in selected if int(r["leaders"]) == 1]),
        ("tied", [r for r in selected if int(r["leaders"]) >= 2]),
    ):
        rules[key] = {k: statistics(subset, k) for k in audit.BASELINES}
    test = "withheld"
    if len(observed) == 37:
        test = (
            "passed"
            if sum(int(r["mapped_fs"]) for r in selected)
            > sum(int(r["scenarios_fs"]) for r in selected)
            else "failed"
        )
    comparison = inspect_pairs(
        audit.rows(OUT / "comparisons.csv"),
        audit.rows(ROOT / "pairs.csv"),
        observed,
        clocks,
    )
    check = {
        "schema": "sv-consensus-results-1",
        "physical": False,
        "approved": False,
        "forecast_revision": FROZEN,
        "runs": PIN,
        "primary": test,
        "committed_menus": 37,
        "confirmed": len(selected),
        "reported_sources": 370,
        "settings": COLS,
        "primary_bounds_quarter_fs": limits if len(selected) == 37 else None,
        "ineligible": sorted(set(tasks) - set(observed)),
        "pair_search": comparison,
        "rules": rules,
        "revisited": history(indexed(OUT / "census.csv", "task"), tasks),
    }
    need(
        audit.seal(check) == audit.seal(read(OUT / "summary.json")),
        "summary, search or census",
    )
    print(
        "Verified", verified, "periods from slacks and 1,665 pair rows. Primary", test
    )
    print("Routed models only. HOLD.")


if __name__ == "__main__":
    run()
