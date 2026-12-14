"""Score a fixed population without dropping unavailable conditions or learning from them."""

import argparse
from fractions import Fraction as F
from statistics import mean

from manufacturing.records import formatted, require

from ..aperture import records as earlier
from . import feedback, records
from . import protocol as p

BASELINES = ("stored", "all_new", "all_old", "reverse")
RULES = ("baseline", "pooled", "corner")
ARITHMETIC = ("arrival", "setup")
TARGET = p.HERE / "results.json"


def eligible(case, c, by_mode):
    for mode in p.CONDITIONS:
        if mode not in by_mode:
            return {"eligible": False, "reason": "missing " + mode}
        if not by_mode[mode]["strict"]["input"]["valid"]:
            return {"eligible": False, "reason": "macro clock " + mode}
    return earlier.score(case, by_mode, c, True)


def evaluate_bits(forecast, rows, measurement):
    active = [k for k, v in rows.items() if v["eligible"]]
    result = {}
    for rule in (*BASELINES, *(m + "_" + r for m in RULES for r in ARITHMETIC)):
        vectors = bits = 0
        outcomes = {}
        for key in active:
            c = key.split("/")[1]
            real = rows[key]["bits"]
            if rule in BASELINES:
                guess = forecast[key.split("/")[0]]["corner"][c]["bits"][rule]
            else:
                m, r = rule.split("_")
                guess = [v["models"][m][r] for v in measurement[key]["lanes"]]
            require(
                len(guess) == len(real) == 4
                and all(type(v) is int and v in (0, 1) for v in [*real, *guess]),
                "invalid bit",
            )
            n = sum(x == y for x, y in zip(real, guess, strict=True))
            outcomes[key] = n
            bits += n
            vectors += n == 4
        result[rule] = {
            "correct_bits_of_48": bits,
            "exact_vectors_of_12": vectors,
            "per_case": outcomes,
        }
    return result


def summarize(records_by_case, model):
    # Signed error is forecast minus observed. All inputs are exact femtoseconds.
    group = {}
    wins = ties = losses = 0
    absolute = []
    signed = []
    for name, rows in records_by_case.items():
        trials = []
        for q in rows:
            x = F(*q["errors_fs"][model])
            ref = F(*q["errors_fs"]["baseline"])
            wins += abs(x) < abs(ref)
            losses += abs(x) > abs(ref)
            ties += abs(x) == abs(ref)
            absolute.append(abs(x))
            signed.append(x)
            trials.append(abs(x))
        group[name] = mean(trials) / 1000
    require(wins + ties + losses == len(group) * 4, "omitted estimate")
    drops = (
        [mean(v for k, v in group.items() if k != name) for name in group]
        if len(group) > 1
        else []
    )
    return {
        "count": len(absolute),
        "MAE_ps": float(mean(absolute) / 1000),
        "exact_mae_fs": feedback.ratio(mean(absolute)),
        "mean_error_ps": float(mean(signed) / 1000),
        "worst_ps": float(max(absolute) / 1000),
        "closer_equal_farther": [wins, ties, losses],
        "case_mean_ps": {k: float(x) for k, x in group.items()},
        "leave_case_out_ps": [float(min(drops)), float(max(drops))] if drops else None,
    }


def timings(active, correction):
    out = {}
    for mode in ("center", "fine"):
        groups = {}
        for name, row in active.items():
            if not row["eligible"]:
                continue
            arrivals = row["observations"][mode]["arrival_relative_ps"]
            targets = correction[name]["lanes"]
            cells = []
            for observed, target in zip(arrivals, targets, strict=True):
                R = feedback.measured_fs(observed)
                errors = {
                    m: feedback.ratio(F(*target["models"][m]["R_fs"]) - R)
                    for m in RULES
                }
                cells.append(
                    {"lane": target["lane"], "observed_fs": R, "errors_fs": errors}
                )
            groups[name] = cells
        stats = {}
        for task, n in (("all", 12), ("fir35", 6), ("sub", 6)):
            rows = {
                k: v
                for k, v in groups.items()
                if task == "all" or k.startswith(task + "_")
            }
            stats[task] = (
                {k: summarize(rows, k) for k in RULES} if len(rows) == n else None
            )
        out[mode] = {"records": groups, "summary": stats}
    return out


def analyze(groups, frozen, predictions):
    require(
        set(groups) <= set(feedback.launches())
        and all(set(v) == set(p.ARMS) for v in groups.values()),
        "unplanned observation",
    )
    complete = len(groups) == 24
    numeric = predictions["predictions"]
    results = {}
    for k, case in frozen["forecasts"].items():
        task, arm = k.split("_")
        for c in p.VIEWS:
            by_mode = {
                s: groups[task + "/" + c + "/" + s][arm]
                for s in p.CONDITIONS
                if task + "/" + c + "/" + s in groups
            }
            obs = eligible(case, c, by_mode)
            position = k + "/" + c
            require(
                [q["lane"] for q in numeric[position]["lanes"]] == case["lanes"],
                "lane order",
            )
            if obs["eligible"]:
                values = obs["bits"]
                obs["split"] = any(values[i] != values[i + 1] for i in (0, 2))
                obs["separate"] = not obs["split"] and values[0] != values[2]
            results[position] = {**obs, "observations": by_mode}
    require(len(results) == 12 and set(results) == set(numeric), "case frame")
    stats = None
    if complete:
        bits = evaluate_bits(frozen["forecasts"], results, numeric)
        contrasts = {}
        for k in p.PROGRAMS:
            values = [bits["stored"]["per_case"].get(k + "/" + c, 0) for c in p.VIEWS]
            contrasts[k] = all(x == 4 for x in values)
        stats = {
            "predictions": bits,
            "all_corners": contrasts,
            "all_corners_of_4": sum(contrasts.values()),
            "split_cases": sum(row.get("split", False) for row in results.values()),
            "separate_cases": sum(
                row.get("separate", False) for row in results.values()
            ),
            "timing": timings(results, numeric),
        }
    return {
        "physical": False,
        "submitted": False,
        "decision": "HOLD",
        "evidence": "reduced_circuit_simulation",
        "plan": p.PLAN,
        "deck_lock": p.LOCK,
        "forecast": feedback.LOCK,
        "inventory": records.INDEX,
        "complete": complete,
        "eligible_of_12": sum(row["eligible"] for row in results.values()),
        "cases": results,
        "scores": stats,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ("write", "raw", "fetch"):
        ap.add_argument("--" + key, action="store_true")
    opts = ap.parse_args()
    require(not opts.write or opts.raw or opts.fetch, "raw records required to issue")
    out = analyze(records.replay(opts.raw, opts.fetch), p.fixed(), feedback.read())
    if opts.write:
        with TARGET.open("xb") as f:
            f.write(formatted(out))
    require(TARGET.read_bytes() == formatted(out), "reported verdict changed")
    print(out["eligible_of_12"], "eligible of 12")
    if out["scores"]:
        score = out["scores"]
        print(score["predictions"]["stored"])
        print(score["all_corners"], score["split_cases"])
        if score["timing"]["center"]["summary"]["all"] is not None:
            for method, row in score["timing"]["center"]["summary"]["all"].items():
                print(method, row["MAE_ps"], "ps", row["closer_equal_farther"])
