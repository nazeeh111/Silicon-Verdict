"""Verify least-covered configurations by enumerating cells of equal membership."""

import argparse
import json
from pathlib import Path

from . import verify as raw
from .verify import need, require_equal

HERE = Path(__file__).resolve().parent
PLAN = "d507bcc26d7b56313d59ac2dc74b7f6e8440fe9875ebb15a7618aaf1707ab189"
KNOWN = "c61b565804fa1d0ccdfd243deb96a7e8a563d6d0bbf018797e63551916ff12a2"
ORDER = (1, 0, 2)


def cells(cases, clock, hits):
    """Partition the integer line at starts and immediately after ends."""
    step = 2 * clock + 1
    bands = []
    for corner in ORDER:
        intervals = []
        for i, row, _, mass in cases:
            if i % 3 != corner or not row["direction"]:
                continue
            lo, hi = raw.interval(row, clock)
            if hi >= lo + step * (hits - 1):
                intervals.append((lo, hi, i // 3, mass))
        cuts = sorted({x for l, h, _, _ in intervals for x in (l, h + 1)})
        sections = []
        for left, stop in zip(cuts, cuts[1:]):
            members = frozenset(i for i, (a, b, _, _) in enumerate(intervals) if a <= left <= b)
            if members:
                sections.append((left, stop - 1, members))
        bands.append((intervals, sections))
    return bands


def choices(problem, clock, hits):
    """Retain the largest sum and earliest witness for each local minimum."""
    intervals, sections = problem
    best = {}

    def register(selected, points):
        counts = [0, 0]
        for index in selected:
            _, _, assignment, mass = intervals[index]
            counts[assignment] += mass
        if min(counts) == 0:
            return
        key = len(points), min(counts)
        candidate = -sum(counts), points
        if key not in best or candidate < best[key]:
            best[key] = candidate

    # The budgets at issue leave at most two useful levels per corner
    # if every corner is to receive the required number.
    for i, (x, _, first) in enumerate(sections):
        if hits == 1:
            register(first, (x,))
        for lo, hi, second in sections[i:]:
            y = max(lo, x + 2 * clock + 1)
            if y <= hi:
                register(first & second if hits == 2 else first | second, (x, y))
    return best


def best_grid(groups, clock, hits, budget):
    # State is (spent, minimum across all processed layouts). Retaining only
    # the best sum, then earliest prefix, is exact for identical states.
    states = {(0, 1 << 66): (0, ())}
    for i, region in enumerate(groups):
        options = choices(region, clock, hits)
        new = {}
        for (spent, floor), (loss, left) in states.items():
            for (cost, m), (value, right) in options.items():
                if spent + cost + (2 - i) * hits > budget:
                    continue
                row = spent + cost, min(floor, m)
                candidate = (loss + value, left + right)
                if row not in new or candidate < new[row]:
                    new[row] = candidate
        states = new
    best = None
    for (spent, floor), (loss, levels) in states.items():
        need(spent in (budget, budget - 1), "unaccounted slack")
        if spent < budget:
            levels = (clock + 1,) + levels
        result = -floor, loss, levels
        if best is None or result < best:
            best = result
    return best


def coverage(data, x, hits, clock):
    need(
        all(type(k) is int and k > clock for k in x)
        and all(b - a > 2 * clock for a, b in zip(x, x[1:])), "request envelope"
    )
    totals = [0] * 6
    for i, case, _, weight in data:
        if case["direction"] and raw.score(case, x, clock, hits):
            totals[i] += weight
    return {
        "levels_ps": list(x),
        "mass": str(sum(totals)),
        "minimum": str(min(totals)),
        "by_configuration": list(map(str, totals)),
    }


def verify(doc):
    raw.earlier.trusted(HERE / "balance-plan.md", PLAN)
    prior = json.loads(raw.earlier.trusted(HERE / "results.json", KNOWN))
    table = list(raw.population(raw.inputs()["both"]))
    intervals = cells(table, 1, 1)
    ranges = [[parts[0][0], parts[-1][1]] for _, parts in intervals]
    need(
        min(ranges[i + 1][0] - ranges[i][1] for i in (0, 1)) >= 1301
        and ranges[0][0] - 651 >= 1301, "band separation"
    )
    expected = {
        "schema": "sv-clock-floor-1", "decision": "HOLD", "device_tested": False,
        "approved": False, "plan_sha256": PLAN, "model_ps": 25, "clock_ps": 25,
        "bands_at_1_ps": ranges, "band_order": ["ff", "tt", "ss"],
        "order": raw.VERSIONS, "rules": {},
    }
    extra = []
    for hits in (1, 2):
        item = doc["rules"][str(hits)]
        bound = item["tolerance"]
        end, points = bound["largest_ps"], bound["levels_ps"]
        budget = 4 if hits == 1 else 6
        need(type(end) is int and 1 <= end < 650 and len(points) == budget, "wrong tolerance")
        need(int(coverage(table, points, hits, end)["minimum"]) > 0, "bad clock witness")
        local = {}
        for g in (end, end + 1):
            groups = cells(table, g, hits)
            local[g] = [
                min((n for n, _ in choices(region, g, hits)), default=None)
                for region in groups
            ]
            possible = all(local[g]) and sum(local[g]) <= budget
            need(possible == (g == end), "not the last possible tolerance")
        audited = {
            "least_positive_budget": 3 * hits,
            "tolerance": {
                "largest_ps": end, "censored": False, "levels_ps": points,
                "band_demands": local[end], "next_band_demands": local[end + 1],
            },
            "budgets": {},
        }
        for n in (4, 3 * hits):
            record = item["budgets"][str(n)]
            mean_grid = record["mean"]["levels_ps"]
            need(len(mean_grid) == n, "wrong level count")
            reference = coverage(table, mean_grid, hits, 25)
            if n == 4:
                case, = [v for v in prior["frontier"]
                         if (v["clock_ps"], v["demand"], v["budget"]) == (25, hits, n)]
                require_equal(mean_grid, case["both"]["free"]["levels_ps"], "prior mean grid")
            else:
                spans = raw.limits(table, 25, hits)[1]
                extra.append((26, 51, hits, n, spans, [(int(reference["mass"]), mean_grid)]))
            answer = best_grid(cells(table, 25, hits), 25, hits, n)
            if n < 3 * hits:
                need(answer is None and int(reference["minimum"]) == 0, "positive below lower bound")
                fair = reference
            else:
                need(answer is not None, "no positive witness")
                least, total, points = answer
                fair = coverage(table, points, hits, 25)
                need(-least == int(fair["minimum"]) > 0 and -total == int(fair["mass"]),
                     "different balanced score")
            audited["budgets"][str(n)] = {"mean": reference, "balanced": fair}
        expected["rules"][str(hits)] = audited
    require_equal(doc, expected, "changed balance or threshold")
    return extra


def read():
    b = (HERE / "balance.json").read_bytes()
    doc = json.loads(b)
    need(b == (raw.earlier.canonical(doc) + "\n").encode(), "noncanonical response")
    return doc


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--optimal", action="store_true")
    args = ap.parse_args()
    extra_checks = verify(read())
    if args.optimal:
        raw.optimize([*raw.problems(raw.read()), *extra_checks])
    print("Four maximin decisions, both positive-budget minima and both tolerance limits verified. HOLD.")
