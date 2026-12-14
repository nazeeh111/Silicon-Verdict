"""Score a complete census and simulate limited access without changing the receipts."""

import argparse
import csv
import io
import itertools
import json
import math
import random
from collections import Counter, defaultdict
from decimal import Decimal as D
from decimal import localcontext
from fractions import Fraction as Q
from pathlib import Path

import analysis_lock
import binding
import budget
import predict
import programs as p
from programs import DATA, METHODS, encoded, require

POLICIES = ("baseline", "learned")
VIEWS = tuple(a + "_" + k for a in ("left", "right") for k in predict.VIEWS)
METRICS = ("ticks", "depth", "lut", "fpga", "ideal", "left_tt", "corrected_fs")
CONTRASTS = (("learned", "baseline"), ("joint", "signed"), ("joint", "shared"))


def number(r):
    with localcontext() as ctx:
        ctx.prec = 42
        return format(D(r.numerator) / D(r.denominator), ".9f")


def percentage(delta, base):
    return Q(100 * delta, base)


def mean(data):
    return sum(data, Q(0)) / len(data)


def contrast(left, right):
    diff = [a - b for a, b in zip(left, right, strict=True)]
    size = len(diff)
    den = math.lcm(*(x.denominator for x in diff))
    scale = [int(x * den) for x in diff]
    rng = random.Random(1729)
    samples = sorted(sum(rng.choices(scale, k=size)) for _ in range(10000))
    subtotal = sum(diff)
    omit = [(subtotal - x) / (size - 1) for x in diff]
    return {
        "mean_pp": number(mean(diff)),
        "leave_one_out_pp": list(map(number, (min(omit), max(omit)))),
        "paired_percentiles_pp": [
            number(Q(samples[i], size * den)) for i in (249, 9749)
        ],
        "better": sum(x < 0 for x in diff),
        "worse": sum(x > 0 for x in diff),
        "equal": diff.count(0),
    }


