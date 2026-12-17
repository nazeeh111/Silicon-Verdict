"""Post-study sensitivity on issued choices. Only the 14 switches enter the fraction."""

import csv
import json
from collections import defaultdict
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path

FOLDER = Path(__file__).resolve().parent / "records"
EPS = 10**12
SCALE = 10**9


def require(test, what):
    if not test:
        raise ValueError(what)


def ratio_cost(value):
    """Regret for choosing left minus regret for choosing right, given C_left/C_right."""
    return (value - 1) / min(1, value)


def gain(radius):
    require(0 <= radius < 1, "fractional gain must be in [0,1)")
    return ((1 - radius) / (1 + radius)) ** 3


def threshold(ratios):
    def gap(step):
        factor = gain(Q(step, EPS))
        return sum(ratio_cost(r * factor) for r in ratios)

    low, high = 0, EPS - 1
    require(gap(low) > 0 > gap(high), "need finite change of sign")
    while high - low > 1:
        mid = (low + high) // 2
        if gap(mid) > 0:
            low = mid
        else:
            high = mid
    require(gap(low) > 0 >= gap(high), "no bracket")
    return [low, high]


def deletion(delta):
    """Exact minimum number of whole settings needed to reach a nonpositive sum."""
    total = sum(delta.values())
    require(total > 0, "expected a positive difference")
    order = sorted(delta, key=lambda key: (-delta[key], key))
    for i, key in enumerate(order, 1):
        total -= delta[key]
        if total <= 0:
            return {
                "count": i,
                "one_witness": order[:i],
                "remaining_sum": box(total),
                "best_with_one_fewer": box(total + delta[key]),
            }
    raise ValueError("inconsistent positive sum")


def box(q):
    return [(q * SCALE) // 1, -((-q * SCALE) // 1)]


def rows(name):
    with (FOLDER / name).open(encoding="ascii", newline="") as file:
        return list(csv.DictReader(file))


def identity(name):
    return sha256((FOLDER / name).read_bytes()).hexdigest()


def operate():
    registered = json.loads((FOLDER / "results.json").read_text())
    require(
        registered["paired"] == registered["attempts"] == 2040
        and registered["primary"] == "not lower",
        "wrong cohort",
    )
    require(
        registered["assessment_sha256"] == identity("assessment.csv")
        and registered["choices_sha256"] == identity("choices.csv"),
        "wrong analysis files",
    )

    def key(row):
        return tuple(int(row[k]) for k in ("vdd", "vbbn", "vbbp"))

    values = {}
    for row in rows("assessment.csv"):
        k = key(row), int(row["dut"])
        require(row["status"] == "ok" and k not in values, "invalid target")
        values[k] = abs(Q(row["vdd_current"])) / Q(row["frequency"]) ** 2
    require(len(values) == 1020, "target readings")
    ratios = {}
    grouped = defaultdict(lambda: defaultdict(Q))
    worst = []
    affected = defaultdict(lambda: defaultdict(Q))
    for row in rows("choices.csv"):
        t = key(row)
        i, j = map(int, (row["left"], row["right"]))
        a = values[t, i]
        b = values[t, j]
        require(
            all(row[m] in ("L", "R") for m in ("Decision", "Fit", "Speed")),
            "expected no ties",
        )

        def loss(which, row=row, a=a, b=b):
            return (a if row[which] == "L" else b) / min(a, b) - 1

        first = loss("Decision")
        if row["Decision"] != row["Fit"]:
            require(
                (i, j, row["Decision"], row["Fit"]) == (7, 9, "L", "R")
                and t not in ratios,
                "not a single oriented pair",
            )
            ratios[t] = a / b
        for name in ("Decision", "Speed"):
            diff = loss(name) - loss("Fit")
            grouped[name][t] += diff
            for k in (i, j):
                affected[name][t, k] += diff
        worst.append((first, t, i, j, loss("Fit"), loss("Speed")))
    require(len(ratios) == 14 and len(worst) == 2040, "unexpected changes")
    gains = list(ratios.values())
    terms = {t: ratio_cost(r) for t, r in ratios.items()}
    require(
        sum(terms.values()) == sum(grouped["Decision"].values()), "switch accounting"
    )
    delta = registered["decision_minus"]["Fit"]
    measured = sum(terms.values()) / 2040
    require(
        delta["mean_delta"][0] <= measured * 10**15 <= delta["mean_delta"][1],
        "registered difference",
    )
    lo = sum(ratio_cost(r * gain(Q(1, 200))) for r in gains) / 2040
    hi = sum(ratio_cost(r / gain(Q(1, 200))) for r in gains) / 2040
    l, h = delta["perturbed_outer"]
    require(l <= lo * 10**15 <= l + 2 and h - 2 <= hi * 10**15 <= h, "endpoints")
    results = {}
    for name, table in grouped.items():
        require(len(table) == 204 and len(affected[name]) == 1020, "influence shape")
        # Use outward 1e-24 rounding on setting sums for the much larger
        # secondary contrast. Avoid multiplying all 2,040 denominators.
        fine = 10**24

        def limits(q, fine=fine):
            return Q((q * fine) // 1, fine), Q(-((-q * fine) // 1), fine)

        sums = [limits(q) for q in table.values()]
        low = sum(q[0] for q in sums)
        high = sum(q[1] for q in sums)

        def omit(ledger, n, low=low, high=high):
            cases = list(ledger.items())
            low_key, high_cost = max(cases, key=lambda pair: pair[1])
            high_key, low_cost = min(cases, key=lambda pair: pair[1])
            return {
                "min_lower": box((low - high_cost) / n)[0],
                "min_at": low_key,
                "max_upper": box((high - low_cost) / n)[1],
                "max_at": high_key,
                "denominator": n,
            }

        results[name + "_minus_Fit"] = {
            "drop_setting": omit(table, 2030),
            "drop_reading": omit(affected[name], 2036),
        }
    peak, where, left, right, fit, speed = max(worst)
    return {
        "post_hoc": True,
        "physical_sv": False,
        "approves_fabrication": False,
        "unit": "integer bounds in 1e-9 relative units except gain bracket",
        "registered_sha256": identity("results.json"),
        "changed_settings": len(terms),
        "critical_target_gain_units_1e12": threshold(gains),
        "adverse_gain_half_percent": box(lo),
        "favorable_gain_half_percent": box(hi),
        "decision_minus_fit_setting_deletion": deletion(terms),
        "largest_decision_loss": {
            "label": where,
            "pair": [left, right],
            "Decision": box(peak),
            "Fit": box(fit),
            "Speed": box(speed),
        },
        "sensitivity": results,
        "switches": [
            {"label": k, "difference": box(v)} for k, v in sorted(terms.items())
        ],
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    result = operate()
    target = FOLDER / "sensitivity.json"
    expected = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    if parser.parse_args().save:
        with target.open("xb") as f:
            f.write(expected)
    require(target.read_bytes() == expected, "sensitivity mismatch")
    print(
        "Post hoc fixed-choice gain threshold",
        result["critical_target_gain_units_1e12"],
        "units of 1e-12",
    )
    print(
        "Minimum omitted settings",
        result["decision_minus_fit_setting_deletion"]["count"],
    )
    print("Largest cost", result["largest_decision_loss"])
    print(result["sensitivity"])
