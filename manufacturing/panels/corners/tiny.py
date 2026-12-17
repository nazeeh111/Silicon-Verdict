"""Completely enumerate small meshes independently of the proposed solver."""

import itertools
import random
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing.records import require

SOURCE = Path(__file__).with_name("corners.cpp")


def build(path, *, tiny=False):
    args = ["c++", "-std=c++17", "-O3", "-Wall", "-Wextra", "-Werror"]
    if tiny:
        args.append("-DTINY")
    subprocess.run([*args, str(SOURCE), "-o", str(path)], check=True, timeout=600)


def cases():
    # A Pythagorean clearance with no full cut, one almost touching case,
    # a four-cell layout, an empty one and completely obstructed space.
    yield [0, 3, 6, 9], [0, 3, 7, 10], [(0, 9, 1, 10), (8, 0, 9, 1)]
    yield [0, 3, 6, 9], [0, 3, 6, 9], [(0, 8, 1, 9), (8, 0, 9, 1)]
    yield [0, 8, 13, 21], [0, 8, 13, 21], []
    yield [0, 2], [0, 4, 6, 9], []
    yield [0, 5, 9], [0, 3, 9], [(3, 3, 7, 7)]
    g = random.Random(271217)

    def axis():
        return sorted({0, *g.sample(range(1, 24), g.randrange(3, 9))})

    def obstruction():
        x, y = g.randrange(-4, 26), g.randrange(-4, 26)
        return (x, y, x + g.randint(1, 7), y + g.randint(1, 7))

    for _ in range(280):
        yield axis(), axis(), [obstruction() for _ in range(g.randrange(6))]


def separation(a, b, i):
    return max(a[i] - b[i + 2], b[i] - a[i + 2], 0)


def apart(a, b):
    return separation(a, b, 0) ** 2 + separation(a, b, 1) ** 2 >= 25


def size(b):
    return (b[2] - b[0]) * (b[3] - b[1])


def precedes(a, b, direction):
    return max(r[direction + 2] for r in a) + 5 <= min(r[direction] for r in b)


def membership(used):
    if len(used) < 3:
        return True
    for axis in [0, 1]:
        for n in [1, 2]:
            for first in itertools.combinations(used, n):
                rest = [v for v in used if v not in first]
                if not 1 <= len(rest) <= 2 or not precedes(first, rest, axis):
                    continue
                if all(
                    len(g) < 2 or separation(*g, 1 - axis) >= 5 for g in [first, rest]
                ):
                    return True
    return False


def optimum(xs, ys, obs):
    def intervals(points):
        return [(x, y) for x, y in itertools.combinations(points, 2) if 3 <= y - x <= 8]

    single = [
        (a, b, c, d)
        for a, c in intervals(xs)
        for b, d in intervals(ys)
        if all(apart((a, b, c, d), p) for p in obs)
    ]
    best = max(map(size, single), default=0)
    half = [[(b[i], b[i + 2], size(b)) for b in single] for i in (0, 1)]
    for a, b in itertools.combinations(single, 2):
        if not apart(a, b):
            continue
        value = size(a) + size(b)
        best = max(best, value)
        for i in (0, 1):
            if separation(a, b, 1 - i) >= 5:
                half[i].append((min(a[i], b[i]), max(a[i + 2], b[i + 2]), value))
    for dim, points in enumerate([xs, ys]):
        for x in points:
            left = max((v for _, hi, v in half[dim] if hi <= x), default=0)
            right = max((v for lo, _, v in half[dim] if lo >= x + 5), default=0)
            best = max(best, left + right)
    return best, set(single)


def run(executable):
    trials = list(cases())
    stream = ""
    for x, y, obs in trials:
        row = [len(x), len(y), len(obs), *x, *y, *itertools.chain.from_iterable(obs)]
        stream += " ".join(map(str, row)) + "\n"
    result = subprocess.run(
        [str(executable)],
        input=stream,
        capture_output=True,
        text=True,
        timeout=180,
        check=True,
    )
    first = []
    count = 0
    for i, (line, trial) in enumerate(
        zip(result.stdout.splitlines(), trials, strict=True)
    ):
        val, *words = map(int, line.split())
        optimum_value, rectangles = optimum(*trial)
        boxes = list(itertools.batched(words, 4))
        require(
            len(boxes) <= 4
            and all(p in rectangles for p in boxes)
            and all(apart(a, b) for a, b in itertools.combinations(boxes, 2))
            and membership(boxes)
            and val == sum(map(size, boxes)) == optimum_value,
            f"tiny mismatch {i} on {trial} with {boxes}, {val} and {optimum_value}",
        )
        if i < 5:
            first.append(val)
        count += len(rectangles)
    require(first == [18, 9, 256, 0, 0], "missing diagonal or split control")
    print("Matched", len(trials), "tiny layouts and", count, "legal rectangles")
    return count


if __name__ == "__main__":
    with TemporaryDirectory(prefix="sv-corners-", ignore_cleanup_errors=True) as folder:
        exe = Path(folder) / "check"
        build(exe, tiny=True)
        run(exe)
