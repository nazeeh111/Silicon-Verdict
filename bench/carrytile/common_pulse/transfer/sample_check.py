"""Independent clock-coverage check from raw slot queries and membership cells."""

import json
from bisect import bisect_left
from collections import defaultdict
from fractions import Fraction
from functools import cache
from itertools import pairwise, product
from math import ceil
from pathlib import Path

from . import verify as raw
from .verify import need, require_equal

HERE = Path(__file__).resolve().parent
PLAN = "e43dae3cb7d6c69a051f7dc00e6b077c0ccd0a5f516babf874e2f667f6c10673"
FIXED = "63bb041d52c36b4f3f3c0129a76b8b5f790e2504adfb2e1339777055a6d85b06"
POP = 2**65
SPAN = range(1000, 100001)
SCOPES = ((1, 3), (1, 4), (2, 6))


def reader(rate, delivery, symmetric):
    # Measure intervals in fs multiplied by rate. Unit pitch is 10^6.
    g = ceil(Fraction(2000, rate) + delivery + 2)
    unit = 10**6
    pad = 2000 * rate

    @cache
    def at(t):
        if symmetric:
            return ((t - g) * rate * 1000, (t + g) * rate * 1000)
        # With one sample exactly on the first rise, its certifying
        # neighbours are at -1 and +1. An entire remaining unknown
        # phase lies between these extrema for each period endpoint.
        q, rem = divmod((t - delivery) * rate, 1000)
        last_low = q if rem else q - 1
        first_high = ((t + delivery) * rate) // 1000 + 1
        return (last_low - 1) * unit - pad, (first_high + 1) * unit + pad

    return at


def scoring_rows(population, rate):
    rows = []
    for i, case, _, w in population:
        if case["direction"]:
            a, b = sorted(case["period"])
            rows.append((i, (a + 25000) * rate, (b - 25000) * rate, w))
    return rows


def assess(rows, read, points, hits):
    need(all(type(t) is int and t in SPAN for t in points), "outside period domain")
    limits = list(map(read, points))
    if any(a[1] >= b[0] for a, b in pairwise(limits)):
        return None
    vector = [0] * 6
    for i, low, high, w in rows:
        if sum(low <= x and y < high for x, y in limits) >= hits:
            vector[i] += w
    return {
        "levels": list(points),
        "counts": list(map(str, vector)),
        "minimum": str(min(vector)),
        "mass": str(sum(vector)),
    }


def partition(rows, read):
    """Binary search the entire integer request domain without inverting a staircase."""
    changes = [defaultdict(int) for _ in range(3)]
    for j, (cfg, low, high, _) in enumerate(rows):
        a = bisect_left(SPAN, low, key=lambda t: read(t)[0])
        stop = bisect_left(SPAN, high, key=lambda t: read(t)[1])
        if a < stop:
            book = changes[cfg % 3]
            book[SPAN.start + a] ^= 1 << j
            book[SPAN.start + stop] ^= 1 << j
    result = []
    previous = read(SPAN.start)[-1]
    for idx in (1, 0, 2):
        active = 0
        cells = []
        for x, z in pairwise(sorted(changes[idx])):
            active ^= changes[idx][x]
            if active:
                # Store the earliest upper and latest lower reading in
                # each cell. Membership is identical everywhere in it.
                cells.append((read(x)[1], read(z - 1)[0], active))
        if cells:
            need(previous < read(min(changes[idx]))[0], "bands can interfere")
            previous = read(max(changes[idx]) - 1)[1]
        result.append(cells)
    return result


def local_maxima(rows, cells):
    @cache
    def mass(bits):
        a = b = 0
        while bits:
            mask = bits & (-bits)
            i, _, _, value = rows[mask.bit_length() - 1]
            if i < 3:
                a += value
            else:
                b += value
            bits -= mask
        return min(a, b)

    one = two = either = 0
    for i, (u, _, mask) in enumerate(cells):
        one = max(one, mass(mask))
        for _, l, other in cells[i:]:
            if u < l:
                either = max(either, mass(mask | other))
                two = max(two, mass(mask & other))
    return {(1, 1): one, (1, 2): max(one, either), (2, 2): two}


def maximum(groups, k, n):
    # At most one spare request. Empty or impossible bands give zero.
    return max(
        min(x[k, c] for x, c in zip(groups, split, strict=True))
        for split in product(range(k, 3), repeat=3)
        if sum(split) <= n
    )


def arm(rows, read, earlier, proposals):
    need(isinstance(proposals, list) and len(proposals) == 3, "incomplete menus")
    bounds = [local_maxima(rows, g) for g in partition(rows, read)]
    result = []
    for row, (k, n) in zip(proposals, SCOPES, strict=True):
        goal = maximum(bounds, k, n)
        witness = None
        if goal:
            offered = row["witness"]
            need(
                isinstance(offered, dict) and isinstance(offered.get("levels"), list),
                "missing attaining grid",
            )
            points = offered["levels"]
            need(len(points) == n, "changed budget")
            witness = assess(rows, read, points, k)
            need(witness is not None and int(witness["minimum"]) == goal, "not maximin")
        fixed = earlier[str(k)]["budgets"][str(n)]["balanced"]["levels_ps"]
        transfer = assess(rows, read, fixed, k)
        result.append(
            {
                "hits": k,
                "budget": n,
                "floor": str(goal),
                "witness": witness,
                "transfer": transfer,
            }
        )
    return result


def verify(doc):
    raw.earlier.trusted(HERE / "sampling-plan.md", PLAN)
    prior = json.loads(raw.earlier.trusted(HERE / "balance.json", FIXED))["rules"]
    population = list(raw.population(raw.inputs()["both"]))
    scenarios = []
    counts = (0, 25)
    rates = sorted(set(range(16, 97)) | {16, 32, 40, 64, 80, 100, 160, 320})
    observed = doc["runs"]
    need(len(observed) == len(rates) * len(counts), "incomplete sensitivity sweep")
    for (b, r), row in zip(product(counts, rates), observed, strict=True):
        records = scoring_rows(population, r)
        safe = reader(r, b, True)
        precise = reader(r, b, False)
        g = 1000 - safe(1000)[0] // (r * 1000)
        runs = {"rate": r, "delivery_ps": b, "g_ps": g}
        for name, sensor in (("sampled", precise), ("symmetric", safe)):
            runs[name] = arm(records, sensor, prior, row[name])
        scenarios.append(runs)
    expected = {
        "schema": "sv-sampled-period-1",
        "plan": PLAN,
        "prediction_ps": 25,
        "interval_ps": 2,
        "model": "ideal_synthetic_thresholds",
        "order": raw.VERSIONS,
        "population": str(POP),
        "approved": False,
        "device_tested": False,
        "decision": "HOLD",
        "runs": scenarios,
    }
    require_equal(doc, expected, "mismatched instrument study")


if __name__ == "__main__":
    data = json.loads((HERE / "sampled.json").read_bytes())
    verify(data)
    print(
        "1008 exact floors and their transfers checked against the timing rows. HOLD."
    )