def binary(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def cert(task, rows, decision):
    left = {m: rows[m]["left_tt"] for m in METHODS}
    right = {m: rows[m]["right_tt"] for m in METHODS}
    profile = budget.minimum(left, right)
    schedules = {}
    table = []
    best = profile["best_fs"]
    for policy in POLICIES:
        priority = decision[policy]
        trials = []
        prior = []
        for n in range(7):
            used = {}

            def ask(m, used=used):
                require(m not in used, "duplicate call")
                used[m] = right[m]
                return used[m]

            run = budget.visit(left, ask, priority, n)
            require(
                list(used)[: len(prior)] == prior and len(used) <= n,
                "inconsistent budget prefix",
            )
            prior = list(used)
            chosen = run["choice"]
            cost = max(left[chosen], right[chosen])
            regret = percentage(cost - best, best)
            proof = run["certificate"]
            bound = None
            if n:
                bound = 100 * budget.check(left, run, used)
                require(
                    bound >= regret and (not proof["certified"] or cost == best),
                    "invalid bound",
                )
            table.append(
                {
                    "task": task,
                    "priority": policy,
                    "budget": n,
                    "calls": len(used),
                    "choice": chosen,
                    "period_fs": cost,
                    "best_fs": best,
                    "actual_pct": number(regret),
                    "worst_pct": number(bound) if n else None,
                    "certified": int(bool(proof and proof["certified"])),
                    "strict": int(bool(proof and proof["robust_unique"])),
                }
            )
            trials.append(run)
        require(
            proof["certified"] and len(used) >= profile["minimum"], "budget failure"
        )
        if policy == "baseline" and len(set(left.values())) == len(left):
            require(len(used) == profile["minimum"], "nonminimal ascending scan")
        schedules[policy] = trials
    return {"complete": profile, "priority": schedules}, table


def pairs(task, group, arms):
    for a, b in itertools.combinations(METHODS, 2):
        first, second = group[a], group[b]
        diffs = {k: first[k] - second[k] for k in (*METRICS, "target_fs", *VIEWS[1:])}
        reference = {a, b} == {"signed", arms["reference"]}
        challenge = {a, b} == {"signed", arms["challenge"]}
        yield {
            "task": task,
            "first": a,
            "second": b,
            "reference": int(reference),
            "challenge": int(challenge),
            "same_rtl": int(first["rtl"] == second["rtl"]),
            "same_map": int(first["mapped"] == second["mapped"]),
            **diffs,
        }


def direction_counts(selected, x, y):
    """Keep opposite signs separate from losing or gaining a tie."""
    left = sum(r[x] == 0 and r[y] != 0 for r in selected)
    right = sum(r[x] != 0 and r[y] == 0 for r in selected)
    both = sum(r[x] == r[y] == 0 for r in selected)
    opposed = sum(r[x] * r[y] < 0 for r in selected)
    ties = left + right + both
    return {
        "strict": len(selected) - ties,
        "tie": ties,
        "reversed": opposed,
        "tie_first_only": left,
        "tie_second_only": right,
        "tie_both": both,
        "sign_disagreements": opposed + left + right,
        "pairs": len(selected),
    }


def ranks(data, placements):
    table = {}
    metrics = (*METRICS, "target_fs", *VIEWS[1:])
    for name in ("all", "reference", "challenge"):
        selected = [r for r in data if name == "all" or r[name]]
        require(len(selected) == (765 if name == "all" else 51), "pair denominator")
        row = {}
        for x, y in itertools.combinations(metrics, 2):
            result = direction_counts(selected, x, y)
            if y == "target_fs":
                rev = [r for r in selected if r[x] * r[y] < 0]
                stable = [r for r in rev if all(r[x] * r[v] < 0 for v in VIEWS)]

                def strong(r, metric):
                    m = placements[r["task"]]
                    return abs(r[metric]) * 100 > min(
                        m[r[k]][metric] for k in ("first", "second")
                    )

                result.update(
                    reversed_all_views=len(stable),
                    both_over_one_percent_all_views=sum(
                        all(strong(r, key) for key in (x, *VIEWS)) for r in stable
                    ),
                )
            row[x + "__" + y] = result
        table[name] = row
    return table


def choose(first, last):
    decisions = {m: m for m in METHODS}
    decisions.update(first["pick"])
    for k in POLICIES:
        decisions[k] = last[k][0]
    require(
        set(decisions)
        == set(METHODS) | set(POLICIES) | {"ticks", "depth", "lut", "fpga", "ideal"},
        "missing policy",
    )
    return decisions


def populate():
    predict.verify_before("right")
    pool = predict.inputs()
    left = predict.add_side(pool, "left")
    right = predict.add_side(pool, "right")
    frames = {s: binding.reduced(s) for s in binding.STAGES}
    frozen = {
        s: json.loads((DATA / ("before-" + s + ".json")).read_bytes())
        for s in ("left", "right")
    }
    previous = frames["prepare"]
    flags = Counter()
    warnings = Counter()
    for i, (t, m) in enumerate(p.JOBS):
        row = pool[t][m]
        prev = previous[i]
        saved = frozen["right"]["features"][t][m]
        require(
            saved
            == {k: row[k] for k in saved if k != "corrected_fs"}
            | {"corrected_fs": saved["corrected_fs"]},
            "wrong score inputs",
        )
        row.update(
            target_fs=max(row["left_tt"], row["right_tt"]),
            corrected_fs=saved["corrected_fs"],
            rtl=prev["rtl"],
            mapped=prev["mapped"],
            mapped_limits=prev["ideal"]["limit_violations"],
            primary_eligible=int(
                all(frames[s][i][s]["eligible"] for s in ("left", "right"))
            ),
            fully_qualified=int(left[t, m] and right[t, m]),
        )
        for side in ("left", "right"):
            entry = frames[side][i][side]
            for warn in entry["warnings"]:
                warnings[warn] += 1
            for k in ("nets", "cells", "drc", "antenna", "cap_af"):
                row[side + "_" + k] = entry[k]
            row[side + "_primary_eligible"] = int(entry["eligible"])
            row[side + "_fully_qualified"] = int(
                (left if side == "left" else right)[t, m]
            )
            row[side + "_limits"] = sum(
                v["limit_violations"] for v in entry["views"].values()
            )
            flags["primary_eligible"] += int(entry["eligible"])
            flags["fully_qualified"] += int((left if side == "left" else right)[t, m])
            flags["post_route_limit_flags"] += row[side + "_limits"]
            flags["post_route_nets"] += entry["nets"]
            flags["drc"] += entry["drc"]
            flags["antenna"] += entry["antenna"]
        flags["pre_route_flags"] += row["mapped_limits"]
        flags["pre_route_designs_with_flags"] += int(row["mapped_limits"] > 0)
    flags["unique_rtl"] = len({r["rtl"] for r in previous})
    flags["unique_mapped"] = len({r["mapped"] for r in previous})
    return pool, frozen, dict(flags), dict(warnings)


def qualification(rows):
    values = list(rows)
    require(
        values
        and all(
            v["primary_eligible"] in (0, 1)
            and v["fully_qualified"] in (0, 1)
            and v["fully_qualified"] <= v["primary_eligible"]
            for v in values
        ),
        "screen fields",
    )
    if not all(v["primary_eligible"] for v in values):
        return "diagnostic_failed_primary"
    if not all(v["fully_qualified"] for v in values):
        return "diagnostic_failed_additional"
    return "qualified_model"


def analyze(pool, frozen):
    decisions = []
    scores = defaultdict(list)
    actual = []
    budgets = []
    contrasts = []
    certs = {}
    for task, group in pool.items():
        first = frozen["left"]["decisions"][task]
        last = frozen["right"]["decisions"][task]
        certs[task], table = cert(task, group, last)
        status = qualification(group.values())
        certs[task]["task_status"] = status
        budgets += [dict(x, task_status=status) for x in table]
        contrasts.extend(
            dict(x, task_status=status)
            for x in pairs(task, group, first["comparisons"])
        )
        best = certs[task]["complete"]["best_fs"]
        for m, r in group.items():
            actual.append({"task": task, "method": m, "task_status": status, **r})
        choices = choose(first, last)
        for name, m in choices.items():
            value = group[m]["target_fs"]
            loss = percentage(value - best, best)
            scores[name].append(loss)
            decisions.append(
                {
                    "task": task,
                    "rule": name,
                    "task_status": status,
                    "chosen": m,
                    "period_fs": value,
                    "best_fs": best,
                    "loss_fs": value - best,
                    "regret_pct": number(loss),
                }
            )
    summary = {
        "rules": {},
        "contrasts": {},
        "budget": {},
        "orders": ranks(contrasts, pool),
        "status": qualification(actual),
        "task_status": dict(Counter(c["task_status"] for c in certs.values())),
    }
    for k, v in scores.items():
        summary["rules"][k] = {
            "best": v.count(0),
            "mean_pct": number(mean(v)),
            "worst_pct": number(max(v)),
        }
    for a, b in CONTRASTS:
        summary["contrasts"][a + "_minus_" + b] = contrast(scores[a], scores[b])
    for policy in POLICIES:
        trajectory = []
        for count in range(7):
            results = [
                r for r in budgets if r["priority"] == policy and r["budget"] == count
            ]
            require(len(results) == 51, "incomplete resource grid")
            loss = [
                percentage(z["period_fs"] - z["best_fs"], z["best_fs"]) for z in results
            ]
            trajectory.append(
                {
                    "additional_budget": count,
                    "calls": sum(x["calls"] for x in results),
                    "mean_pct": number(mean(loss)),
                    "worst_pct": number(max(loss)),
                    "best": loss.count(0),
                    "certified": sum(x["certified"] for x in results),
                    "robust": sum(x["strict"] for x in results),
                }
            )
        summary["budget"][policy] = trajectory
    summary["minimum_calls"] = sum(k["complete"]["minimum"] for k in certs.values())
    summary["lower_bound"] = sum(k["complete"]["lower_bound"] for k in certs.values())
    summary["full_unique_robust"] = sum(
        k["complete"]["strict_minimum"] is not None for k in certs.values()
    )
    summary["ranking_switches"] = sum(
        v["baseline"][0] != v["learned"][0]
        for v in frozen["right"]["decisions"].values()
    )
    return summary, {
        "certificates.json": encoded(certs),
        "placements.csv": binary(actual),
        "decisions.csv": binary(decisions),
        "pairs.csv": binary(contrasts),
        "budgets.csv": binary(budgets),
    }


def run(dest=None):
    checksum = analysis_lock.check(history=bool(dest))
    pool, frozen, flags, warnings = populate()
    summary, files = analyze(pool, frozen)
    summary.update(
        schema="mirror-results-1",
        study="asic_model",
        device_tested=False,
        authorization=False,
        scripts={n: p.hashfile(p.BASE / n) for n in ("score.py", "budget.py")},
        locks={
            s: p.hashfile(p.DATA / ("before-" + s + ".json")) for s in ("left", "right")
        },
        right_digest=p.hashfile(p.DATA / "right.json"),
        programs=306,
        task_count=51,
        analysis_digest=checksum,
        primary_eligible=flags["primary_eligible"] == 612,
        diagnostic_only=summary["status"] != "qualified_model",
        checks=flags,
        warnings=warnings,
        all_qualified=flags["fully_qualified"] == 612,
        counterfactual=True,
    )
    files["scores.json"] = encoded(summary)
    if dest:
        dest.mkdir(parents=True, exist_ok=False)
    for name, blob in files.items():
        if dest:
            with (dest / name).open("xb") as stream:
                stream.write(blob)
        else:
            require((p.DATA / name).read_bytes() == blob, "changed results " + name)
    print("SCORES", binding.sha(files["scores.json"]), summary["all_qualified"])
    print("Cost contrasts", summary["contrasts"])
    print(
        "Calls",
        summary["minimum_calls"],
        {k: v[-1] for k, v in summary["budget"].items()},
    )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="fresh directory for scores")
    run(parser.parse_args().out)
