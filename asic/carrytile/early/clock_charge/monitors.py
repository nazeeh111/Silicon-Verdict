"""Limits of ideal clock observations in the matched terminal-step model."""

import argparse
import json
import zlib
from collections import Counter
from fractions import Fraction as Q
from functools import lru_cache
from math import comb, lcm

from .bounds import HERE, HOLD, MODES, display, read_model, require, sha

STEP = 10**8
REPORT = HERE / "observers.json"
PROOFS = HERE / "witnesses.json.z"


def integers(center, rows):
    """Change units once per contrast. Exact addition is then inexpensive."""
    unit = lcm(
        center.denominator, *(q.denominator for r in rows.values() for q in r.values())
    )

    def integral(x):
        result = x.numerator * (unit // x.denominator)
        require(result * x.denominator == x.numerator * unit, "conversion")
        return result

    return (
        unit,
        integral(center),
        {k: {j: integral(x) for j, x in r.items()} for k, r in rows.items()},
    )


def gains(rows, t):
    """An upper bound on the possible reduction in support from each probe.

    Count exactly the single-row residual at an exclusive coordinate. At a
    shared one clip every favorable contribution at the entire target cost.
    This can only overstate the decrease. Maximize the resulting separable
    bound on each of the two rays of the probe coefficient.
    """
    frequencies = Counter(j for row in rows.values() for j in row)

    def price(row):
        best = Q(0)
        for direction in (-1, 1):
            slope = 0
            steps = []
            for j, c in row.items():
                b = t.get(j, 0)
                private = frequencies[j] == 1
                if direction * c * b > 0:
                    slope += abs(c)
                    steps.append((Q(abs(b), abs(c)), abs(c) * (1 + private)))
                elif private:
                    slope -= abs(c)
            intercept = 0
            for x, drop in sorted(steps):
                if slope <= 0:
                    break
                value = intercept + slope * x
                best = max(best, value)
                slope -= drop
                intercept += drop * x
            require(slope <= 0, "unbounded price")
        return best

    return {key: price(row) for key, row in rows.items()}


def exceptions(prices, budget, need):
    """Only sets with enough potential to change the sign need further checks."""
    order = sorted(prices, key=lambda k: (-prices[k], k))
    partial = [0]
    for k in order:
        partial.append(partial[-1] + prices[k])

    def walk(start, left, threshold):
        if left == 0:
            if threshold < 0:
                yield ()
            return
        for j in range(start, len(order) - left + 1):
            if partial[j + left] - partial[j] <= threshold:
                break
            for tail in walk(j + 1, left - 1, threshold - prices[order[j]]):
                yield (order[j], *tail)

    return walk(0, budget, need)


def compact_prices(rows, t):
    """Cache prices by which of this probe's own coordinates are also touched."""
    flags = {k: sum(1 << j for j in row) for k, row in rows.items()}
    terms = {}
    for k, row in rows.items():
        terms[k] = []
        for direction in (-1, 1):
            rising = []
            falling = []
            for j, c in row.items():
                u = t.get(j, 0)
                if u * c * direction > 0:
                    rising.append((Q(u, direction * c), 1 << j, abs(c), abs(u)))
                else:
                    falling.append((1 << j, abs(c)))
            terms[k].append((sorted(rising), falling, sum(x[2] for x in rising)))

    @lru_cache(maxsize=65536)
    def price(k, overlap):
        best = 0
        for up, down, initial in terms[k]:
            slope = initial - sum(size for bit, size in down if not bit & overlap)
            intercept = 0
            if slope <= 0:
                continue
            for ratio, bit, size, value in up:
                factor = 1 if bit & overlap else 2
                if factor * size >= slope:
                    best = max(best, intercept + slope * ratio)
                    break
                slope -= factor * size
                intercept += factor * value
        return best

    def upper(selected):
        used = common = 0
        for k in selected:
            common |= used & flags[k]
            used |= flags[k]
        return sum(price(k, common & flags[k]) for k in selected)

    return upper


def greedy(rows, t, required):
    """Find a sufficient collection, then verify its full residual separately."""
    left = set(rows)
    picked = []
    error = t.copy()
    while sum(map(abs, error.values())) >= abs(required) and left:

        def improvement(k):
            return sum(
                abs(error.get(j, 0)) - abs(error.get(j, 0) - v)
                for j, v in rows[k].items()
            )

        best = min(left, key=lambda k: (-improvement(k), k))
        picked.append(best)
        left.remove(best)
        for j, v in rows[best].items():
            error[j] = error.get(j, 0) - v
    return tuple(picked)


def polarity(q):
    return int(q > 0) - int(q < 0)


def exact_counter(rows, t, subset, seed):
    """Repair one private coordinate per equation, then normalize radially."""
    freq = Counter(j for k in subset for j in rows[k])
    require(
        len(seed) == len(freq)
        and all(type(x) is int and abs(x) <= 2 * STEP for x in seed),
        "wrong witness length or magnitude",
    )
    u = {j: STEP * polarity(v) for j, v in t.items()}
    u.update(zip(sorted(freq), seed, strict=True))
    for k in subset:
        row = rows[k]
        private = max((j for j in row if freq[j] == 1), key=lambda j: (abs(row[j]), -j))
        u[private] -= Q(sum(c * u[j] for j, c in row.items()), row[private])
    size = max(map(abs, u.values()))
    require(
        size > 0
        and all(sum(u[j] * v for j, v in rows[k].items()) == 0 for k in subset),
        "not feasible",
    )
    return Q(sum(u[j] * v for j, v in t.items()), size)


def residual(rows, t, chosen, scales):
    require(
        len(scales) == len(chosen) and all(type(n) is int for n in scales),
        "observer multipliers",
    )
    rest = {j: v * STEP for j, v in t.items()}
    for k, weight in zip(chosen, scales, strict=True):
        for j, v in rows[k].items():
            rest[j] = rest.get(j, 0) - weight * v
    return Q(sum(map(abs, rest.values())), STEP)


def proposed(rows, t, chosen, center):
    ones = [STEP] * len(chosen)
    if residual(rows, t, chosen, ones) < abs(center):
        return ["yes", ones]
    from .search import locate

    x, weights, _ = locate(rows, t, chosen)
    # Floating point suggests a multiplier or a counterexample. Only an
    # exact inequality can admit one. Different pivots may give valid proofs.
    for scale in (1000, STEP):
        rounded = [round(weights[k] * scale) * (STEP // scale) for k in chosen]
        if residual(rows, t, chosen, rounded) < abs(center):
            return ["yes", rounded]
    seed = [round(x[j] * STEP) for j in sorted(x)]
    require(exact_counter(rows, t, chosen, seed) >= abs(center), "undecided probe set")
    return ["no", seed]


def solve_model(raw, key, known=None):
    """Classify every subset at the lowest possible sensor count."""
    center, coeff = read_model(raw["changes"][key], raw["tree"])
    unit, avg, rows = integers(sum(center.values()), coeff)
    t = Counter()
    for row in rows.values():
        t.update(row)
    need = sum(map(abs, t.values())) - abs(avg)
    require(avg != 0 and need >= 0, "expected an ambiguous unobserved sign")
    prices = gains(rows, t)
    bound = compact_prices(rows, t)
    require(sum(prices.values()) == bound(tuple(rows)), "price check")
    greedy_set = greedy(rows, t, avg)
    certified = {}
    log = []
    for cost in range(1, len(greedy_set) + 1):
        candidates = 0
        feasible = []
        counter = 0
        for chosen in exceptions(prices, cost, need):
            candidates += 1
            if bound(chosen) <= need:
                continue
            label = ",".join(chosen)
            if known is None:
                candidate = proposed(rows, t, chosen, avg)
            else:
                require(label in known, "missing witness")
                candidate = known[label]
            flag, values = candidate
            if flag == "yes":
                distance = residual(rows, t, chosen, values)
                slack = abs(avg) - distance
                require(slack > 0, "insufficient sign margin")
                # A bound for independent absolute error in each reported
                # change. A strict inequality is needed at the boundary.
                error = Q(slack * STEP, sum(map(abs, values)))
                feasible.append((chosen, values, slack, error))
            else:
                require(
                    flag == "no" and exact_counter(rows, t, chosen, values) >= abs(avg),
                    "inadequate lower witness",
                )
                counter += 1
            certified[label] = candidate
        log.append(
            {
                "cost": cost,
                "possible_sets": comb(len(rows), cost),
                "after_price": candidates,
                "counterexamples": counter,
                "successes": len(feasible),
            }
        )
        if feasible:
            break
    require(
        feasible and (known is None or known.keys() == certified.keys()),
        "missing or extra certificate",
    )
    selected, values, margin, error = max(feasible, key=lambda x: x[3])
    common = sorted(set.intersection(*(set(row) for row, _, _, _ in feasible)))
    counts = Counter(k for row, _, _, _ in feasible for k in row)
    return {
        "minimum": len(selected),
        "unique": len(feasible) == 1,
        "mandatory": common,
        "appearances": dict(counts),
        "search": log,
        "example": list(selected),
        "multipliers_scaled": values,
        "scale": STEP,
        "sign": "positive" if avg > 0 else "negative",
        "margin_ff_floor": display(Q(margin, unit), -1),
        "per_reading_ff_floor": display(Q(error, unit), -1),
        "greedy_size": len(greedy_set),
    }, certified


def packed(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def run(save=False, discover=False):
    require(not save or discover, "save requires a new search")
    if save:
        require(
            all(not x.exists() and not x.is_symlink() for x in (REPORT, PROOFS)),
            "preserve existing records",
        )
    supplied = None if discover else json.loads(zlib.decompress(PROOFS.read_bytes()))
    proofs = {}
    results = {}
    for name in MODES:
        source = zlib.decompress((HERE / (name + ".json.z")).read_bytes())
        raw = json.loads(source)
        require(
            raw["mode"] == name
            and all(raw[k] == v and type(raw[k]) is type(v) for k, v in HOLD.items()),
            "wrong source",
        )
        for comparison in sorted(raw["changes"]):
            code = name + "/" + comparison
            result, cert = solve_model(
                raw, comparison, None if supplied is None else supplied[code]
            )
            result["source_sha256"] = sha(source)
            result["markers"] = raw["extractions"][comparison.split("-")[0]]["markers"]
            proofs[code] = cert
            results[code] = result
            print(
                code,
                result["search"][-1],
                "error lower bound",
                result["per_reading_ff_floor"],
                flush=True,
            )
    raw = packed(proofs)
    rec = {
        "schema": "sv-observation-cost-1",
        **HOLD,
        "evidence": "isolated_capacitor_model",
        "results": results,
        "proof_sha256": sha(raw),
    }
    record = (json.dumps(rec, sort_keys=True, indent=2) + "\n").encode()
    if save:
        for path, data in [(PROOFS, zlib.compress(raw, 9)), (REPORT, record)]:
            with path.open("xb") as f:
                f.write(data)
    if not discover or save:
        require(
            zlib.decompress(PROOFS.read_bytes()) == raw
            and REPORT.read_bytes() == record,
            "changed certificate",
        )
    else:
        saved = json.loads(REPORT.read_bytes())["results"]
        for name, row in results.items():
            for k in ("source_sha256", "minimum", "mandatory", "appearances", "search"):
                require(saved[name][k] == row[k], "different optimum")
    print("Verified", len(results), "contrasts. Uncompressed witness SHA-256", sha(raw))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--discover",
        action="store_true",
        help="regenerate and test new witness candidates",
    )
    parser.add_argument("--save", action="store_true", help="create new records only")
    a = parser.parse_args()
    run(a.save, a.discover)
