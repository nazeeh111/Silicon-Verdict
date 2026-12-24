"""Compare the solver to direct enumeration on scaled integer grids."""

import argparse
import itertools
import random
import subprocess
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing.records import require

from . import inputs

GAP, LOW, HIGH = 5, 3, 7
FLAGS = ["c++", "-std=c++17", "-O3", "-Wall", "-Wextra", "-Werror"]


def area(b):
    x, y, u, v = b
    return (u - x) * (v - y)


def clear(one, two):
    a, b, c, d = one
    w, x, y, z = two
    return max(0, a - y, w - c) ** 2 + max(0, b - z, x - d) ** 2 >= GAP**2


def intervals(limit):
    for a in range(GAP, limit - GAP):
        for b in range(a + LOW, limit - GAP + 1):
            yield a, b


def catalog(w, h, obstacles):
    # Brute force all rectangles, including uncapped ones. A legal extension
    # by any one grid unit disqualifies an empty rectangle from maximality.
    valid = {
        (x, y, u, v)
        for (x, u), (y, v) in itertools.product(intervals(w), intervals(h))
        if all(clear((x, y, u, v), r) for r in obstacles)
    }
    largest = set()
    candidates = []
    for r in valid:
        x, y, u, v = r
        if u - x <= HIGH and v - y <= HIGH:
            candidates.append(r)
        if not valid.intersection(
            ((x - 1, y, u, v), (x, y - 1, u, v), (x, y, u + 1, v), (x, y, u, v + 1))
        ):
            largest.add(r)
    return largest, candidates


def enumerate_cuts(candidates, w, h):
    # For every outer cut enumerate all rectangles on each side. Compute
    # the best individual rectangle ending before / starting after every
    # inner cut by tabulating all feasible boundaries on the unit grid.
    def side(items):
        below = [0] * (h + 1)
        above = [0] * (h + 1)
        for r in items:
            below[r[3]] = max(below[r[3]], area(r))
            above[r[1]] = max(above[r[1]], area(r))
        return max(
            max(below[: q + 1], default=0) + max(above[q + GAP :], default=0)
            for q in range(h + 1)
        )

    return max(
        side(r for r in candidates if r[2] <= p)
        + side(r for r in candidates if r[0] >= p + GAP)
        for p in range(w + 1)
    )


def multiple(candidates, w, h):
    # Unit outer cuts and two rectangles per strip. Max score among
    # rectangles with disjoint y ranges can be computed for every
    # horizontal interval by explicit threshold pairs.
    menu = [0] * (w + 1)
    for x in range(GAP, w - GAP + 1):
        menu[x] = menu[x - 1]
        for left in range(max(GAP, x - LOW - HIGH), x - LOW + 1):
            below = [0] * (h + 1)
            above = [0] * (h + 1)
            for a, b, c, d in candidates:
                if left <= a and c <= x:
                    value = (d - b) * (c - a)
                    below[d] = max(below[d], value)
                    above[b] = max(above[b], value)
            for q in range(h + 1):
                score = (
                    menu[left - GAP]
                    + max(below[: q + 1])
                    + max(above[q + GAP :], default=0)
                )
                menu[x] = max(menu[x], score)
    return menu[w - GAP]


def cases(count):
    for w, h in [(9, 9), (10, 15), (15, 15), (20, 18), (17, 19), (12, 22)]:
        yield w + 4, h + 4, []
    yield 21, 20, [(8, 6, 9, 7), (6, 10, 7, 11)]
    yield 18, 20, [(5, 0, 7, 14), (0, 0, 2, 3)]
    yield 17, 17, [(0, 0, 17, 17)]
    yield 23, 23, [(4, 13, 5, 14), (13, 4, 14, 5)]
    rng = random.Random(732590)
    for _ in range(count):
        w, h = (rng.randrange(13, 27) for _ in range(2))

        def obstacle(w=w, h=h):
            x = rng.randrange(w)
            y = rng.randrange(h)
            return (
                x,
                y,
                min(w, x + rng.randrange(1, 7)),
                min(h, y + rng.randrange(1, 7)),
            )

        yield w, h, [obstacle() for _ in range(rng.randrange(1, 8))]


def audit(exe, count):
    rows = list(cases(count))
    data = [str(len(rows))]
    for w, h, obs in rows:
        data.append(f"{w * 5} {h * 5} {len(obs)} 0")
        for box in obs:
            data.append(" ".join(str(5 * q) for q in box))
    result = subprocess.run(
        [exe],
        input="\n".join(data) + "\n",
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    lines = iter(result.stdout.splitlines())

    def coordinates():
        raw = list(map(int, next(lines).split()))
        require(len(raw) == 4 and all(x % 5 == 0 for x in raw), "test grid")
        return tuple(x // 5 for x in raw)

    numbers = Counter()
    for index, (w, h, obs) in enumerate(rows):
        n, a, b, k, d, kp, ks, s = map(int, next(lines).split())
        actual = [coordinates() for _ in range(n)]
        pick = [coordinates() for _ in range(k)]
        pair = [coordinates() for _ in range(kp)]
        sequence = [coordinates() for _ in range(ks)]
        maximal, legal = catalog(w, h, obs)
        why = f"case {index} {w} {h} {obs}"
        require(
            set(actual) == maximal and len(actual) == len(maximal),
            "empty rectangles " + why,
        )
        require(
            all(r in legal for r in pick)
            and all(clear(i, j) for i, j in itertools.combinations(pick, 2))
            and sum(map(area, pick)) == b,
            "invalid output " + why,
        )
        require(
            all(r in legal for r in sequence)
            and sum(map(area, sequence)) == s
            and all(clear(i, j) for i, j in itertools.combinations(sequence, 2))
            and s == multiple(legal, w, h),
            "sequence optimum " + why,
        )
        require(
            len(pair) <= 2
            and sum(map(area, pair)) == d
            and all(r in legal for r in pair)
            and all(clear(i, j) for i, j in itertools.combinations(pair, 2)),
            "invalid pair " + why,
        )
        order = sorted(legal, key=area, reverse=True)
        optimum = area(order[0]) if order else 0
        for i, r in enumerate(order):
            if 2 * area(r) <= optimum:
                break
            for j in range(i + 1, len(order)):
                value = area(r) + area(order[j])
                if value <= optimum:
                    break
                if clear(r, order[j]):
                    optimum = value
                    break
        require(optimum == d, "pair optimum " + why)
        x = enumerate_cuts(legal, w, h)
        y = enumerate_cuts([(j, i, v, u) for i, j, u, v in legal], h, w)
        require(a == x and b == max(x, y), "partition optimum " + why)
        numbers.update(
            {
                "cases": 1,
                "legal": len(legal),
                "maximal": n,
                "picked_" + str(k): 1,
                "strict_transpose": int(y > x),
                "diagonal_better_than_cuts": int(d > max(x, y)),
            }
        )
    require(next(lines, None) is None, "extra answers")
    return dict(sorted(numbers.items()))


def run(count):
    with TemporaryDirectory() as tmp:
        exe = Path(tmp) / "oracle"
        subprocess.run(
            [*FLAGS, "-DSMALL_ORACLE", str(inputs.HERE / "oracle.cpp"), "-o", str(exe)],
            check=True,
            timeout=360,
        )
        return audit(exe, count)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--count", type=int, default=192)
    print(run(cli.parse_args().count))
