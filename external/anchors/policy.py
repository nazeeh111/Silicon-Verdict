"""Fit four-reading policies using the development devices only."""

from fractions import Fraction
from functools import lru_cache
from itertools import combinations

from .data import (
    ANCHORS,
    DONORS,
    HELD,
    OPTIONS,
    complete,
    content,
    cost,
    digest,
    distance,
    encode,
    read,
    require,
    signs,
    spread,
    targets,
)

UNIT = 10**12
OPTIMIZE = ("Decision", "Fit", "Distance")
METHODS = (*OPTIMIZE, "Center", "Speed", "Interpolate")
PAIRS = tuple(combinations(HELD, 2))


def units(term):
    require(term >= 0, "negative training loss")
    n, d = term.as_integer_ratio()
    return (2 * n * UNIT + d) // (2 * d)


def outcome(ci, cj, first):
    return (ci if first else cj) / min(ci, cj) - 1


@lru_cache(maxsize=1)
def geometry():
    return tuple(tuple(distance(t, a) for a in ANCHORS) for t in targets())


@lru_cache(maxsize=1)
def coverage():
    # Every set is sorted. min keeps the lower index at a tie.
    distances = geometry()
    return {s: bytes(min(s, key=row.__getitem__) for row in distances) for s in OPTIONS}


def penalties(measurements, devices):
    first = []
    second = []
    pairs = list(combinations(devices, 2))
    for t in targets():
        regrets = [0] * 27
        errors = [0] * 27
        for i, j in pairs:
            ci = cost(measurements[i][t])
            cj = cost(measurements[j][t])
            truth = spread(ci, cj)
            for a, key in enumerate(ANCHORS):
                predicted = spread(
                    cost(measurements[i][key]), cost(measurements[j][key])
                )
                regrets[a] += units(outcome(ci, cj, predicted <= 0))
                errors[a] += units((predicted - truth) ** 2)
        first.append(regrets)
        second.append(errors)
    return first, second


def losses(table):
    return {
        s: sum(row[j] for row, j in zip(table, idx, strict=True))
        for s, idx in coverage().items()
    }


def optimize(samples):
    usable = [k for k in DONORS if complete(samples[k])]
    require(len(usable) >= 4, "fewer than four complete development devices")
    r, e = penalties(samples, usable)
    objectives = [losses(table) for table in (r, e, geometry())]
    issued = {}
    for name, ledger in zip(OPTIMIZE, objectives, strict=True):
        best = min(ledger.values())
        tied = sorted(s for s, score in ledger.items() if score == best)
        issued[name] = {"set": tied[0], "ties": len(tied), "score": best}
    table = encode(
        [
            ("a", "b", "c", "d", *OPTIMIZE),
            *((*s, *(obj[s] for obj in objectives)) for s in OPTIONS),
        ]
    )
    return usable, issued, objectives, table


def choose(method, screen, distances, i, j, values):
    """Return signed spread (positive chooses j), or None on a missing input."""
    if any(values[k][ANCHORS[a]] is None for a in screen for k in (i, j)):
        return None
    nearest = min(screen, key=lambda a: (distances[a], a))

    def predicted(a):
        v, w = values[i][ANCHORS[a]], values[j][ANCHORS[a]]
        if method == "Speed":
            return spread(w[0], v[0])
        return spread(cost(v), cost(w))

    if method == "Interpolate":
        weights = [Fraction(1, distances[a]) for a in screen]
        return sum(
            x * predicted(a) for a, x in zip(screen, weights, strict=True)
        ) / sum(weights)
    return predicted(nearest)


def predict(sets, readings):
    require(
        set(readings) == set(HELD)
        and all(set(q) == set(ANCHORS) for q in readings.values()),
        "calibration readings only",
    )
    screens = {k: v["set"] for k, v in sets.items()}
    screens.update(Center=(13,), Speed=screens["Decision"], Interpolate=screens["Fit"])
    rows = [("vdd", "vbbn", "vbbp", "left", "right", *METHODS)]
    for t, gap in zip(targets(), geometry(), strict=True):
        for i, j in PAIRS:
            row = []
            for m in METHODS:
                selected = screens[m]
                v = choose(m, selected, gap, i, j, readings)
                row.append(
                    "-" if v is None else ("L" if v < 0 else "R" if v > 0 else "=")
                )
            rows.append((*t, i, j, *row))
    return encode(rows)


def issue(blob):
    data = read(blob, "fit")
    train = {k: data[k] for k in DONORS}
    calibrate = {k: data[k] for k in HELD}
    used, sets, _, table = optimize(train)
    forecast = predict(sets, calibrate)
    counts = {
        k: {
            "usable": sum(v is not None for v in s.values()),
            "total": len(s),
            "current_signs": signs(s),
        }
        for k, s in data.items()
    }
    unique = sorted(set().union(*(item["set"] for item in sets.values())))
    summary = {
        "schema": "sv-external-anchor-v1",
        "project_hardware": False,
        "fabrication_approval": False,
        "source": "10.18419/DARUS-5866",
        "complete_development": used,
        "files": counts,
        "training_sets": len(OPTIONS),
        "rules": sets,
        "union_indices": unique,
        "acquired_per_evaluation_device": len(ANCHORS),
        "target_settings": len(targets()),
        "pairs_per_target": len(PAIRS),
        "fit_sha256": digest(blob),
        "table_sha256": digest(table),
        "forecast_sha256": digest(forecast),
        "ranking": "L selects first, R selects second, = predicts a tie and selects first, - withholds",
    }
    return {
        "objectives.csv": table,
        "choices.csv": forecast,
        "issue.json": content(summary),
    }
