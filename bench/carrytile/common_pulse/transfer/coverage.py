"""Sensitivity to a one-eighth coverage floor on two existing timing models."""

import argparse
from fractions import Fraction
from functools import cache
from itertools import product
from pathlib import Path

from . import balance, protect, study, verify
from .verify import need, require_equal

HERE = Path(__file__).resolve().parent
PLAN = "b848026d734fba236105dd4163fee27b8406df38e18b9efe560e3d6201631437"
RECORD = HERE / "coverage.json"
SCOPE = ((1, 3), (1, 4), (2, 6))
POP = 1 << 65


def upper(table, hits, n, g):
    """Exact maximin count from local starts, with the controlling band(s)."""
    need((hits, n) in SCOPE and 1 <= g <= 650, "unsupported budget or tolerance")
    bands = balance.bands(table, g, hits)
    costs = range(hits, n - 2 * hits + 1)
    # Once each of the three disjoint bands has its mandatory slots,
    # at most one band can take one more. No band receives over two.
    frontier = [
        [max((m for m, _, _ in balance.candidates(pair, hits, k, 2 * g + 1)), default=0)
         for k in costs]
        for pair in bands
    ]
    allocations = [v for v in product(costs, repeat=3) if sum(v) <= n]
    best = max(min(row[k - hits] for row, k in zip(frontier, v, strict=True))
               for v in allocations)
    return best, frontier


def last_possible(score, target):
    """Largest feasible integer, with sentinels for no solution and censoring."""
    lo, hi = 0, 651
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if score(mid) >= target:
            lo = mid
        else:
            hi = mid
    return lo


def check_sides(raw, hits, n, g, best, frontier):
    """Independently partition raw slots and find an attaining schedule."""
    groups = protect.cells(raw, g, hits)
    for region, row in zip(groups, frontier, strict=True):
        possibilities = protect.choices(region, g, hits)
        bounds = [max((m for k, m in possibilities if k == cost), default=0)
                  for cost in range(hits, n - 2 * hits + 1)]
        # For one hit, an additional slot can always be parked outside
        # every active cell. Only the maximum using up to two slots matters.
        if len(bounds) == 2:
            bounds[1] = max(bounds)
            row = [row[0], max(row)]
        need(bounds == row, "different band maxima")
    answer = protect.best_grid(groups, g, hits, n)
    if best == 0:
        need(answer is None, "a positive floor was missed")
        return None
    need(answer and -answer[0] == best, "different best minimum")
    witness = protect.coverage(raw, answer[2], hits, g)
    need(int(witness["minimum"]) == best and -answer[1] == int(witness["mass"]),
         "direct score mismatch")
    return witness


def compute():
    study.original.trusted(HERE / "coverage-plan.md", PLAN)
    table = study.table("both")
    ranges = balance.partition(table)
    raw = list(verify.population(verify.inputs()["both"]))
    bands = protect.cells(raw, 1, 1)
    require_equal(ranges, [(r[0][0], r[-1][1]) for _, r in bands], "band limits")
    need(all(b[0] - a[1] >= 1301 for a, b in zip(ranges, ranges[1:])), "nearby bands")
    results = []

    @cache
    def search(hits, n, g):
        return upper(table, hits, n, g)

    for hits, n in SCOPE:
        for target in (1, POP // 8):
            end = last_possible(lambda g: search(hits, n, g)[0], target)
            item = {
                "hits": hits, "budget": n, "minimum_count": str(target),
                "last_ps": end, "censored": end == 650, "bounds": [],
            }
            for g in (end, end + 1):
                if not 1 <= g <= 650:
                    continue
                best, local = search(hits, n, g)
                need((best >= target) == (g == end), "threshold mismatch")
                witness = check_sides(raw, hits, n, g, best, local)
                if witness:
                    score = study.rate(table, [], witness["levels_ps"], g, hits)
                    require_equal(score["by_configuration"], witness["by_configuration"],
                                  "different input counts")
                item["bounds"].append({
                    "clock_ps": g, "best_minimum": str(best), "witness": witness,
                    "band_maxima": [list(map(str, row)) for row in local],
                })
            results.append(item)
    return {
        "schema": "sv-clock-eighth-1", "decision": "HOLD", "approved": False,
        "device_tested": False, "plan_sha256": PLAN, "query": "both", "model_ps": 25,
        "order": study.PAIRS, "band_order": ["ff", "tt", "ss"],
        "inputs": str(POP), "thresholds": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = compute()
    encoded = study.encode(result)
    if args.write and not RECORD.exists():
        with RECORD.open("xb") as stream:
            stream.write(encoded)
    need(RECORD.read_bytes() == encoded, "changed sensitivity results")
    for row in result["thresholds"]:
        print(row["hits"], "required per comparison,", row["budget"], "settings, floor",
              Fraction(int(row["minimum_count"]), POP), "last", row["last_ps"], "ps")
        for b in row["bounds"]:
            print(b["clock_ps"], "ps", Fraction(int(b["best_minimum"]), POP),
                  b["witness"] and b["witness"]["levels_ps"])
    print("Static timing model only. HOLD.")
