"""Finite paired comparisons for the registered trial, with exact sensitivity."""

import argparse
import json
from collections import Counter
from fractions import Fraction as Q
from itertools import combinations

from . import evidence, forecast, issue
from . import fixed as f
from .fixed import check, sha

EPS = 25_000
VIEWS = ("tt", "ff", "ss")
FIXTURES = ("left", "right")
SIGNS = (-1, 0, 1)


def sign(n):
    return int(n > 0) - int(n < 0)


def pct(q):
    return None if q is None else round(100 * float(q), 9)


def avg(items):
    return sum(items, Q(0)) / len(items) if items else None


def digest(q):
    return {"num": q.numerator, "den": q.denominator, "percent": pct(q)}


def delta(p, z, other):
    return Q(p - z, min(p, z, *other))


def extremes(scores, m="quantized", z="zero", eps=EPS):
    """Attainable box extremes under independent perturbations to each label."""
    check(
        m != z
        and m in scores
        and z in scores
        and type(eps) is int
        and eps >= 0
        and all(type(k) is int and k > eps for k in scores.values()),
        "invalid period or perturbation",
    )
    other = [u for k, u in scores.items() if k not in (m, z)]

    def end(direction):
        x = direction * eps
        p, b = scores[m] + x, scores[z] - x
        return delta(p, b, [k - x * sign(p - b) for k in other])

    return end(-1), end(1)


def errors(route):
    bad = set()
    for k in ("drc", "antenna"):
        if route[k]:
            bad.add(k)
    for k in ("different_pins", "disconnected", "sta_exceptions"):
        if route["connectivity"][k]:
            bad.add(k)
    for c in VIEWS:
        r = route["views"][c]
        for key, fail in (
            ("annotation", not r["signal_annotation"]),
            ("missing", r["missing_checks"]),
            ("setup", min(r["setup_slack_fs"]) < 0),
            ("hold", r["hold_fs"] < 0),
            ("electrical", r["limit_violations"] > 0),
        ):
            if fail:
                bad.add(c + "_" + key)
    return sorted(bad)


def assembled(t, pre, record, layouts):
    value = pre["orders"][t]
    table = {}
    for m in f.LABELS:
        r = value["inputs"][m]
        before = record["asic"][t, m]
        views = {k: layouts[k]["asic"][t, m][k] for k in FIXTURES}
        side = {k: views[k]["views"]["tt"]["period_fs"] for k in FIXTURES}
        load = {
            c: max(v["views"][c]["period_fs"] for v in views.values()) for c in VIEWS
        }
        t0 = value["values"][m]
        check(
            r["rtl"] == before["rtl"]
            and r["mapped"] == before["mapped"]
            and before["ideal"]["period_fs"] == t0["ideal_fs"],
            "forecast inputs",
        )
        e = {k: errors(v) for k, v in views.items()}
        table[m] = {
            **r,
            **t0,
            **side,
            **load,
            "pre_limits": before["ideal"]["limit_violations"],
            "errors": e,
            "qualified": not any(e.values()),
            "extracted_af": {k: v["cap_af"] for k, v in views.items()},
            "minimum_hold_fs": min(
                q["hold_fs"] for v in views.values() for q in v["views"].values()
            ),
            "routed_netlists": {k: v["net_sha256"] for k, v in views.items()},
            "fpga_seeds_ps": [
                record["ice"][t, m]["seed_" + s + "_ps"] for s in evidence.SEEDS
            ],
        }
    return table


def transition(pairs):
    c = Counter(pairs)
    return {
        "from_minus_zero_plus": [[c[x, y] for y in SIGNS] for x in SIGNS],
        "total": sum(c.values()),
        "flips": c[1, -1] + c[-1, 1],
        "agree_strict": c[1, 1] + c[-1, -1],
        "ties": sum(v for (x, y), v in c.items() if not x * y),
    }


def changes(rows, methods):
    result = {}
    for old, new in (
        ("ticks", "fpga_ps"),
        ("ticks", "ideal_fs"),
        ("ticks", "tt"),
        ("fpga_ps", "ideal_fs"),
        ("fpga_ps", "tt"),
        ("ideal_fs", "tt"),
        ("left", "right"),
        ("tt", "ff"),
        ("tt", "ss"),
    ):
        pairs = []
        for row in rows:
            for a, b in methods:
                pairs.append(
                    (sign(row[a][old] - row[b][old]), sign(row[a][new] - row[b][new]))
                )
        result[old + "_to_" + new] = transition(pairs)
    return result


def ranks(rows, target, choices):
    result = {}
    for policy in (*f.LABELS, *forecast.SELECTORS):
        losses = []
        eligible = []
        for r, opt in zip(rows, choices, strict=True):
            k = opt.get(policy, policy)
            u = min(s[target] for s in r.values())
            losses.append(Q(r[k][target] - u, u))
            if r[k]["qualified"]:
                best = min(s[target] for s in r.values() if s["qualified"])
                eligible.append(Q(r[k][target] - best, best))
        result[policy] = {
            "wins_including_ties": losses.count(0),
            "mean_pct": pct(avg(losses)),
            "max_pct": pct(max(losses)),
            "eligible": len(eligible),
            "eligible_mean_pct": pct(avg(eligible)),
            "eligible_max_pct": pct(max(eligible, default=None)),
        }
    return result


