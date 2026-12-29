"""Select a bypass depth and predict clearance from archived F layouts only."""

import argparse
from fractions import Fraction as Q
from functools import lru_cache
from itertools import product
from pathlib import Path

from bench.carrytile.orders import reference, schedule
from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from ..encoded.layout import analyze
from ..encoded.layout.forecast import blend, fit

HERE = Path(__file__).resolve().parent
PLAN = HERE / "plan.md"
LOCK = HERE / "forecast.json"
DEPTHS = (112, 108)
ORDERS = schedule.ORDER
CORNERS = schedule.CORNERS
WIDTHS = schedule.WIDTHS
SPACES = tuple(product(ORDERS, CORNERS, range(2)))
LEARN = tuple(product(WIDTHS, SPACES))
TARGET = 250_000
RULES = ("transfer", "linear", "pooled", "fitted")
MODES = {f"{name}-b{d}": (name, d) for d, name in product(DEPTHS, ORDERS)}


def key(order, t, c):
    return f"{order}/{t}/{c}"


def mean(values):
    return sum(values, Q(0)) / len(values)


def evidence():
    scores = schedule.read()[0]
    bypass, views = reference.read()
    result = {}
    for w, (order, t, c) in LEARN:
        name = f"{order}-f{w}"
        view = name + "-" + t
        measured = views[view]["taps_fs"][("rise", "fall")[c]]
        step = Q(measured[3] - measured[0], 8)
        periods = [
            scores[name, t, u, c, l, b, e]
            for u, l, b, e in product(range(2), range(2), range(32), range(2))
        ]
        controls = [p for row in bypass[view][c::2] for p in row]
        require(step > 0 and len(periods) == len(controls) == 256, "group shape")
        result[w, order, t, c] = (min(periods) - max(controls), step)
    return result


def choose(data):
    require(set(data) == {(w, *s) for w, s in LEARN}, "missing training group")
    worst = [min(g + lead * step for g, step in data.values()) for lead in range(9)]
    require(worst[-1] >= TARGET, "no advance meets all groups")
    return next(i for i, x in enumerate(worst) if x >= TARGET), worst


def estimates(data, panel, omit=None):
    order, t, c = panel
    step = data[8 if omit is None else omit, *panel][1]

    def estimate(name):
        samples = [
            Q(gap) / slope
            for w in WIDTHS
            if w != omit
            for gap, slope in (data[w, name, t, c],)
        ]
        return mean(samples) * step

    return (estimate(order), estimate(next(k for k in ORDERS if k != order)))


def train(data):
    rows = []
    for width, panel in LEARN:
        a, b = estimates(data, panel, width)
        target, _ = data[width, *panel]
        rows.append((a, b, target, 1))
    t = fit(rows)

    def loss(p):
        return sum(abs(z - blend(x, y, p)) for x, y, z, _ in rows)

    points = {Q(0), Q(1)}
    for x, y, z, _ in rows:
        if x != y:
            v = Q(z - y, x - y)
            if 0 <= v <= 1:
                points.add(v)
    require(t == min(points, key=lambda v: (loss(v), v)), "cross-validation tie rule")
    return t, loss(t) / len(rows)


def calculate(data):
    advance, worst = choose(data)
    require(112 - advance == DEPTHS[1], "unexpected choice")
    t, error = train(data)
    answers = {}
    for mode, (order, depth) in MODES.items():
        for corner, c in product(CORNERS, (0, 1)):
            panel = order, corner, c
            gap, step = data[8, *panel]
            delta = (112 - depth) * step
            x, y = estimates(data, panel)
            values = (gap, gap + delta, mean([x, y]) + delta, blend(x, y, t) + delta)
            answers[key(mode, corner, c)] = {
                k: str(v) for k, v in zip(RULES, values, strict=True)
            }
    return {
        "schema": "sv-bypass-forecast-1",
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "measurements": 0,
        "evidence": "prediction_from_old_extracted_timing",
        "plan": digest(PLAN.read_bytes()),
        "arithmetic": schedule.FILES,
        "bypass": reference.TABLE,
        "views": reference.FILES[analyze.HERE / "views.json"],
        "advance": advance,
        "required_fs": TARGET,
        "minimum_by_advance_fs": list(map(str, worst)),
        "training": {
            str(w) + "/" + key(*k): [g, str(step)]
            for (w, *k), (g, step) in data.items()
        },
        "same_order_weight": str(t),
        "training_cv_mae_fs": str(error),
        "predicted_fs": answers,
    }


@lru_cache(maxsize=1)
def locked():
    current = calculate(evidence())
    require(LOCK.read_bytes() == formatted(current), "forecast mismatch")
    return current


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    current = calculate(evidence())
    raw = formatted(current)
    if args.out:
        write(args.out, {LOCK.name: raw})
    require(((args.out or HERE) / LOCK.name).read_bytes() == raw, "forecast")
    print(
        "Advance",
        current["advance"],
        "same-order weight",
        current["same_order_weight"],
        "training MAE in ps",
        round(float(Q(current["training_cv_mae_fs"]) / 1000), 3),
        "lowest predicted fs",
        current["minimum_by_advance_fs"][current["advance"]],
        digest(raw),
    )
