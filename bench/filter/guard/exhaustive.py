"""Independent small exhaustive comparison by subsets and endpoint assignments."""

import argparse
import hashlib
import itertools
import json
import random
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path

import certify
import inspect_scale as reader

HERE = Path(__file__).resolve().parent
M = 10**6
PRICES = [7500, 7800, 8000, 8400, 9300, 9900, 10000, 10000, 10100, 10201, 11000, 15000]
HEADER = "design,job,effort,period\n"


def inputs():
    seed = int.from_bytes(
        hashlib.sha256((HERE / "plan.md").read_bytes()).digest(), "big"
    )
    rng = random.Random(seed)
    for n in range(256):
        k = rng.randint(2, 4)
        limit = rng.choice([0, 1, 20100, 50000, 100000, 250000, 750000])
        local = rng.choice([0, 0, 1000, 10000, 75000])
        common = rng.choice([1, 1000, 50000, 0, 200000, 400000])
        independent = rng.randrange(4) == 0
        records = []
        for i in range(k):
            codes = rng.sample("XYZK", rng.randint(1, 3))
            for code in codes:
                value = rng.choice(PRICES) if i == 0 or rng.randrange(6) else None
                records.append(("V" + str(i), code, rng.randint(1, 11), value))
        rng.shuffle(records)
        fixed = "V0" if n % 5 == 4 else None
        raw = HEADER + "".join(f"{a},{b},{w},{v or ''}\n" for a, b, w, v in records)
        yield n, raw, records, (limit, local, common, independent, fixed)


def brute(records, options, counter, *, full=False):
    limit, e, r, separate, force = options
    order = list(dict.fromkeys(x[0] for x in records))
    cases = {name: [row for row in records if row[0] == name] for name in order}
    worst = {}
    minima = {}
    results = []
    for idx, i in enumerate(order):
        if any(v is None for a, b, w, v in cases[i]):
            continue
        if any(not any(v for _, _, _, v in cases[j]) for j in order if j != i):
            continue
        regret = Q()
        price = sum(w for a, b, w, v in cases[i])
        for j in order:
            if j == i:
                continue
            rivals = [a for a in cases[j] if a[-1] is not None]
            masks = list(itertools.product([False, True], repeat=len(rivals)))
            costs = {
                mask: sum(
                    w for flag, (_, _, w, _) in zip(mask, rivals, strict=True) if flag
                )
                for mask in masks
                if any(mask)
            }
            counter["rival_subsets"] += len(costs)
            pair = cases[i] + rivals
            groups = list(
                dict.fromkeys((a, b) if separate else b for a, b, _, _ in pair)
            )
            # Explicitly assign every common factor to an endpoint.
            # Local directions are monotone, also check both signs on
            # every cell in full mode.
            for moves in itertools.product(
                [M + r, M - r] if r else [M], repeat=len(groups)
            ):
                signs = dict(zip(groups, moves, strict=True))
                if full:
                    changes = itertools.product(
                        [M + e, M - e] if e else [M], repeat=len(pair)
                    )
                else:
                    changes = [[M + e if a == i else M - e for a, b, w, v in pair]]
                for perturbation in changes:
                    counter["endpoint_assignments"] += 1
                    values = [
                        v * factor * signs[(a, b) if separate else b]
                        for factor, (a, b, w, v) in zip(perturbation, pair, strict=True)
                    ]
                    own = max(values[: len(cases[i])])
                    other = values[len(cases[i]) :]
                    regret = max(regret, Q(own, max(other)) - 1)
                    for mask in list(costs):
                        rival = max(
                            v for flag, v in zip(mask, other, strict=True) if flag
                        )
                        if M * own > (M + limit) * rival:
                            del costs[mask]
            price += min(costs.values(), default=10**12)
        worst[i] = str(regret)
        if M * regret <= limit:
            if price >= 10**12:
                raise ValueError("oracle found no proof")
            minima[i] = price
            if force is None or force == i:
                results.append((price, regret, idx, i))
        else:
            if price < 10**12:
                raise ValueError("oracle inconsistent")
    return worst, minima, min(results)[-1] if results else None


def run():
    counts = Counter()
    audit = hashlib.sha256()
    for n, raw, items, options in inputs():
        result = certify.make(raw, *options)
        reader.verify(raw, result, *options)
        worst, cost, choice = brute(items, options, counts, full=True)
        rows = result["candidates"]
        if (
            choice != result["choice"]
            or {i: d["excess"] for i, d in rows.items() if not d["unbounded"]} != worst
            or {i: d["effort"] for i, d in rows.items() if "effort" in d} != cost
        ):
            raise ValueError((n, items, options, worst, cost, choice, result))
        if choice:
            kept = result["keep"]
            for i, labels in kept.items():
                for s in labels:
                    new = "".join(
                        f"{a},{b},{w},"
                        + (str(v) if b in kept[a] and (a, b) != (i, s) else "")
                        + "\n"
                        for a, b, w, v in items
                    )
                    again = certify.make(HEADER + new, *options[:-1], choice)
                    if again["choice"]:
                        raise ValueError(("nonpivotal", n, i, s))
                    counts["deletions"] += 1
        counts["menus"] += 1
        counts[result["status"]] += 1
        audit.update(json.dumps([n, result], sort_keys=True).encode())
    return {"checks": dict(counts), "mismatches": 0, "digest": audit.hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", action="store_true")
    args = parser.parse_args()
    data = (json.dumps(run(), indent=2, sort_keys=True) + "\n").encode()
    dest = HERE / "exhaustive.json"
    if args.first:
        with dest.open("xb") as out:
            out.write(data)
    if dest.read_bytes() != data:
        raise ValueError("exhaustive results changed")
    print(data.decode().strip())
