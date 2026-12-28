"""Post hoc maximin coverage and positive-exposure tolerance limits."""

import argparse
from itertools import product
from pathlib import Path

from . import study
from .. import grid

PLAN = "d507bcc26d7b56313d59ac2dc74b7f6e8440fe9875ebb15a7618aaf1707ab189"
HERE = Path(__file__).resolve().parent
RESULT = HERE / "balance.json"
SEQUENCE = (1, 0, 2)  # fast, typical and slow bands in increasing period order


def bands(table, clock, demand):
    pools = [[[], []] for i in range(3)]
    for row in table.values():
        span = grid.windows(row, clock, 25)
        if span is not None and span[1] - span[0] >= (demand - 1) * (2 * clock + 1):
            layout, corner = divmod(row["config"], 3)
            pools[corner][layout].append((*span, row["weight"]))
    return [pools[i] for i in SEQUENCE]


def partition(table):
    limits = []
    for pair in bands(table, 1, 1):
        points = [pt for windows in pair for a, b, _ in windows for pt in (a, b)]
        limits.append((min(points), max(points)))
    # All later windows are subsets and the largest allowed spacing is 1301.
    study.require(
        all(later[0] - earlier[1] >= 1301 for earlier, later in zip(limits, limits[1:]))
        and limits[0][0] > 651 + 1301,
        "corner decomposition is not justified",
    )
    return limits


def opportunity(pair, step, demand):
    """Try the one or two slots available to this band.

    With demand two, disjoint layout windows might each support a pair.
    None means this band cannot fit its allowance of two slots, which
    differs from proving that no number of settings would suffice.
    """
    for (a, b, _), (l, r, _) in product(*pair):
        t = max(a, l)
        if min(b, r) >= t + (demand - 1) * step:
            return [t + j * step for j in range(demand)]
    if demand == 1 and all(pair):
        for x, y in (pair, pair[::-1]):
            a = min(l for l, _, _ in x)
            b = max(r for _, r, _ in y)
            if b - a >= step:
                return [a, b]
    return None


def sufficient(table, demand, clock):
    budget = 4 if demand == 1 else 6
    step = 2 * clock + 1
    parts = [opportunity(pair, step, demand) for pair in bands(table, clock, demand)]
    sizes = [len(p) if p else None for p in parts]
    if not all(parts) or sum(sizes) > budget:
        return sizes, None
    levels = [t for block in parts for t in block]
    if len(levels) < budget:
        levels.insert(0, clock + 1)
    return sizes, levels


def threshold(table, demand):
    low, high = 0, 651
    while high > low + 1:
        clock = (low + high) // 2
        if sufficient(table, demand, clock)[1]:
            low = clock
        else:
            high = clock
    study.require(low > 0, "no positive-coverage tolerance")
    sizes, levels = sufficient(table, demand, low)
    return {
        "largest_ps": low,
        "censored": low == 650,
        "levels_ps": levels,
        "band_demands": sizes,
        "next_band_demands": sufficient(table, demand, high)[0] if low < 650 else None,
    }


def candidates(pair, demand, count, step=51):
    """One or two requests in a band. Move a useful request left to a boundary."""
    starts = sorted({l for group in pair for l, _, _ in group})
    for x in starts:
        choices = [(x,)] if count == 1 else [
            (x, y) for y in sorted({x + step, *(l for l in starts if l > x + step)})
        ]
        for points in choices:
            values = tuple(sum(
                weight for a, b, weight in group
                if sum(a <= p <= b for p in points) >= demand
            ) for group in pair)
            if min(values) > 0:
                yield min(values), sum(values), points


def best_balanced(table, demand, budget, mean_grid):
    if budget < 3 * demand:
        return mean_grid
    pools = bands(table, 25, demand)
    # At most one spare setting. If the setting earns no extra credit,
    # the earliest permissible padding point is 26 ps, outside every band.
    menus = {}
    for i in range(3):
        for k in range(demand, budget - 2 * demand + 1):
            menus[i, k] = list(candidates(pools[i], demand, k))
    possibilities = []
    for counts in product(range(demand, budget - 2 * demand + 1), repeat=3):
        if sum(counts) > budget:
            continue
        groups = [menus[i, k] for i, k in enumerate(counts)]
        if not all(groups):
            continue
        floor = min(max(r[0] for r in group) for group in groups)
        best = [min((-mass, pts) for least, mass, pts in group if least >= floor)
                for group in groups]
        points = ((26,) if sum(counts) < budget else ()) + sum((pts for _, pts in best), ())
        possibilities.append((-floor, sum(loss for loss, _ in best), points))
    study.require(possibilities, "no all-configuration result at the expected bound")
    return min(possibilities)[2]


def detail(table, points, demand):
    credit = study.rate(table, [], points, 25, demand)
    return {"levels_ps": list(points), **{k: v for k, v in credit.items() if k != "panel_indices"}}


def compute():
    study.original.trusted(HERE / "balance-plan.md", PLAN)
    table = study.table("both")
    ranges = partition(table)
    out = {
        "schema": "sv-clock-floor-1",
        "decision": "HOLD",
        "device_tested": False,
        "approved": False,
        "plan_sha256": PLAN,
        "model_ps": 25, "clock_ps": 25,
        "bands_at_1_ps": ranges,
        "order": study.PAIRS,
        "band_order": ["ff", "tt", "ss"],
        "rules": {},
    }
    for d in (1, 2):
        sizes, witness = sufficient(table, d, 25)
        study.require(witness and sizes == [d] * 3, "minimum needs separate analysis")
        runs = {}
        for n in sorted({4, 3 * d}):
            mean_value, mean_grid = study.problem(table, 25, d).free(n)
            fair = best_balanced(table, d, n, mean_grid)
            tempo = detail(table, mean_grid, d)
            guarded = detail(table, fair, d)
            study.require(
                int(tempo["mass"]) == mean_value >= int(guarded["mass"])
                and int(guarded["minimum"]) >= int(tempo["minimum"]),
                "inconsistent objectives",
            )
            runs[str(n)] = {"mean": tempo, "balanced": guarded}
        out["rules"][str(d)] = {
            "least_positive_budget": 3 * d,
            "tolerance": threshold(table, d),
            "budgets": runs,
        }
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    options = cli.parse_args()
    calculated = compute()
    body = study.encode(calculated)
    if options.write and not RESULT.exists():
        with RESULT.open("xb") as out:
            out.write(body)
    study.require(body == RESULT.read_bytes(), "maximin record mismatch")
    for count, row in calculated["rules"].items():
        print("Count", count, row["tolerance"])
        for budget, decision in row["budgets"].items():
            print("Budget", budget)
            for key, data in decision.items():
                print(key, data["levels_ps"], "mean", int(data["mass"])/(6*study.TOTAL),
                      "minimum", int(data["minimum"])/study.TOTAL)
    print("All outcomes conditional. HOLD.")
