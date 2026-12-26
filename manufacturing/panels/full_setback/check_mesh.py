"""Independently enumerate legal leaves and every recursive split on small grids."""

import random
import subprocess
from functools import lru_cache
from itertools import combinations
from pathlib import Path

from manufacturing.panels.full_setback import oracle as O
from manufacturing.records import require


def enumeration(candidates, w, h, xx, yy):
    leaves = sorted(((O.area(r), r) for r in candidates), reverse=True)

    @lru_cache(None)
    def best(x, y, u, v):
        single = next(
            (
                area
                for area, (a, b, c, d) in leaves
                if x <= a and y <= b and c <= u and d <= v
            ),
            0,
        )
        possible = [single]
        for k in xx:
            if x + O.LOW <= k <= u - O.GAP - O.LOW:
                possible.append(best(x, y, k, v) + best(k + O.GAP, y, u, v))
        for k in yy:
            if y + O.LOW <= k <= v - O.GAP - O.LOW:
                possible.append(best(x, y, u, k) + best(x, k + O.GAP, u, v))
        return max(possible)

    return best(O.GAP, O.GAP, w - O.GAP, h - O.GAP)


def verify(exe, count=336):
    rng = random.Random(613325)
    # Six full-size squares exactly tile the first room with two vertical
    # cuts and one horizontal cut. The second fixture removes one cut.
    inputs = [(41, 29, [], [12, 24], [12]), (41, 29, [], [12], [12])]
    # Several grids admit more than four leaves, or no leaves at all.
    for w, h, obs in [
        *O.cases(count),
        (32, 25, []),
        (29, 29, [(14, 10, 15, 15)]),
        (29, 29, []),
        (25, 32, []),
        (40, 15, []),
    ]:
        for menu in (0, 1):

            def grid(n, menu=menu):
                return [k for k in range(n) if not menu or rng.randrange(3) == 0]

            inputs.append((w, h, obs, grid(w), grid(h)))
    request = [str(len(inputs))]
    for w, h, obs, xx, yy in inputs:
        request.append(f"{5 * w} {5 * h} {len(obs)} 0")
        request.extend(" ".join(str(5 * t) for t in r) for r in obs)
        request.extend(" ".join(map(str, [len(seq), *seq])) for seq in (xx, yy))
    rows = iter(
        subprocess.check_output(
            [exe], input="\n".join(request) + "\n", text=True, timeout=90
        ).splitlines()
    )
    largest = blocked = 0
    for w, h, obs, xx, yy in inputs:
        n, value = map(int, next(rows).split())
        boxes = [list(map(int, next(rows).split())) for _ in range(n)]
        require(
            all(len(r) == 4 and all(t % 5 == 0 for t in r) for r in boxes),
            "coordinates",
        )
        result = [tuple(t // 5 for t in r) for r in boxes]
        _, pool = O.catalog(w, h, obs)
        valid = set(pool)
        require(
            all(r in valid for r in result)
            and all(O.clear(a, b) for a, b in combinations(result, 2)),
            "illegal reconstruction",
        )
        expected = enumeration(pool, w, h, xx, yy)
        require(
            value == sum(map(O.area, result)) == expected,
            f"area {w} {h} {obs} {xx} {yy} {value} {expected}",
        )
        if (w, h) == (41, 29):
            require(n == 2 * (len(xx) + 1) and value == n * 49, "explicit split count")
        largest = max(largest, n)
        blocked += n == 0
    require(next(rows, None) is None and blocked and largest >= 6, "coverage")
    print(len(inputs), "cut profiles", blocked, "empty", largest, "maximum islands")


if __name__ == "__main__":
    import sys

    verify(Path(sys.argv[1]).resolve())
