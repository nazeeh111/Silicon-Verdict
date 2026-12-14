"""Independent corner enumeration with both bus assignments and a moving oracle."""

from fractions import Fraction
from itertools import product

from .panel import METHODS


def need(x, error):
    if not x:
        raise ValueError(error)


def check_task(panel, picks, radius, masks):
    items = {}
    for label in METHODS:
        entry = panel[label]
        items[entry["mapped"]] = (int(entry["left_tt"]), int(entry["right_tt"]))
    assignments = list(items)
    a, b = [assignments.index(panel[label]["mapped"]) for label in picks]
    bounds = []
    for left, right in items.values():
        bounds.append(
            tuple(
                max(left * v, right * v)
                for v in (1_000_000 - radius, 1_000_000 + radius)
            )
        )

    def loss(cost):
        oracle = min(cost)
        return Fraction(100 * (cost[a] - oracle), oracle) - Fraction(
            100 * (cost[b] - oracle), oracle
        )

    # Enumerate the binary corners for the orientation maxima. Both
    # orientations for one graph reach each bound by moving together.
    values = [loss(case) for case in product(*bounds)]
    low, high = min(values), max(values)
    need(
        len(masks) == 2 and all(type(m) is int and 0 <= m < len(values) for m in masks),
        "mask length",
    )
    for mark, expected in zip(masks, (low, high)):
        v = [pair[(mark // 2**k) % 2] for k, pair in enumerate(bounds)]
        need(loss(v) == expected, "witness misses extreme")
    ordinary = loss([max(x) for x in items.values()])
    return ordinary, low, high, len(values)


def verify(rows, choices, key, result):
    ids = sorted(rows)
    n = len(ids)
    need(result["tasks"] == ids, "witness order")
    first, second = key.split("_vs_")
    count = 0
    expected = {0, 1000, 5000, 10000, 20000, 50000, 100000}
    crossover = result["first_ambiguous_ppm"]
    if crossover is None:
        expected.add(999999)
    else:
        need(type(crossover) is int and 0 <= crossover <= 999999, "radius")
        expected.add(crossover)
        if crossover:
            expected.add(crossover - 1)
    need([s["ppm"] for s in result["probes"]] == sorted(expected), "missing boundary")
    for s in result["probes"]:
        radius = s["ppm"]
        need(len(s["high_masks"]) == n, "altered population")
        totals = [0, 0, 0]
        by_task = {}
        for j, task in enumerate(ids):
            labels = choices[task]
            record = check_task(
                rows[task], [labels[first], labels[second]], radius, s["high_masks"][j]
            )
            for k in range(3):
                totals[k] += record[k]
            by_task[task] = record
            count += record[-1]
        start, lo, hi = totals
        exact = [Fraction(*r) for r in s["exact_pp"]]
        need(
            exact == [lo / n, hi / n] and list(map(float, exact)) == s["mean_pp"],
            "wrong interval",
        )
        need(float(start / n) == result["original_mean_pp"], "original effect")
        ambiguous = lo <= 0 <= hi
        need(
            ambiguous == (crossover is not None and radius >= crossover),
            "violated sign threshold",
        )
        if not ambiguous:
            need(s["tasks"] is s["fewest_tasks"] is None, "spurious changes")
            continue
        moves = {
            k: (v[0] - v[1] if start > 0 else v[2] - v[0]) for k, v in by_task.items()
        }
        prefix = s["tasks"]
        size = s["fewest_tasks"]
        need(
            size == len(prefix)
            and prefix == sorted(ids, key=lambda k: (-moves[k], k))[:size],
            "unexpected prefix",
        )
        need(sum(moves[t] for t in prefix) >= abs(start), "insufficient movement")
        need(
            not size or sum(moves[t] for t in prefix[:-1]) < abs(start),
            "unneeded perturbation",
        )
    return count
