"""Evaluate fixed vectors and selections, keeping all 18 assigned settings."""

from fractions import Fraction as F
from itertools import pairwise

from manufacturing.records import require

from ..capture.assess import eligible
from . import protocol as p


def trial(case, c, key, hist, calls):
    info = case["corner"][c]
    runs = {m: hist["controls_and_probe"][m] for m in ("wide", "initial")}
    for label, mode in (("center", key), ("fine", key + "-fine")):
        if mode in calls:
            runs[label] = calls[mode]
    graded = eligible(case, c, runs)
    target = info["bits"]["target"]
    out = {
        "qualification": graded,
        "target": target,
        "spacing_ps": info["conditions"][key]["period_ps"],
        "failed_digital": info["conditions"][key]["failed"],
        "actual": None,
        "success": False,
        "split": False,
        "predicted": info["forecasts"][key],
        "from_observed": None,
        "arrival_error_twice_fs": None,
    }
    if not graded["eligible"]:
        return out
    actual = graded["bits"]
    require(
        len(actual) == 4 and all(type(x) is int and x in (0, 1) for x in actual),
        "invalid readout",
    )
    observed = [round(x * 1000) for x in runs["center"]["arrival_relative_ps"]]
    period = F(out["spacing_ps"]) * 1000
    error = [
        2 * (F(*old) - period - new)
        for old, new in zip(info["arrival_fs"], observed, strict=True)
    ]
    require(all(v.denominator == 1 for v in error), "nonintegral half fs")
    out.update(
        actual=actual,
        success=target == actual,
        split=actual[0] != actual[1] or actual[2] != actual[3],
        from_observed={
            name: p.predict(observed, F(0), F(*guard), case["old"], case["new"])
            for name, guard in info["guards_fs"].items()
        },
        arrival_error_twice_fs=[int(v) for v in error],
    )
    return out


def classify(rows, method, field="predicted"):
    totals = {
        "correct_vectors": 0,
        "correct_bits": 0,
        "incorrect_old": 0,
        "incorrect_new": 0,
        "unqualified_bits": 0,
        "by_corner": {c: 0 for c in p.VIEWS},
    }
    hits = {}
    for tag, r in rows.items():
        _, c, _ = tag.split("/")
        actual = r["actual"]
        if actual is None:
            totals["unqualified_bits"] += 4
            hits[tag] = False
            continue
        forecast = r[field][method]
        require(
            len(forecast) == len(actual) == 4
            and all(bit in (0, 1) for bit in forecast),
            "malformed vector",
        )
        hits[tag] = actual == forecast
        totals["correct_vectors"] += int(hits[tag])
        totals["by_corner"][c] += int(hits[tag])
        for obs, pred in zip(actual, forecast, strict=True):
            if obs == pred:
                totals["correct_bits"] += 1
            elif pred == r["target"][0]:
                totals["incorrect_old"] += 1
            else:
                totals["incorrect_new"] += 1
    require(
        sum(
            totals[k]
            for k in (
                "correct_bits",
                "incorrect_old",
                "incorrect_new",
                "unqualified_bits",
            )
        )
        == 72,
        "bit denominator",
    )
    return {**totals, "vector_hits": hits}


def selections(rows, book, development):
    policies = {m: {} for m in (*p.LEARNED, *p.HEADROOM, "midpoint")}
    for s, case in book["cases"].items():
        for c, info in case["corner"].items():
            cell = s + "/" + c
            tested = {k: rows[cell + "/" + k] for k in p.HEADROOM}
            ref = development["midpoint"][cell]
            require(
                ref["eligible"] and ref["success"] and not ref["prediction"]["failed"],
                "unqualified comparator",
            )
            tested["midpoint"] = {
                "success": True,
                "spacing_ps": info["reference_ps"],
                "failed_digital": [],
            }
            best = min(F(v["spacing_ps"]) for v in tested.values() if v["success"])
            for name, results in policies.items():
                key = info["choices"].get(name, name)
                record = tested[key] if key else None
                ok = record is not None and record["success"]
                selected = F(record["spacing_ps"]) if key else None
                cost = 2000 * (selected - best) if ok else None
                require(
                    not ok or cost.denominator == 1 and cost >= 0,
                    "bad reference spacing",
                )
                results[cell] = {
                    "choice": key,
                    "success": ok,
                    "guarded": bool(key and not record["failed_digital"]),
                    "period_ps": record["spacing_ps"] if key else None,
                    "shortest_ps": p.src.decimal_ps(1000 * best),
                    "excess_twice_fs": int(cost) if ok else None,
                }
    summary = {}
    for name, table in policies.items():
        successes = sum(v["success"] for v in table.values())
        summary[name] = {
            "successes_of_6": successes,
            "abstained": sum(v["choice"] is None for v in table.values()),
            "guarded": sum(v["guarded"] for v in table.values()),
            "mean_excess_ps": sum(v["excess_twice_fs"] for v in table.values()) / 12000
            if successes == 6
            else None,
            "decisions": table,
        }
    return summary