def compare(rows, target, m="quantized", z="zero"):
    check(len(rows) > 1, "paired sample")
    diffs = []
    bounds = []
    counts = Counter()
    stable = Counter()
    for r in rows:
        d = {k: v[target] for k, v in r.items()}
        gap = d[m] - d[z]
        diffs.append(Q(gap, min(d.values())))
        bounds.append(extremes(d, m, z))
        counts[sign(gap)] += 1
        stable[sign(gap) if abs(gap) > 2 * EPS else 0] += 1
    tot = sum(diffs)
    omitted = [(tot - q) / (len(diffs) - 1) for q in diffs]
    lo, hi = map(avg, zip(*bounds, strict=True))
    point = avg(diffs)
    check(lo <= point <= hi, "sample and sensitivity")
    return {
        "labels": [m, z],
        "n": len(rows),
        "wins_ties_losses": [counts[k] for k in SIGNS],
        "stable_wins_ambiguous_losses": [stable[k] for k in SIGNS],
        "mean_difference": digest(point),
        "box_difference": [digest(lo), digest(hi)],
        "leave_one_out": [digest(min(omitted)), digest(max(omitted))],
    }


def best_control(rows, menu):
    def loss(key):
        return sum(Q(r[key]["tt"], min(v["tt"] for v in r.values())) for r in rows)

    return min(menu, key=loss)


def group(tasks, table, pre):
    rows = [table[t] for t in tasks]
    choices = [pre["orders"][t]["choice"] for t in tasks]
    cmp = {k: compare(rows, k) for k in (*VIEWS, *FIXTURES)}
    orders = changes(rows, [("quantized", "zero")])
    candidates = ("rtl", "mapped", "generic_cone", "ice_netlist")
    unique = {k: sum(len({v[k] for v in r.values()}) for r in rows) for k in candidates}
    issues = Counter(
        reason
        for r in rows
        for v in r.values()
        for a in v["errors"].values()
        for reason in a
    )
    return {
        "n": len(tasks),
        "labels": len(rows) * len(f.LABELS),
        "distinct": unique,
        "placements": len(rows) * len(f.LABELS) * 2,
        "flags_by_route": dict(issues),
        "eligible_method_tasks": sum(v["qualified"] for r in rows for v in r.values()),
        "eligible_tasks": sum(any(v["qualified"] for v in r.values()) for r in rows),
        "pre_limits": sum(bool(v["pre_limits"]) for r in rows for v in r.values()),
        "pre_limits_resolved": sum(
            bool(v["pre_limits"])
            and not any(
                e.endswith("_electrical") for side in v["errors"].values() for e in side
            )
            for r in rows
            for v in r.values()
        ),
        "retrospective_four": best_control(rows, forecast.CONVENTIONAL),
        "retrospective_three": best_control(rows, forecast.CONVENTIONAL[:3]),
        "int8_minus_zero": cmp,
        "order_changes": orders,
        "all_pairs": changes(rows, list(combinations(f.LABELS, 2))),
        "int8_minus_float": compare(rows, "tt", "quantized", "float"),
        "scores": {k: ranks(rows, k, choices) for k in (*VIEWS, *FIXTURES)},
    }


def alternate(table, record, layouts):
    t, m = evidence.CONTROL
    x = table[t][m]
    cube = {s: layouts[s]["other_asic"][s] for s in FIXTURES}
    y = {s: v["views"]["tt"]["period_fs"] for s, v in cube.items()}
    return {
        "task": t,
        "method": m,
        "identical_mapped_bytes": record["other_asic"]["mapped"] == x["mapped"],
        "identical_ideal_period": record["other_asic"]["ideal"]["period_fs"]
        == x["ideal_fs"],
        "same_fpga_estimate": record["other_ice"]["route_ps"] == x["fpga_ps"],
        "identical_routes": {
            s: v["net_sha256"] == x["routed_netlists"][s] for s, v in cube.items()
        },
        "same_eligibility": all(errors(cube[s]) == x["errors"][s] for s in FIXTURES),
        "differences_fs": {s: p - x[s] for s, p in y.items()},
        "difference_to_max_fs": max(y.values()) - x["tt"],
        "primary": False,
    }


def score(data, pre, record, layouts):
    table = {t: assembled(t, pre, record, layouts) for t in data["issued"]}
    counts = {k: group(v, table, pre) for k, v in data["draw"].items()}
    sample = counts["sample"]
    check(sample["n"] == 16 and sample["placements"] == 224, "incomplete primary")
    effect = sample["int8_minus_zero"]["tt"]["mean_difference"]
    reversals = sample["order_changes"]["ideal_fs_to_tt"]["flips"]
    return {
        "protocol": f.PLAN,
        "prediction": sha(f.clean(pre)),
        "physical": False,
        "approved": False,
        "evidence": "asic_model",
        "unit": "fs unless explicitly ps, ticks or percent",
        "sample_lower_mean_regret_for_quantized": effect["num"] < 0,
        "sample_strict_ideal_to_routed_reversal": reversals > 0,
        "summary": counts,
        "separate": alternate(table, record, layouts),
        "commits": {s: v["provenance"]["pin"] for s, v in layouts.items()},
        "tasks": table,
    }


def run(save=False, raw=False, fetch=False):
    data = issue.read()
    record = evidence.read(data, "prepare", raw=raw, fetch=fetch)
    pre = forecast.verify(data, preparation=record)
    routes = {s: evidence.read(data, s, record, raw, fetch) for s in FIXTURES}
    report = score(data, pre, record, routes)
    dest = f.HERE / "verdict.json"
    if save:
        with dest.open("xb") as w:
            w.write(f.clean(report))
    check(dest.read_bytes() == f.clean(report), "nonreproducible verdict")
    for k, g in report["summary"].items():
        z = g["int8_minus_zero"]["tt"]
        print(
            k,
            z["wins_ties_losses"],
            z["mean_difference"]["percent"],
            g["order_changes"]["ideal_fs_to_tt"]["flips"],
            flush=True,
        )
    print(json.dumps(report["separate"], sort_keys=True))
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--save", action="store_true")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    opt = cli.parse_args()
    run(opt.save, opt.raw, opt.fetch)
