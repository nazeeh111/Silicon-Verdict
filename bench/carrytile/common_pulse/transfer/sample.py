"""Maximum minimum coverage with a uniformly sampled period interval.

Numerical comparisons are in fs times samples per ns. No instrument is accessed.
"""

import argparse
import json
from bisect import bisect_right
from dataclasses import dataclass
from hashlib import sha256
from itertools import pairwise
from pathlib import Path

from . import study
from .study import require

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "sampled.json"
PLAN = "e43dae3cb7d6c69a051f7dc00e6b077c0ccd0a5f516babf874e2f667f6c10673"
BASE = "63bb041d52c36b4f3f3c0129a76b8b5f790e2504adfb2e1339777055a6d85b06"
RATES = (*range(16, 97), 100, 160, 320)
T0, T1 = 1000, 100000
CASES = ((1, 3), (1, 4), (2, 6))
UNIT = 1_000_000  # One pitch in fs times rate


@dataclass(frozen=True)
class Meter:
    rate: int
    delivery: int
    symmetric: bool = False

    def __post_init__(self):
        require(
            type(self.rate) is int
            and 16 <= self.rate <= 320
            and type(self.delivery) is int
            and self.delivery in (0, 25)
            and type(self.symmetric) is bool,
            "meter domain",
        )

    @property
    def g(self):
        return self.delivery + 2 + (2000 + self.rate - 1) // self.rate

    def bounds(self, t):
        """Smallest lower endpoint and largest upper endpoint over all phases."""
        n, b = self.rate, self.delivery
        if self.symmetric:
            return (t - self.g) * 1000 * n, (t + self.g) * 1000 * n
        low = ((t - b) * n - 1) // 1000 - 1
        high = (t + b) * n // 1000 + 2
        return low * UNIT - 2000 * n, high * UNIT + 2000 * n

    def after(self, t):
        """Earliest integer period whose entire interval is strictly later."""
        if self.symmetric:
            return t + 2 * self.g + 1
        top = self.bounds(t)[1]
        required = (top + 2000 * self.rate) // UNIT + 2
        return (1000 * required) // self.rate + self.delivery + 1

    def window(self, fast, slow):
        """Invert the two monotone staircases with exact endpoint conventions."""
        n, b = self.rate, self.delivery
        if self.symmetric:
            lo = (fast + 999) // 1000 + 25 + self.g
            hi = (slow - 1) // 1000 - 25 - self.g
        else:
            first = ((fast + 27000) * n + UNIT - 1) // UNIT + 1
            last = ((slow - 27000) * n + UNIT - 1) // UNIT - 2
            lo = 1000 * first // n + b + 1
            hi = (1000 * last - 1) // n - b
        return max(lo, T0), min(hi, T1)


def blocks(table, meter):
    # Assign one band to each corner, with both physical orders inside it.
    bands = [[], [], []]
    for row in table.values():
        if row["ordinal"] in (-1, 1):
            lower, upper = meter.window(*sorted(row["threshold_fs"]))
            if lower <= upper:
                side, corner = divmod(row["config"], 3)
                bands[corner].append((lower, upper, side, row["weight"]))
    regions = [bands[k] for k in (1, 0, 2)]
    last = T0
    for piece in regions:
        if piece:
            require(meter.after(last) <= min(w[0] for w in piece), "overlapping bands")
            last = max(w[1] for w in piece)
    return regions


def offers(piece, meter):
    """Best local minimum for one point, two points, and two required hits.

    Moving a selected request to the left until it meets a window start
    or the separation limit preserves every existing hit and can only
    relax the next separation constraint.
    """
    starts = sorted({lo for lo, _, _, _ in piece})
    best = {(1, 1): (0, ()), (1, 2): (0, ()), (2, 2): (0, ())}
    rank = {x: i for i, x in enumerate(starts)}
    items = [(*row, rank[row[0]], bisect_right(starts, row[1])) for row in piece]

    def keep(key, a, b, *points):
        best[key] = min(best[key], (-min(a, b), points))

    for x in starts:
        y = meter.after(x)
        single = [0, 0]
        twice = [0, 0]
        added = [0, 0]
        delta = [[0, 0] for _ in range(len(starts) + 1)]
        for lo, hi, side, weight, left, stop in items:
            if lo <= x <= hi:
                single[side] += weight
                # For a fixed x, moving y to the earliest permitted
                # value cannot lose coverage of an interval containing x.
                if hi >= y:
                    twice[side] += weight
            elif hi >= y:
                # For one hit, count only NEW coverage at y and later
                # starts. A closed interval expires strictly after hi.
                if lo <= y:
                    added[side] += weight
                else:
                    delta[left][side] += weight
                delta[stop][side] -= weight
        keep((1, 1), *single, x)
        if y > T1:
            continue
        keep((2, 2), *twice, x, y)
        a, b = single[0] + added[0], single[1] + added[1]
        keep((1, 2), a, b, x, y)
        for j in range(bisect_right(starts, y), len(starts)):
            a += delta[j][0]
            b += delta[j][1]
            keep((1, 2), a, b, x, starts[j])
    return best


