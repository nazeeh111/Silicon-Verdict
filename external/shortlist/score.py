"""Score a previously issued choice of operating points on historical data."""

from collections import Counter
from fractions import Fraction as Q

from . import data as d
from .policy import FOUR, PAIRS, POINT, RULES, costs, penalties, period_costs, token


def summary(values):
    n = len(values)
    return {
        "n": n,
        "sum_ppb": sum(values),
        "mean_ppb": str(Q(sum(values), n)),
        "max_ppb": max(values),
        "min_ppb": min(values),
    }


def delta_record(left, right, rows):
    differences = [r["loss"][left] - r["loss"][right] for r in rows]
    total = sum(differences)
    big = max(map(abs, differences))
    div = {
        "better": sum(x < 0 for x in differences),
        "equal": differences.count(0),
        "worse": sum(x > 0 for x in differences),
        "changed": sum(r["choice"][left] != r["choice"][right] for r in rows),
    }
    if not big:
        largest = None
    else:
        winner = next(i for i, x in enumerate(differences) if abs(x) == big)
        r = rows[winner]
        largest = {
            "id": r["key"],
            "dut": r["dut"],
            "delta_ppb": differences[winner],
            "share_of_absolute_movement": str(Q(big, sum(map(abs, differences)))),
            "magnitude_over_absolute_net": str(Q(big, abs(total))) if total else None,
        }
    return {**summary(differences), **div, "largest": largest}


def paired(rows, left, right):
    result = delta_record(left, right, rows)
    for attr, levels in (("dut", d.HELD), ("supply", d.VOLTAGES)):
        parts = {}
        for k in levels:
            part = delta_record(left, right, [r for r in rows if r[attr] == k])
            rest = Q(result["sum_ppb"] - part["sum_ppb"], result["n"] - part["n"])
            parts[k] = {**part, "without_mean_ppb": str(rest)}
        result[attr] = parts
    return result


def relative(x, y):
    return (x > y) - (x < y)


def compare(predicted, actual):
    counts = Counter()
    for a, b in PAIRS:
        p = relative(predicted[a], predicted[b])
        t = relative(actual[a], actual[b])
        if not p or not t:
            counts[
                "both_tie" if p == t else "prediction_tie" if not p else "target_tie"
            ] += 1
        else:
            counts["same" if p == t else "reversed"] += 1
    return counts


def evaluate_row(key, dut, menu, panel, raw, issued):
    scores, picks = issued[key, dut]
    price = costs(raw, menu)
    period = period_costs(raw, menu)
    charge = {k: penalties(price, x) for k, x in picks.items()}
    elapsed = {k: penalties(period, x) for k, x in picks.items()}
    return {
        "key": key,
        "dut": dut,
        "panel": panel,
        "supply": menu[0][0],
        "choice": picks,
        "best": tuple(i for i in FOUR if price[i] == min(price)),
        "fastest": tuple(i for i in FOUR if period[i] == min(period)),
        "loss": {k: v[0] for k, v in charge.items()},
        "miss": {k: v[1] for k, v in charge.items()},
        "period": {k: v[0] for k, v in elapsed.items()},
        "slow": {k: v[1] for k, v in elapsed.items()},
        "orders": {name: compare(scores[name], price) for name in POINT},
    }


def results(records):
    out = {}
    for panel in d.PANELS:
        rows = [r for r in records if r["panel"] == panel]
        d.need(len(rows) == 340, "panel size")
        rules = {}
        for n, name in RULES:
            k = n, name
            rules[f"{n}_{name}"] = {
                "settings_per_menu": n,
                "misses": sum(r["miss"][k] for r in rows),
                "proxy": summary([r["loss"][k] for r in rows]),
                "period_misses": sum(r["slow"][k] for r in rows),
                "period": summary([r["period"][k] for r in rows]),
                "versus_ridge": delta_record(k, (n, "ridge"), rows),
            }
        counts = {}
        for name in POINT:
            total = Counter()
            for r in rows:
                total.update(r["orders"][name])
            d.need(sum(total.values()) == 2040, "order count")
            counts[name] = {
                s: total[s]
                for s in (
                    "reversed",
                    "same",
                    "both_tie",
                    "target_tie",
                    "prediction_tie",
                )
            }
        out[panel] = {
            "rules": rules,
            "orders_against_proxy": counts,
            "tied_best": sum(len(r["best"]) > 1 for r in rows),
            "tied_fastest": sum(len(r["fastest"]) > 1 for r in rows),
            "residual_minus_ridge": paired(rows, (2, "residual"), (2, "ridge")),
            "ridge_minus_center": paired(rows, (2, "ridge"), (2, "center")),
        }
    return out


def grade(locked, raw):
    files, designs, issued, fit = locked
    data = d.load_table(raw, [m for _, _, _, m, _ in designs])
    d.targets_ok(fit, data)
    records = [
        evaluate_row(key, u, menu, panel, data[u], issued)
        for key, (_, panel, _, menu, _) in enumerate(designs)
        for u in d.HELD
    ]
    header = [
        "id",
        "dut",
        "best",
        "fastest",
        *(
            f"{n}_{rule}_{col}"
            for n, rule in RULES
            for col in ("loss_ppb", "miss", "period_ppb", "slower")
        ),
    ]
    table = [header]
    for r in records:
        table.append(
            [
                r["key"],
                r["dut"],
                token(r["best"]),
                token(r["fastest"]),
                *(
                    r[label][k]
                    for k in RULES
                    for label in ("loss", "miss", "period", "slow")
                ),
            ]
        )
    matrix = d.encode(table)
    res = results(records)
    primary = res["reference"]["residual_minus_ridge"]
    meta = {
        "source": d.CREDIT,
        "scope": "historical external operating points",
        "silicon_verdict_measurements": 0,
        "fabrication_authorized": False,
        "input_sha256": {
            name: d.digest(data) for name, data in {**files, "test.csv": raw}.items()
        },
        "loss_sha256": d.digest(matrix),
        "independent_sample_size": None,
        "primary": "residual pair minus ridge pair, reference only",
        "primary_mean_ppb": primary["mean_ppb"],
        "panels": res,
    }
    return {"losses.csv": matrix, "scores.json": d.pretty(meta)}
