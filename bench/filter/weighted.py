"""Third solver. Check true game values on small weighted, incomplete menus."""

import argparse
import hashlib
import json
import random
from collections import Counter
from fractions import Fraction as Q
from functools import cache
from pathlib import Path

import read_schedule
import schedule

HERE = Path(__file__).resolve().parent


def generate():
    # Seed fixed by the precommitment, not by search.
    seed = int.from_bytes(
        hashlib.sha256((HERE / "live-plan.md").read_bytes()).digest(), "big"
    )
    rng = random.Random(seed)
    for i in range(192):
        n = rng.randrange(2, 5)
        names = ("Add", "Shift", "Shared", "CSA")[:n]
        limit = rng.choice((0, 1, 10000, 20100, 250000, 1000000))
        pieces = []
        missing = 0
        for name in names:
            for j in range(rng.randint(1, 3)):
                price = rng.randint(1, 20)
                v = rng.choice(["1", "2", "3", "4", "8", "101/100", "1.0201"])
                if missing < 6 and rng.randrange(3):
                    v = ""
                    missing += 1
                pieces.append(f"{name},case{j},{price},{v}\n")
        rng.shuffle(pieces)
        yield i, schedule.HEADER + "\n" + "".join(pieces), limit


def brute(table, limit):
    # Restrict unknown costs to two positive levels. A high reply held
    # until the last query of each relevant row suffices against any
    # policy. Both extremes here bracket every generated input value.
    rows = [list(line.values()) for line in table.values()]
    variables = [
        (i, j, c)
        for i, line in enumerate(rows)
        for j, (c, v) in enumerate(line)
        if v is None
    ]
    fixed = [max([Q(0), *[v for c, v in line if v is not None]]) for line in rows]
    high = Q(100)
    tiny = Q(1, 100)
    q = Q(1_000_000 + limit, 1_000_000)

    @cache
    def value(code):
        known = fixed.copy()
        pending = set()
        for flag, (i, _, _) in zip(code, variables, strict=True):
            if not flag:
                pending.add(i)
            else:
                known[i] = max(known[i], high if flag == 2 else tiny)
        best = min(known)
        if any(k not in pending and known[k] <= q * best for k in range(len(known))):
            return 0, 0
        lower = upper = 10**9
        for j, t in enumerate(code):
            if t:
                continue
            money = variables[j][2]
            left = value(code[:j] + (1,) + code[j + 1 :])
            right = value(code[:j] + (2,) + code[j + 1 :])
            lower = min(lower, money + min(left[0], right[0]))
            upper = min(upper, money + max(left[1], right[1]))
        return lower, upper

    answer = value((0,) * len(variables))
    visits = value.cache_info().currsize
    value.cache_clear()
    return answer, visits


def exercise():
    stats = Counter()
    digest = hashlib.sha256()
    for i, raw, limit in generate():
        table = schedule.parse(raw)
        result = schedule.frontier(table, limit)
        read_schedule.check(raw, limit, result)
        pair, n = brute(table, limit)
        if pair != (result["best_case_effort"], result["worst_case_effort"]):
            raise ValueError((i, raw, pair, result))
        stats["states"] += n
        stats[result["status"]] += 1
        stats["cases"] += 1
        digest.update(
            json.dumps([i, raw, limit, result, pair, n], sort_keys=True).encode()
        )
    return {"generated": dict(stats), "discrepancies": 0, "sha256": digest.hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", action="store_true")
    args = parser.parse_args()
    data = (json.dumps(exercise(), sort_keys=True, indent=2) + "\n").encode()
    path = HERE / "menu-cases.json"
    if args.first:
        with path.open("xb") as file:
            file.write(data)
    if path.read_bytes() != data:
        raise ValueError("changed results")
    print(data.decode(), end="")