def optimize(menus, k, budget):
    candidates = []
    for extra in range(-1, 3) if budget > 3 * k else (-1,):
        choices = [m[k, k + int(i == extra)] for i, m in enumerate(menus)]
        if all(value < 0 for value, _ in choices):
            points = sum((t for _, t in choices), ())
            if len(points) < budget:
                points = (T0,) + points
            candidates.append((max(v for v, _ in choices), points))
    return min(candidates, default=(0, ()))


def score(table, meter, periods, k):
    require(all(T0 <= t <= T1 and type(t) is int for t in periods), "bad request")
    bounds = [meter.bounds(t) for t in periods]
    if any(x[1] >= y[0] for x, y in pairwise(bounds)):
        return None
    counts = [0] * 6
    for row in table.values():
        if row["ordinal"] not in (-1, 1):
            continue
        fast, slow = sorted(row["threshold_fs"])
        selected = sum(
            lo >= (fast + 25000) * meter.rate and hi < (slow - 25000) * meter.rate
            for lo, hi in bounds
        )
        if selected >= k:
            counts[row["config"]] += row["weight"]
    return {
        "levels": list(periods),
        "counts": list(map(str, counts)),
        "minimum": str(min(counts)),
        "mass": str(sum(counts)),
    }


def experiments(table, meter, fixed):
    menus = [offers(piece, meter) for piece in blocks(table, meter)]
    outcomes = []
    for k, n in CASES:
        value, points = optimize(menus, k, n)
        optimum = score(table, meter, points, k) if points else None
        require(
            (value == 0 and not points)
            or (
                len(points) == n
                and optimum is not None
                and int(optimum["minimum"]) == -value > 0
            ),
            "optimum replay",
        )
        old = fixed["rules"][str(k)]["budgets"][str(n)]["balanced"]["levels_ps"]
        reused = score(table, meter, old, k)
        require(
            reused is None or int(reused["minimum"]) <= -value, "dominated solution"
        )
        outcomes.append(
            {
                "hits": k,
                "budget": n,
                "floor": str(-value),
                "witness": optimum,
                "transfer": reused,
            }
        )
    return outcomes


def compute():
    study.original.trusted(HERE / "sampling-plan.md", PLAN)
    fixed = json.loads(study.original.trusted(HERE / "balance.json", BASE))
    table = study.table("both")
    results = []
    for b in (0, 25):
        for rate in RATES:
            m = Meter(rate, b)
            actual = experiments(table, m, fixed)
            safe = experiments(table, Meter(rate, b, True), fixed)
            require(
                all(
                    int(x["floor"]) >= int(y["floor"])
                    for x, y in zip(actual, safe, strict=True)
                ),
                "symmetric enclosure failed",
            )
            results.append(
                {
                    "rate": rate,
                    "delivery_ps": b,
                    "g_ps": m.g,
                    "sampled": actual,
                    "symmetric": safe,
                }
            )
    return {
        "schema": "sv-sampled-period-1",
        "plan": PLAN,
        "prediction_ps": 25,
        "interval_ps": 2,
        "model": "ideal_synthetic_thresholds",
        "order": study.PAIRS,
        "population": str(study.TOTAL),
        "approved": False,
        "device_tested": False,
        "decision": "HOLD",
        "runs": results,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    data = study.encode(compute())
    if args.write:
        with ARCHIVE.open("xb") as stream:
            stream.write(data)
    require(ARCHIVE.read_bytes() == data, "different instrument results")
    print(len(data), sha256(data).hexdigest(), "HOLD")
