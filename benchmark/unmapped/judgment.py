"""Evaluate the registered rule on tasks. No model fitting or tool calls."""

import itertools
import math
import random
from collections import Counter
from fractions import Fraction
from functools import lru_cache

import rewrite as r
from rewrite import require

METHODS = r.METHODS
FORECAST = ("ticks", "depth", "lut", "route_ps", "mapped_fs")
READOUT = ("left", "right", "target")
VIEWS = ("tt", "ff", "ss")
POLICIES = (*METHODS, *FORECAST)
CONTRAST = ("analytic", "signed", "mapped_fs")
CLASSES = ("same", "reversed", "first_tied", "second_tied", "both_tied", "missing")


def average(x):
    return math.fsum(x) / len(x) if x else None


def timing(q):
    """The small endpoint table is sufficient to recover both constraints."""
    setup = q["setup_slack_fs"]
    hold = q["hold_slack_fs"]
    require(
        len(setup) == len(hold) == 8
        and all(type(x) is int for x in setup + hold)
        and q["period_fs"] == 20_000_000 - min(setup) > 0
        and q["hold_fs"] == min(hold)
        and type(q["limit_violations"]) is int
        and q["limit_violations"] >= 0,
        "endpoint inventory",
    )
    for end, slacks in (("setup_path", setup), ("hold_path", hold)):
        src, idx = q[end]
        require(
            src in {f"bank{u}{k}" for u in "AB" for k in range(8)}
            and type(idx) is int
            and 0 <= idx < 8
            and slacks[idx] == min(slacks),
            "critical bit",
        )


def qualify(row):
    g = row["connectivity"]
    require(
        row["nets"] == g["nets"] > 0
        and g["nodes"] >= g["terminals"] >= 2 * g["nets"]
        and g["resistors"] > 0
        and row["cells"] > 0
        and row["cap_af"] > 0
        and type(row["antenna"]) is type(row["drc"]) is int
        and min(row["antenna"], row["drc"]) >= 0
        and set(row["views"]) == set(VIEWS),
        "placement inventory",
    )
    issues = [k for k in ("drc", "antenna") if row[k]] + [
        k for k in ("different_pins", "disconnected", "sta_exceptions") if g[k]
    ]
    for corner in VIEWS:
        q = row["views"][corner]
        timing(q)
        flags = {
            "setup": min(q["setup_slack_fs"]) < 0,
            "hold": q["hold_fs"] < 0,
            "electrical": q["limit_violations"] != 0,
            "checks": q["missing_checks"] is not False,
            "annotation": q["signal_annotation"] is not True,
        }
        issues.extend(corner + "_" + k for k, v in flags.items() if v)
    if not issues:
        require(row["eligible"] is True, "conflicting timing flags")
    elif row["eligible"] is not True:
        issues.append("ineligible")
    return issues


def describe(ideal, ice, placed):
    """Never discard raw outcomes. Suppress the target for a failed side."""
    timing(ideal["ideal"])
    obj = {
        "rtl": ideal["rtl"],
        "mapped": ideal["mapped"],
        "fpga": ice["netlist_sha256"],
        "mapped_limits": ideal["ideal"]["limit_violations"],
        "mapped_fs": ideal["ideal"]["period_fs"],
        **{
            k: ice[k]
            for k in ("ticks", "depth", "lut", "route_ps", "adders", "gates", "carry")
        },
    }
    for side in ("left", "right"):
        item = placed.get(side)
        if item is None:
            obj.update({side: None, side + "_issues": ["missing"]})
            continue
        require(
            {k: v for k, v in item.items() if k != side} == ideal, "mapped graph drift"
        )
        run = item[side]
        if "missing" in run:
            require(
                set(run) == {"missing", "reason", "archive_sha256"}
                and run["missing"] is True
                and isinstance(run["reason"], str)
                and run["reason"].strip()
                and len(run["archive_sha256"]) == 64,
                "missing diagnosis",
            )
            obj[side] = None
            obj[side + "_issues"] = ["failed"]
            obj[side + "_failure"] = run
            continue
        flags = qualify(run)
        for view in VIEWS:
            obj[side + "_" + view] = run["views"][view]["period_fs"]
        obj[side + "_issues"] = flags
        obj[side] = obj[side + "_tt"] if not flags else None
        for key in ("cap_af", "nets", "cells", "warnings", "drc", "antenna"):
            obj[side + "_" + key] = run[key]
    a, b = obj["left"], obj["right"]
    obj["target"] = max(a, b) if None not in (a, b) else None
    return obj


