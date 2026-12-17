"""Prospective comparison of exact pass sets and fixed choices on known layouts."""

from collections import Counter
from itertools import combinations, product

from manufacturing.records import require

from . import forecast as f

RULES = ("conservative", "nominal", "fitted")
ENDPOINTS = ("bit", "byte")
PAIRS = tuple(combinations(f.METHODS, 2))


def together(verdicts):
    rows = tuple(verdicts)
    require(rows and all(z is None or type(z) is bool for z in rows), "invalid logic")
    if False in rows:
        return False
    return None if None in rows else True


def guard_ok(guard):
    return guard["valid"] and all(x["byte_pass"] is True for x in guard["lanes"])


def by_method(roles, values):
    require(
        len(values) == len(roles) == 8 and sorted(roles) == sorted(list(f.METHODS) * 2),
        "copy count",
    )
    return {
        name: together(z for k, z in zip(roles, values, strict=True) if k == name)
        for name in f.METHODS
    }


def label(observed, prediction):
    wrong = [k for k, v in observed.items() if v is not None and v != (k in prediction)]
    unknown = [k for k, v in observed.items() if v is None]
    return {
        "contradicted": wrong,
        "unresolved": unknown,
        "status": "refuted" if wrong else "unresolved" if unknown else "match",
    }


def inversions(series):
    require(len(series) == 3, "registered cuts")
    return [
        [f.POINTS[a], f.POINTS[b]]
        for a, b in combinations(range(3), 2)
        if series[a] is True and series[b] is False
    ]


def grid(series):
    """Describe sampled observations. Never estimate a continuous Fmax."""
    flips = inversions(series)
    if flips:
        return {"monotonic": False, "changes": flips, "possible_first_pass": []}
    possible = [
        i
        for i in range(4)
        if all(z is None or z == (i <= k) for k, z in enumerate(series))
    ]
    require(possible, "invalid grid")
    return {"monotonic": True, "changes": [], "possible_first_pass": possible}


def partition(rows, assignment, endpoint):
    predicted = assignment["predicted_order"]
    roles = assignment["roles"]
    bad = [tag for tag in f.TAGS if not guard_ok(rows[tag]["guard"])]
    decisions = {}
    lane_history = {(tag, i): [] for tag in f.TAGS for i in range(8)}
    for count, point in enumerate(f.POINTS, 1):
        vetoes = [tag for tag in f.TAGS if not rows[tag][point]["valid"]]
        valid = not (bad or vetoes)
        failures = []
        singles = {}
        for tag in f.TAGS:
            tested = rows[tag][point]
            vals = []
            for i, item in enumerate(tested["lanes"]):
                observed = item[endpoint + "_pass"] if valid else None
                vals.append(observed)
                lane_history[tag, i].append(observed)
                if observed is False:
                    failures.append([tag, i + 6, roles[i]])
            singles[tag] = by_method(roles, vals)
        observed = {m: together(row[m] for row in singles.values()) for m in f.METHODS}
        expected = predicted[:count]
        decisions[point] = {
            "period_ps": assignment["probes"][f.TAGS[0]]["periods_ps"][point],
            "predicted_bit_set": expected,
            "observed": observed,
            "passes": [m for m in predicted if observed[m] is True],
            "failures": failures,
            "probe_vetoes": vetoes,
            **label(observed, expected),
        }
        if not valid:
            decisions[point]["status"] = "vetoed"
    history = {
        m: grid([decisions[p]["observed"][m] for p in f.POINTS]) for m in f.METHODS
    }
    counterexamples = [
        {
            "tag": tag,
            "lane": i + 6,
            "method": roles[i],
            "series": s,
            "changes": inversions(s),
        }
        for (tag, i), s in lane_history.items()
        if inversions(s)
    ]
    return {
        "guard_vetoes": bad,
        "cuts": decisions,
        "series": history,
        "lane_nonmonotonic": counterexamples,
        "statuses": dict(Counter(z["status"] for z in decisions.values())),
    }


