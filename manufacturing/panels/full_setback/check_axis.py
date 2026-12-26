"""Independent micro-grid oracle for ordered one-directional fill motions."""

import argparse
import random
import subprocess
from pathlib import Path

from manufacturing.records import require

GAP = 5
PITCH = 5


def turn(r):
    x, y, u, v = r
    return (y, x, v, u)


def separation(a, b):
    return max(a[0] - b[2], b[0] - a[2], 0)


def clear(a, b):
    return separation(a, b) ** 2 + separation(turn(a), turn(b)) ** 2 >= GAP**2


def consistent(a, b, x, y):
    return clear(a, b) and (
        separation(turn(a), turn(b)) >= GAP or (a[0] < b[0]) == (x[0] < y[0])
    )


def exhaustive(w, obstacles, initial):
    def visit(partial, area):
        i = len(partial)
        if i == len(initial):
            return area
        r = initial[i]
        maximum = 0
        for x in range(GAP, w - GAP - 2):
            for u in range(x + 3, min(w - GAP, x + 7) + 1):
                b = (x, r[1], u, r[3])
                if all(consistent(b, t, r, t) for t in obstacles) and all(
                    consistent(b, t, r, initial[k]) for k, t in enumerate(partial)
                ):
                    maximum = max(
                        maximum, visit([*partial, b], area + (u - x) * (r[3] - r[1]))
                    )
        return maximum

    return visit([], 0)


def samples():
    # A tight stack, an asymmetrical trade, a diagonal, and a translation.
    yield 32, [], [(5, 5, 8, 8), (13, 5, 16, 8), (21, 5, 24, 8)]
    yield 24, [], [(5, 5, 9, 11), (14, 5, 18, 8)]
    yield 23, [], [(5, 5, 9, 9), (12, 13, 17, 16)]
    yield 25, [(21, 5, 24, 8)], [(12, 5, 16, 11)]
    rng = random.Random(5613)
    for k in range(64):
        w = 23
        obs = []
        for _ in range(k % 4):
            x, y = rng.randrange(w - 3), rng.randrange(w - 3)
            obs.append((x, y, x + rng.randint(1, 3), y + rng.randint(1, 3)))
        fill = []
        for _ in range(70):
            x, y = rng.randrange(5, 16), rng.randrange(5, 16)
            r = (
                x,
                y,
                x + rng.randint(3, min(7, 18 - x)),
                y + rng.randint(3, min(7, 18 - y)),
            )
            if all(clear(r, v) for v in [*fill, *obs]):
                fill.append(r)
                if len(fill) == 2:
                    break
        if fill:
            yield w, obs, fill


def run(exe):
    cases = list(samples())
    cases.extend((w, list(map(turn, b)), list(map(turn, f))) for w, b, f in list(cases))
    lines = []
    for w, b, f in cases:
        lines.append(f"{w * PITCH} {w * PITCH} {len(b)} {len(f)}")
        lines.extend(" ".join(str(x * PITCH) for x in r) for r in b + f)
    result = []
    for axis in ("x", "y"):
        run = subprocess.run(
            [str(exe), axis],
            input="\n".join(lines) + "\n",
            text=True,
            capture_output=True,
            check=True,
        )
        stream = iter(run.stdout.splitlines())
        for w, b, f in cases:
            key, count, value = next(stream).split()
            require(key == "final" and int(count) == len(f), "size")
            out = [tuple(map(int, next(stream).split())) for _ in f]
            require(
                all(len(r) == 4 and all(x % PITCH == 0 for x in r) for r in out), "grid"
            )
            out = [tuple(x // PITCH for x in r) for r in out]
            if axis == "y":
                b, f, out = [list(map(turn, v)) for v in (b, f, out)]
            for i, r in enumerate(out):
                require(
                    (r[1], r[3]) == (f[i][1], f[i][3])
                    and GAP <= r[0] < r[2] <= w - GAP
                    and 3 <= r[2] - r[0] <= 7
                    and all(consistent(r, t, f[i], t) for t in b)
                    and all(
                        consistent(r, t, f[i], f[j]) for j, t in enumerate(out[:i])
                    ),
                    "invalid improvement",
                )
            area = sum((r[2] - r[0]) * (r[3] - r[1]) for r in out)
            require(
                area * PITCH**2 == int(value) and area == exhaustive(w, b, f),
                "missed optimum",
            )
            result.append(area)
        require(next(stream, None) is None, "extra output")
    print(f"{len(result)} axis optima matched exhaustive enumeration")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("solver", type=Path)
    run(cli.parse_args().solver.resolve())