def winners(panel):
    require(set(panel) == set(METHODS), "missing labels")
    choices = {m: m for m in METHODS}
    for k in FORECAST:
        col = [panel[m][k] for m in METHODS]
        require(all(type(v) is int and v > 0 for v in col), "nonpositive forecast")
        choices[k] = METHODS[col.index(min(col))]
    return choices


def single(panel, choice):
    vals = {m: o["target"] for m, o in panel.items()}
    valid = [v for v in vals.values() if v is not None]
    require(all(type(v) is int and v > 0 for v in valid), "nonpositive observed period")
    best = min(valid, default=None)
    complete = len(valid) == len(vals)
    picks = {k: vals[m] for k, m in choice.items()}
    observed = {
        k: 100 * Fraction(v - best, best) if v is not None else None
        for k, v in picks.items()
    }
    return {
        "observed": picks,
        "complete": complete,
        "best_available_fs": best,
        "floor": {k: (v if v is not None else Fraction()) for k, v in observed.items()},
        "regret": {k: (v if complete else None) for k, v in observed.items()},
    }


def pair(a, b, c, d):
    """Relative order of (a,b) versus (c,d), with explicit tie populations."""
    if None in (a, b, c, d):
        return "missing"
    if a == b:
        return "both_tied" if c == d else "first_tied"
    if c == d:
        return "second_tied"
    return "same" if (a - b) * (c - d) > 0 else "reversed"


def reversals(tables):
    report = {}
    fields = FORECAST + READOUT
    labels = [(i, j) for i, j in itertools.combinations(METHODS, 2)]
    for x, y in itertools.combinations(fields, 2):
        counts = Counter(
            pair(q[m][x], q[n][x], q[m][y], q[n][y]) for q in tables for m, n in labels
        )
        strict = counts["same"] + counts["reversed"]
        total = len(labels) * len(tables)
        require(sum(counts.values()) == total, "incomplete pairs")
        report[x + "_vs_" + y] = {
            **{k: counts[k] for k in CLASSES},
            "strict": strict,
            "total": total,
            "share_strict": counts["reversed"] / strict if strict else None,
        }
    return report


@lru_cache(2)
def samples(n):
    rand = random.Random(41007)
    return tuple(bytes(rand.randrange(n) for _ in range(n)) for _ in range(10_000))


def summarize(contrasts):
    n = len(contrasts)
    if n == 0:
        return None
    v = [float(x) for x in contrasts]
    distribution = sorted(math.fsum(v[j] for j in draw) / n for draw in samples(n))
    # Sign counts are based on exact integer or rational comparisons.
    loo = [average(v[:i] + v[i + 1 :]) for i in range(n)] if n > 1 else []
    return {
        "mean": average(v),
        "leave_one_out": [min(loo), max(loo)] if loo else None,
        "paired_percentile_95": [distribution[249], distribution[9749]],
        "wins": sum(x < 0 for x in contrasts),
        "ties": sum(x == 0 for x in contrasts),
        "losses": sum(x > 0 for x in contrasts),
        "n": n,
    }


def evaluate(items):
    usable = [item for item in items if item["complete"]]
    n = len(items)
    require(n, "empty sample")
    all_known = len(usable) == n
    policies = {}
    for label in POLICIES:
        scores = [entry["regret"][label] for entry in usable]
        diag = {
            "mean_regret_pct": average(scores),
            "max_regret_pct": float(max(scores)) if scores else None,
            "best_including_ties": scores.count(0),
        }
        policies[label] = {
            "complete_cases": diag,
            "full_mean_regret_pct": diag["mean_regret_pct"] if all_known else None,
            "mean_lower_bound_pct": average([item["floor"][label] for item in items]),
            "observed_choices": sum(
                item["observed"][label] is not None for item in items
            ),
        }
    contrasts = {}
    for baseline in CONTRAST:
        diffs = [q["regret"]["learned"] - q["regret"][baseline] for q in usable]
        summary = summarize(diffs)
        matched = {}
        for q in items:
            a, b = (q["observed"][k] for k in ("learned", baseline))
            if a is not None and b is not None:
                matched[q["task"]] = a - b
        missing = n - len(matched)
        raw = list(matched.values())

        def bounds(num, gap=missing):
            return [num, num + gap]

        contrasts[baseline] = {
            "complete_cases": summary,
            "full_mean_pp": summary["mean"] if all_known else None,
            "observed_delta_fs": matched,
            "matched_mean_fs": average(raw),
            "wins_possible": bounds(sum(d < 0 for d in raw)),
            "losses_possible": bounds(sum(d > 0 for d in raw)),
            "ties_possible": bounds(raw.count(0)),
            "missing_selected_pairs": missing,
        }
    return {
        "tasks": n,
        "complete": len(usable),
        "incomplete": [k["task"] for k in items if not k["complete"]],
        "policies": policies,
        "learned_minus": contrasts,
    }