def joint(left, right):
    """Strict reversals of first *grid* pass, conditional on monotone completion.

    The periods differ across assignments. An identical first-pass index is a
    tie at the grid resolution. Never break it using a predicted ranking.
    """
    if any(
        p["lane_nonmonotonic"] or any(not s["monotonic"] for s in p["series"].values())
        for p in (left, right)
    ):
        return {"status": "nonmonotonic"}

    def orders(table):
        positions = table["series"]
        for values in product(
            *(positions[m]["possible_first_pass"] for m in f.METHODS)
        ):
            yield dict(zip(f.METHODS, values, strict=True))

    def relations(row):
        return tuple((row[a] > row[b]) - (row[a] < row[b]) for a, b in PAIRS)

    def winner(row):
        best = min(row.values())
        first = [k for k, v in row.items() if v == best]
        return first[0] if best < 3 and len(first) == 1 else None

    totals = set()
    winners = set()
    reversed_pairs = {a + "-" + b: set() for a, b in PAIRS}
    for u, v in product(orders(left), orders(right)):
        flips = [a * b == -1 for a, b in zip(relations(u), relations(v), strict=True)]
        for key, flip in zip(reversed_pairs, flips, strict=True):
            reversed_pairs[key].add(flip)
        totals.add(sum(flips))
        a, b = winner(u), winner(v)
        winners.add(
            "tied_or_censored" if None in (a, b) else "same" if a == b else "switch"
        )
    return {
        "status": "conditional_grid",
        "strict_reversals": sorted(totals),
        "winner_change": sorted(winners),
        "pairs": {k: sorted(s) for k, s in reversed_pairs.items()},
    }


def counts(observed, guesses):
    """An error interval over all binary completions of unavailable labels."""
    n = len(observed)
    require(
        n > 0 and n == len(guesses) and all(type(v) is bool for v in guesses),
        "forecast support",
    )
    outcomes = Counter(
        "missing"
        if v is None
        else "correct"
        if v == p
        else "false_pass"
        if p
        else "false_fail"
        for v, p in zip(observed, guesses, strict=True)
    )
    errors = outcomes["false_pass"] + outcomes["false_fail"]
    return {
        "n": n,
        **{k: outcomes[k] for k in ("missing", "correct", "false_pass", "false_fail")},
        "errors": [errors, errors + outcomes["missing"]],
    }


def contrast(observed, before, after):
    """Use the same unknown binary truth for both predictions in each cell."""
    delta = [0, 0]
    disagreement = 0
    for y, x, z in zip(observed, before, after, strict=True):
        if x == z:
            continue
        disagreement += 1
        differences = [
            int(z != v) - int(x != v) for v in ([y] if y is not None else [False, True])
        ]
        delta = [delta[0] + min(differences), delta[1] + max(differences)]
    return {"changed_predictions": disagreement, "after_minus_before_errors": delta}


def loss(values):
    return [values.count(False), values.count(False) + values.count(None)]


def excess(limits, pick):
    """Sharp extrema. Compare to distinct rivals so a choice cannot lose to itself."""
    own = limits[pick]
    rivals = [v for k, v in limits.items() if k != pick]
    return [max(0, own[j] - min(r[1 - j] for r in rivals)) for j in (0, 1)]


def held_out(rows, assignment, endpoint):
    """Per-word guards, independently of the all-five primary suite."""
    methods = assignment["roles"]
    measured = []
    guesses = {p: [] for p in RULES}
    cells = {m: [] for m in f.METHODS}
    events = []
    for tag, point in product(f.TAGS[1:], f.POINTS):
        test = rows[tag][point]
        forecast = assignment["probes"][tag]
        require(forecast["held_out_in_calibration"], "calibration leakage")
        eligible = guard_ok(rows[tag]["guard"]) and test["valid"]
        labels = [x[endpoint + "_pass"] if eligible else None for x in test["lanes"]]
        measured.extend(labels)
        decisions = by_method(methods, labels)
        events.append(
            {"probe": tag, "point": point, "qualified": eligible, "pass": decisions}
        )
        for m, outcome in decisions.items():
            cells[m].append(outcome)
        for p in RULES:
            guesses[p].extend(forecast["bit_predictions"][p][point])
    require(len(measured) == 96 and len(events) == 12, "different test cohort")
    bounds = {m: loss(items) for m, items in cells.items()}
    chosen = {r: assignment["choices"][r]["pick"] for r in RULES}
    return {
        "tests": events,
        "lane_predictions": {p: counts(measured, guesses[p]) for p in RULES},
        "paired": {
            p: contrast(measured, guesses[p], guesses["fitted"]) for p in RULES[:-1]
        },
        "choices": chosen,
        "methods": {
            m: {"failures": bounds[m], "excess": excess(bounds, m)} for m in f.METHODS
        },
        "pick_excess": {p: excess(bounds, m) for p, m in chosen.items()},
    }
