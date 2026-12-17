"""Read only the pre-issued choices when scoring the five evaluation devices."""

import csv
import io
import itertools
import json
from fractions import Fraction

from . import data as d
from . import policy as p


def interval(values):
    # Outward sum of exact rationals. Never form an enormous common denominator.
    if not values:
        return None
    scale = 10**15
    lo = sum((q * scale) // 1 for q in values)
    hi = -sum((-q * scale) // 1 for q in values)
    n = len(values)
    return [lo // n, -((-hi) // n)]


def observed(answers):
    rows = list(csv.reader(io.StringIO(answers.decode("ascii"))))
    d.require(
        rows[0] == ["vdd", "vbbn", "vbbp", "left", "right", *p.METHODS], "choice header"
    )
    result = {}
    for row, (t, (i, j)) in zip(
        rows[1:], itertools.product(d.targets(), p.PAIRS), strict=True
    ):
        d.require(
            row[:5] == list(map(str, (*t, i, j))) and len(row) == 5 + len(p.METHODS),
            "choice order",
        )
        d.require(all(x in ("L", "R", "=", "-") for x in row[5:]), "choice")
        result[t, i, j] = dict(zip(p.METHODS, row[5:], strict=True))
    return result


def report(rows, m):
    detail = []
    for left, right, choice in rows:
        take = choice[m] != "R"
        a, b = d.cost(left), d.cost(right)
        loss = p.outcome(a, b, take)
        strict = choice[m] != "=" and a != b
        delay = p.outcome(1 / left[0], 1 / right[0], take)
        charge = p.outcome(d.cost(left, 1), d.cost(right, 1), take)
        detail.append((loss, strict, choice[m] == "=", a == b, delay, charge))
    if not detail:
        return None
    err, strict, tied, actual, delay, charge = zip(*detail, strict=True)
    return {
        "n": len(err),
        "mean": interval(err),
        "max": interval([max(err)]),
        "strict_reversals": sum(
            s and cost > 0 for cost, s in zip(err, strict, strict=True)
        ),
        "strict": sum(strict),
        "wrong": sum(q > 0 for q in err),
        "prediction_ties": sum(tied),
        "cost_ties": sum(actual),
        "mean_period_loss": interval(delay),
        "mean_supply_ratio_loss": interval(charge),
    }


def effect(ratio):
    return ratio - 1 if ratio >= 1 else 1 - 1 / ratio


def difference(rows, a="Decision", b="Fit"):
    delta = []
    lower = []
    upper = []
    swaps = 0
    factor = Fraction(201, 199) ** 3
    for left, right, choice in rows:
        # A common truth for both rules. The difference vanishes on identical choices.
        direction = int(choice[b] == "R") - int(choice[a] == "R")
        swaps += abs(direction)
        r = d.cost(left) / d.cost(right)
        delta.append(direction * effect(r))
        ends = [direction * effect(x) for x in (r * factor, r / factor)]
        lower.append(min(ends))
        upper.append(max(ends))
    return {
        "n": len(rows),
        "swaps": swaps,
        "better": sum(q < 0 for q in delta),
        "worse": sum(q > 0 for q in delta),
        "mean_delta": interval(delta),
        "perturbed_outer": None
        if not rows
        else [interval(lower)[0], interval(upper)[1]],
    }


def score(fit, forecast, evaluation):
    old = d.read(fit, "fit")
    doc = json.loads(forecast["issue.json"])
    d.require(
        doc["fit_sha256"] == d.digest(fit)
        and doc["forecast_sha256"] == d.digest(forecast["choices.csv"])
        and doc["table_sha256"] == d.digest(forecast["objectives.csv"]),
        "wrong forecast",
    )
    choices = observed(forecast["choices.csv"])
    test = d.read(evaluation, "assessment")
    supported = {k: len(d.signs(old[k] | test[k])) == 1 for k in d.HELD}
    counts = {
        k: {
            "current_signs": d.signs(old[k] | test[k]),
            "target_usable": sum(v is not None for v in test[k].values()),
            "target_total": len(test[k]),
            "all_rows_valid": d.complete(old[k] | test[k]),
        }
        for k in d.HELD
    }
    records = {}
    for key, rules in choices.items():
        t, i, j = key
        if (
            supported[i]
            and supported[j]
            and "-" not in rules.values()
            and test[i][t]
            and test[j][t]
        ):
            records[key] = (test[i][t], test[j][t], rules)
    complete = all(q["all_rows_valid"] for q in counts.values())
    d.require(not complete or len(records) == 2040, "missing issued choices")
    rows = list(records.values())
    main = difference(rows)
    if not complete:
        status = "withheld"
    elif main["mean_delta"][1] < 0:
        status = "strictly lower"
    elif main["mean_delta"][0] >= 0:
        status = "not lower"
    else:
        status = "unresolved by outward rounding"
    stats = {m: report(rows, m) for m in p.METHODS}
    comparisons = {m: difference(rows, b=m) for m in p.METHODS[1:]}
    deletion = {
        label: difference(
            [entry for (_, i, j), entry in records.items() if label not in (i, j)]
        )
        for label in d.HELD
    }
    pairs = {
        f"{i}-{j}": difference(
            [entry for (_, x, y), entry in records.items() if (i, j) == (x, y)]
        )
        for i, j in p.PAIRS
    }
    hindsight = None
    if complete:
        penalty, _ = p.penalties({i: old[i] | test[i] for i in d.HELD}, d.HELD)
        prices = p.losses(penalty)
        totals = {}
        for row in list(
            csv.reader(io.StringIO(forecast["objectives.csv"].decode("ascii")))
        )[1:]:
            selected = tuple(map(int, row[:4]))
            d.require(selected in prices and selected not in totals, "unknown option")
            totals[selected] = tuple(map(int, row[4:]))
        d.require(list(totals) == list(d.OPTIONS), "search frame")
        tied = {}
        for pos, rule in enumerate(p.OPTIMIZE):
            v = doc["rules"][rule]
            costs = [prices[s] for s, t in totals.items() if t[pos] == v["score"]]
            d.require(len(costs) == v["ties"], "tie accounting")
            actual = prices[tuple(v["set"])]
            truth = stats[rule]["mean"]
            d.require(
                truth[0] - 501 <= actual * 1000 // len(rows) <= truth[1] + 501,
                "training and scoring rules disagree",
            )
            tied[rule] = {
                "count": len(costs),
                "minimum": min(costs),
                "maximum": max(costs),
                "selected": actual,
            }
        hindsight = {
            "best": min(prices.values()),
            "best_set": min(prices, key=prices.get),
            "ties": tied,
            "unit": "summed nearest 10^-12 relative loss across all 2,040 decisions",
        }
    summary = {
        "schema": "sv-other-devices-1",
        "external": True,
        "project_hardware": False,
        "fabrication_approval": False,
        "source_credit": d.CREDIT,
        "primary": status,
        "rule": "Decision minus Fit",
        "attempts": len(choices),
        "paired": len(records),
        "units": "bounds in 10^-15 relative units, not percentages",
        "files": counts,
        "choices_sha256": doc["forecast_sha256"],
        "issue_sha256": d.digest(forecast["issue.json"]),
        "assessment_sha256": d.digest(evaluation),
        "scores": stats,
        "decision_minus": comparisons,
        "delete_device": deletion,
        "per_pair": pairs,
        "retrospective": hindsight,
    }
    return {"results.json": d.content(summary)}