def estimates(panel, prior):
    out = {}
    ref = panel["signed"]["target"]
    for k in ("analytic", "learned", "joint"):
        e = prior["choice"][k]
        cost = panel[k]["target"]
        actual = math.log(cost / ref) if None not in (cost, ref) else None
        prediction = e["estimate"] / 1e6
        out[k] = {
            "prediction": prediction,
            "same_source_as_signed": panel[k]["rtl"] == panel["signed"]["rtl"],
            "clipped": e["clipped"],
            "actual": actual,
            "error": prediction - actual if actual is not None else None,
        }
    return out


def population(frame):
    ordinary = r.order()[:24]
    require(set(frame["eligibility"]) == set(r.FRAME), "incomplete frame")
    stress = sorted(
        set(r.FRAME) - set(ordinary), key=lambda k: (-frame["eligibility"][k]["gap"], k)
    )[:8]
    require(
        frame["sample"] == ordinary and frame["stress"] == stress,
        "cohort omitted, reordered or pooled",
    )
    return {"sample": ordinary, "stress": stress}


def check_aliases(rows, ice):
    by_source = {}
    missing = []
    for (task, m), ref in rows["prepare"].items():
        key = (task, ref["rtl"])
        groups = by_source.setdefault(key, {})
        for stage, entry in {
            "fpga": ice[task, m],
            **{k: v[task, m] for k, v in rows.items()},
        }.items():
            if stage in ("left", "right") and entry[stage].get("missing") is True:
                missing.append([task, m, stage])
                continue
            body = {k: v for k, v in entry.items() if k not in ("task", "method")}
            require(
                groups.setdefault(stage, body) == body,
                f"equal source drift in {stage} for {task}/{m}",
            )
    return {"unique_sources": len(by_source), "unobserved": missing}


def score(cohort, tables, frame, forecast):
    groups = population(frame)
    require(cohort in groups, "unregistered cohort")
    keys = groups[cohort]
    prior = frame["eligibility"]
    require(
        set(tables) == set(forecast) == set(groups["sample"] + groups["stress"]),
        "task coverage",
    )
    details = {}
    rows = []
    unique = {k: 0 for k in ("rtl", "mapped", "fpga")}
    eligible_maps = 0
    disagreements = Counter()
    for t in keys:
        panel = tables[t]
        picks = winners(panel)
        require(
            picks == {**{m: m for m in METHODS}, **forecast[t]["pick"]}
            and all(
                panel[m][k] == forecast[t]["cost"][k][m]
                for k in FORECAST
                for m in METHODS
            ),
            "prediction drift",
        )
        for label in unique:
            num = len({panel[m][label] for m in METHODS})
            unique[label] += num
            disagreements[label] += int(
                panel["learned"][label] != panel["analytic"][label]
            )
        row = single(panel, picks)
        rows.append({"task": t, **row})
        mapped = all(panel[m]["mapped_limits"] == 0 for m in METHODS)
        eligible_maps += int(row["complete"] and mapped)
        details[t] = {
            "pick": picks,
            "complete": row["complete"],
            "best_available_fs": row["best_available_fs"],
            "all_mapped_limits_clear": mapped,
            "regret_pct": {
                k: (None if v is None else float(v)) for k, v in row["regret"].items()
            },
            "calibration": estimates(panel, prior[t]),
        }
    residuals = {}
    for name in ("analytic", "learned", "joint"):
        log = [d["calibration"][name] for d in details.values()]
        err = [x["error"] for x in log if x["error"] is not None]
        distinct = [
            q["error"]
            for q in log
            if not q["same_source_as_signed"] and q["error"] is not None
        ]
        residuals[name] = {
            "same_source_as_signed": sum(i["same_source_as_signed"] for i in log),
            "excluding_signed_aliases": {
                "observed": len(distinct),
                "mean_prediction_minus_actual": average(distinct),
                "mae_log_ratio": average([abs(v) for v in distinct]),
            },
            "clipped": sum(bool(i["clipped"]) for i in log),
            "observed": len(err),
            "mean_prediction_minus_actual": average(err),
            "mae_log_ratio": average([abs(x) for x in err]),
        }
    return {
        **evaluate(rows),
        "per_task": details,
        "decisions": reversals([tables[t] for t in keys]),
        "all_mapped_and_layout_limits_clear": eligible_maps,
        "unique_within_tasks": unique,
        "learned_analytic_different": dict(disagreements),
        "log_ratio_to_signed": residuals,
    }
