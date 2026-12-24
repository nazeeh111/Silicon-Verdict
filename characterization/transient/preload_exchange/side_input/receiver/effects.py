"""Paired timing contrasts for the registered two-by-two receiver experiment.

Use the intersection of the available predictors. Keep intermediate quantities
as rational femtoseconds. Display formatting must never change the decision.
"""

from fractions import Fraction as F

from manufacturing.records import require

from ... import evidence
from . import experiment as ex

MODELS = ("zero", "liberty", "ramps", "replay")


def mean(values):
    return sum(values, F(0)) / len(values)


def decompose(d):
    require(set(d) == set(ex.SHAPES), "incomplete waveform comparison")
    # First index selects the voltage shape, second selects the transition time.
    a, b, c, e = (F(d[k]) for k in ("00", "01", "10", "11"))
    horizontal = [a - c, b - e]
    vertical = [a - b, c - e]
    cross = a - b - c + e
    require(
        mean(horizontal) + mean(vertical) == a - e
        and horizontal[0] - horizontal[1] == vertical[0] - vertical[1] == cross,
        "factor decomposition",
    )
    return {
        "shape_at_slew": horizontal,
        "slew_at_shape": vertical,
        "shape": mean(horizontal),
        "slew": mean(vertical),
        "interaction": cross,
        "replay": a - e,
        "ramps": F(d["r0"]) - F(d["r1"]),
    }


def grade(coarse, fine, complete):
    delta = fine - coarse
    allowance = 2 * abs(delta) + 10
    verdict = "unresolved"
    if complete and coarse * fine > 0 and abs(fine) > allowance:
        verdict = "replay" if fine > 0 else "ramps"
    return {
        "mae_advantage_fs": fine,
        "coarse_advantage_fs": coarse,
        "advantage_change_fs": delta,
        "allowance_fs": allowance,
        "winner": verdict,
    }


def compare(d, actual, lookup):
    fx = decompose(d)
    estimates = {
        "zero": F(0),
        "liberty": None if lookup is None else F(lookup),
        "replay": fx["replay"],
        "ramps": fx["ramps"],
    }
    errors = {}
    for method, value in estimates.items():
        if value is None:
            errors[method] = None
        else:
            err = value - actual
            errors[method] = {
                "estimate_fs": value,
                "error_fs": err,
                "absolute_fs": abs(err),
            }
    return {"contrasts_fs": fx, "predictions": errors}


def serializable(value):
    if isinstance(value, F):
        return str(value)
    if isinstance(value, dict):
        return {k: serializable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [serializable(v) for v in value]
    return value


def evaluate(params, actual, observations):
    expected = {
        f"shape-{name}-{kind}-{grid}"
        for name in params["cases"]
        for kind in ex.SHAPES
        for grid in ex.SETTINGS
    }
    require(
        set(params["cases"]) == set(actual)
        and set(params["decks"]) == set(observations) == expected
        and len(expected) == 120,
        "missing or substituted receiver",
    )
    rows = {}
    for name, cfg in params["cases"].items():
        target = F(actual[name]["delta_fs"])
        estimate = cfg["conditional_fs"]
        row = {"target_fs": target}
        for grid in ex.SETTINGS:
            d = {
                k: F(observations[f"shape-{name}-{k}-{grid}"]["interval_fs"])
                for k in ex.SHAPES
            }
            row[grid] = compare(d, target, estimate)
        row["change_fs"] = {
            k: row["half"]["contrasts_fs"][k] - row["one"]["contrasts_fs"][k]
            for k in ("shape", "slew", "interaction", "replay", "ramps")
        }
        row["interval_change_fs"] = {
            k: F(observations[f"shape-{name}-{k}-half"]["interval_fs"])
            - F(observations[f"shape-{name}-{k}-one"]["interval_fs"])
            for k in ex.SHAPES
        }
        rows[name] = row
    common = sorted(
        n
        for n, r in rows.items()
        if all(r[g]["predictions"][m] is not None for g in ex.SETTINGS for m in MODELS)
    )
    require(common, "no common predictions")
    report = {}
    gain = {}
    for grid in ex.SETTINGS:
        mae = {
            k: mean([rows[n][grid]["predictions"][k]["absolute_fs"] for n in common])
            for k in MODELS
        }
        gain[grid] = mae["ramps"] - mae["replay"]
        report[grid] = {
            "mae_fs": mae,
            "coverage": {
                k: sum(r[grid]["predictions"][k] is not None for r in rows.values())
                for k in MODELS
            },
        }
    return serializable(
        {
            "schema": "sv-nor-effects-1",
            **evidence.FLAGS,
            "plan": ex.PLAN,
            "register": ex.REGISTERED,
            "pairs": rows,
            "common": common,
            "summary": report,
            "decision_rule": grade(gain["one"], gain["half"], len(common) == 10),
        }
    )
