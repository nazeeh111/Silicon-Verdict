"""Score fixed predictions and policies against complete extracted timing tables."""

import csv
import io
from fractions import Fraction
from itertools import product

from manufacturing.records import digest, formatted, require

from . import forecast as f
from . import stage

RULES = (*f.METHODS, "always_direct", "always_neural")
MASKS = {
    "none": (0,) * 4,
    "fitted": (0x17, 0x79, 0x37, 0x7F),
    "low7": (127,) * 4,
    "low8": (255,) * 4,
}
OBJECTIVES = ("uniform", "equal")
BAND = 50000
PINS = set(product(range(2), range(2), range(32), range(2)))


def selection(scores, c, k):
    """Pick the longest compatible endpoint per lane. Ties go to higher bit."""
    before = ((1 << k) - 1 + c) & 0xFFFFFFFF
    after = ((1 << k) - c) & 0xFFFFFFFF
    choices = []
    for lane in range(2):
        options = []
        for bit in range(32):
            if not ((before ^ after) >> bit) & 1:
                continue
            e = (before >> bit) & 1
            require(e == c ^ int(bit < k), "carry polarity")
            val = scores[c, lane, bit, e]
            options.append((val, bit))
        choices.append(max(options))
    return tuple(choices)


def probability(bits, masks):
    # A target outside protection imposes one Q bit, irrespective of lane copy.
    missing = {b for b, m in zip(bits, masks, strict=True) if not (m >> b) & 1}
    return Fraction(1, 1 << len(missing))


def subset(w, corner, panels):
    rows = {}
    for policy, masks in MASKS.items():
        value = [Fraction(0) for _ in range(3)]
        for c, k in f.CLASSES:
            bits = tuple(
                j
                for order in f.ORDERS
                for j in panels[f"{order}-f{w}", corner][c, k]["bits"]
            )
            mass = Fraction(f.weight(k), f.T)
            for n, span in enumerate((slice(0, 2), slice(2, 4), slice(0, 4))):
                value[n] += probability(bits[span], masks[span]) * mass
        require(value[2] <= min(value[:2]), "joint coverage")
        rows[policy] = {
            "fraction": [str(x) for x in value],
            "met": value[2] >= Fraction(199, 200),
        }
    return rows


def loss(predicted, actual):
    # Cost of committing to one design. Ties in the prediction select Direct.
    return max(actual, 0) if predicted <= 0 else max(-actual, 0)


def avg(values):
    require(bool(values), "empty mean")
    return sum(map(Fraction, values)) / len(values)


def score(rows, objective):
    require(
        objective in OBJECTIVES and set(rows) == set(f.CLASSES), "incomplete classes"
    )
    weights = {x: (f.weight(x[1]) if objective == "uniform" else 1) for x in rows}
    total = sum(weights.values())
    require(total == (f.T if objective == "uniform" else 66), "incorrect weights")

    def weighted(fn):
        return Fraction(sum(weights[k] * fn(row) for k, row in rows.items()), total)

    actual = weighted(lambda r: r["gap"])
    res = {"actual_gap_fs": str(actual)}
    for name in ("direct", "neural"):
        res[name + "_fs"] = str(weighted(lambda r, n=name: r[n]))
    oracle = weighted(lambda r: min(r["direct"], r["neural"]))
    require(
        actual == Fraction(res["direct_fs"]) - Fraction(res["neural_fs"]), "mean gap"
    )
    res["oracle_fs"] = str(oracle)
    res["best_fixed_excess_fs"] = str(
        min(Fraction(res["direct_fs"]), Fraction(res["neural_fs"])) - oracle
    )
    res["negative"] = str(weighted(lambda r: r["gap"] < 0))
    res["positive"] = str(weighted(lambda r: r["gap"] > 0))
    res["tie"] = str(weighted(lambda r: r["gap"] == 0))
    res["reversed"] = str(weighted(lambda r: r["gap"] * r["history"] < 0))
    res["strict_reversed"] = str(
        weighted(
            lambda r: (
                r["gap"] * r["history"] < 0
                and min(abs(r["gap"]), abs(r["history"])) > BAND
            )
        )
    )
    res["target_changed"] = str(weighted(lambda r: r["bits"] != r["old_bits"]))
    res["rules"] = {}
    for rule in RULES:
        pred = weighted(lambda r, n=rule: r["forecasts"][n])
        point = weighted(lambda r, n=rule: loss(r["forecasts"][n], r["gap"]))
        excess = (
            weighted(
                lambda r, n=rule: r["direct"] if r["forecasts"][n] <= 0 else r["neural"]
            )
            - oracle
        )
        require(excess == point >= 0, "regret")
        variable = weighted(lambda r, n=rule: loss(r["forecasts"][n], r["gap"]) > 0)
        item = {
            "whole_choice": "Direct" if pred <= 0 else "Neural",
            "whole_excess_fs": str(loss(pred, actual)),
            "selectable_excess_fs": str(point),
            "wrong_mass": str(variable),
        }
        if rule in f.METHODS:
            item["predicted_gap_fs"] = str(pred)
            item["mae_fs"] = str(
                weighted(lambda r, n=rule: abs(r["gap"] - r["forecasts"][n]))
            )
        res["rules"][rule] = item
    return res