def changes(rows, book, development):
    """Give adjacent observed changes only. An unavailable point breaks a bracket."""
    output = {}
    for name, case in book["cases"].items():
        for c, info in case["corner"].items():
            k = name + "/" + c
            grid = {
                q: (rows[k + "/" + q]["spacing_ps"], rows[k + "/" + q]["actual"])
                for q in p.HEADROOM
            }
            grid["midpoint"] = info["reference_ps"], development["midpoint"][k]["bits"]
            points = sorted(grid.values(), key=lambda pair: F(pair[0]))
            require(len({F(pair[0]) for pair in points}) == 4, "repeated time")
            flips = []
            for lane in range(4):
                for (t, a), (u, b) in pairwise(points):
                    if a is not None and b is not None and a[lane] != b[lane]:
                        flips.append(
                            {
                                "lane": case["lanes"][lane],
                                "from_ps": t,
                                "to_ps": u,
                                "old_to_new": a[lane] == case["old"],
                            }
                        )
            known = [v for _, v in points if v is not None]
            reversals = [
                case["lanes"][i]
                for i in range(4)
                if any(
                    a[i] == case["new"] and b[i] == case["old"]
                    for a, b in pairwise(known)
                )
            ]
            output[k] = {
                "adjacent_changes": flips,
                "nonmonotone_lanes": reversals,
                "unavailable": sum(v is None for _, v in points),
            }
    return output


def score(calls, book, development):
    planned = {f"{c}/{m}" for c in p.VIEWS for m in p.CONDITIONS}
    require(
        calls.keys() <= planned
        and all(set(g) == set(p.STIMULI) for g in calls.values()),
        "unregistered cell",
    )
    table = {}
    for name, case in book["cases"].items():
        for c in p.VIEWS:
            cell = name + "/" + c
            for key in p.HEADROOM:
                subset = {
                    m: calls[c + "/" + m][name]
                    for m in (key, key + "-fine")
                    if c + "/" + m in calls
                }
                table[cell + "/" + key] = trial(
                    case, c, key, development["midpoint"][cell], subset
                )
    report = {
        "plan": p.PLAN,
        "forecast": p.LOCK,
        "development": p.DEVELOPMENT,
        "evidence": "unauthenticated_scoring_input",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "complete": calls.keys() == planned,
        "missing": sorted(planned - calls.keys()),
        "cases": table,
        "scores": None,
    }
    if not report["complete"]:
        return report
    results = {name: classify(table, name) for name in p.RULES}
    diag = {name: classify(table, name, "from_observed") for name in p.LEARNED}
    paired = {key: [] for key in ("win", "loss", "both", "neither")}
    for k in table:
        a, b = [results[m]["vector_hits"][k] for m in ("scaled", "common")]
        outcome = ("both" if a else "neither") if a == b else ("win" if a else "loss")
        paired[outcome].append(k)
    errors = [
        abs(t)
        for v in table.values()
        if v["actual"] is not None
        for t in v["arrival_error_twice_fs"]
    ]
    report["scores"] = {
        "forecast": results,
        "scaled_against_common": paired,
        "diagnostic": diag,
        "mae_ps": sum(errors) / 144000 if len(errors) == 72 else None,
        "worst_ps": max(errors) / 2000 if len(errors) == 72 else None,
        "qualified_of_18": sum(v["actual"] is not None for v in table.values()),
        "split_cases": [k for k, v in table.items() if v["split"]],
        "selections": selections(table, book, development),
        "observed": changes(table, book, development),
    }
    return report