def panel(mode, t, scores, history, coef, expected):
    require(
        set(scores) == PINS and all(type(x) is int and x > 0 for x in scores.values()),
        "all directional slots required",
    )
    order, _ = stage.split(mode)
    other = int(order == f.ORDERS[1])
    values, prior = history
    old = {k: prior[order, "matched", t, *k] for k in scores}
    rows = {}
    signed_inputs = {}
    for c, k in f.CLASSES:
        pair = selection(scores, c, k)
        before = selection(old, c, k)
        direct, neural = pair[other][0], pair[1 - other][0]
        forecasts = f.predict(values, coef, order, t, c, k)
        signed_inputs[f"{c}/{k}"] = {a: str(b) for a, b in forecasts.items()}
        require(
            before[other][0] - before[1 - other][0] == forecasts["matched"],
            "historical choice",
        )
        rows[c, k] = {
            "direct": direct,
            "neural": neural,
            "bits": tuple(x[1] for x in pair),
            "old_bits": tuple(x[1] for x in before),
            "gap": direct - neural,
            "forecasts": {**forecasts, "always_direct": -1, "always_neural": 1},
            "history": before[other][0] - before[1 - other][0],
        }
    require(
        digest(formatted(signed_inputs)) == expected["class_forecasts_sha256"],
        "unfrozen policy",
    )
    high = [
        max(val for (_, lane, _, _), val in scores.items() if lane == j)
        for j in range(2)
    ]
    gap = high[other] - high[1 - other]
    primary = score(rows, "uniform")
    require(
        {n: primary["rules"][n]["predicted_gap_fs"] for n in f.METHODS}
        == expected["population_gap_fs"],
        "population forecast",
    )
    return rows, {
        "peak_gap_fs": gap,
        "direct_peak_fs": high[other],
        "neural_peak_fs": high[1 - other],
        "matched_peak_forecast_fs": expected["matched_peak_gap_fs"],
        "mean_direct_peak_neural": Fraction(primary["actual_gap_fs"]) < -BAND
        and gap > BAND,
        "uniform": primary,
        "equal": score(rows, "equal"),
    }


def summary(results, t, objective):
    require(all((m, t) in results for m in stage.MODES), "missing placement")
    metrics = [results[m, t][objective] for m in stage.MODES]
    costs = {}
    for rule in RULES:
        records = [m["rules"][rule] for m in metrics]
        scores = ["whole_excess_fs", "selectable_excess_fs", "wrong_mass"]
        if rule in f.METHODS:
            scores.append("mae_fs")
        costs[rule] = {k: str(avg([a[k] for a in records])) for k in scores}
    differences = [
        Fraction(a["rules"]["calibrated"]["mae_fs"])
        - Fraction(a["rules"]["matched"]["mae_fs"])
        for a in metrics
    ]
    mean = avg(differences)
    require(
        mean
        == Fraction(costs["calibrated"]["mae_fs"])
        - Fraction(costs["matched"]["mae_fs"]),
        "paired estimate",
    )
    return {
        "rules": costs,
        "calibrated_minus_matched_mae_fs": str(mean),
        "calibrated_lower_mae": mean < 0,
        "individual_lower_mae": sum(x < 0 for x in differences),
        "strict_opposite_objectives": sum(
            results[m, t]["mean_direct_peak_neural"] for m in stage.MODES
        ),
        "drop_one_layout_differences_fs": [
            str(avg(differences[:i] + differences[i + 1 :]))
            for i in range(len(differences))
        ],
        "drop_one_width_differences_fs": {
            str(w): str(
                avg(
                    [
                        v
                        for v, m in zip(differences, stage.MODES, strict=True)
                        if stage.split(m)[1] != w
                    ]
                )
            )
            for w in f.WIDTHS
        },
    }


def analyze(grid):
    expected = set(product(stage.MODES, f.CORNERS))
    require(set(grid) == expected, "incomplete score grid")
    forecast = f.recorded()
    historical = f.inputs()
    coef = Fraction(forecast["coefficient"])
    panels = {}
    results = {}
    raw = io.StringIO()
    table = csv.writer(raw, lineterminator="\n")
    table.writerow(
        [
            "layout",
            "corner",
            "carry",
            "k",
            "cases",
            "bit0",
            "bit1",
            "old_bit0",
            "old_bit1",
            "direct_fs",
            "neural_fs",
            "gap_fs",
            *(name + "_forecast_fs" for name in f.METHODS),
        ]
    )
    for m, t in product(stage.MODES, f.CORNERS):
        prediction = forecast["predictions"][stage.split(m)[0] + "/" + t]
        rows, info = panel(m, t, grid[m, t], historical, coef, prediction)
        panels[m, t] = rows
        results[m, t] = info
        for (c, k), data in rows.items():
            table.writerow(
                [
                    m,
                    t,
                    c,
                    k,
                    f.weight(k),
                    *data["bits"],
                    *data["old_bits"],
                    data["direct"],
                    data["neural"],
                    data["gap"],
                    *(data["forecasts"][name] for name in f.METHODS),
                ]
            )
    allowed = {
        f"{w}/{t}": subset(w, t, panels) for w, t in product(f.WIDTHS, f.CORNERS)
    }
    totals = {
        f"{t}/{obj}": summary(results, t, obj)
        for t, obj in product(f.CORNERS, OBJECTIVES)
    }
    primary = totals["tt/uniform"]
    registered = {
        "fitted_fails_on_new_zero_width": any(
            not allowed["0/" + t]["fitted"]["met"] for t in f.CORNERS
        ),
        "four_strict_mean_peak_differences": primary["strict_opposite_objectives"] >= 4,
        "calibrated_lower_mae": primary["calibrated_lower_mae"],
    }
    content = raw.getvalue().encode("ascii")
    require(len(content.splitlines()) == 1189, "wrong class count")
    overall = {
        "schema": "sv-f-layout-decisions-1",
        "evidence": "extracted_static_timing",
        "measurements": 0,
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "forecast": digest(f.OUT.read_bytes()),
        "classes": digest(content),
        "hypotheses": registered,
        "totals": totals,
        "coverage": allowed,
        "layouts": {f"{m}/{t}": r for (m, t), r in results.items()},
    }
    return overall, content


def show(result):
    print("Predictions", result["hypotheses"])
    for name, info in result["layouts"].items():
        if name.endswith("/tt"):
            old = info["uniform"]
            print(
                name,
                "mean ps",
                round(float(Fraction(old["actual_gap_fs"])) / 1000, 4),
                "peak ps",
                info["peak_gap_fs"] / 1000,
                "reversed",
                round(float(Fraction(old["reversed"])), 6),
            )
    for rule, row in result["totals"]["tt/uniform"]["rules"].items():
        print(
            rule,
            {
                (k.removesuffix("_fs") + "_ps" if k.endswith("_fs") else k): round(
                    float(Fraction(v) / (1000 if k.endswith("_fs") else 1)), 5
                )
                for k, v in row.items()
            },
        )
