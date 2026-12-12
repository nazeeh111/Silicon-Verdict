"""Test the local optimization kernel against all single and split replacements."""

import random
import tempfile
from itertools import combinations
from pathlib import Path

from manufacturing.records import require

from .combine import measure
from .compute import BUILD
from .local import build, solve


def distance(a, b):
    dx = max(a[0] - b[2], b[0] - a[2], 0)
    dy = max(a[1] - b[3], b[1] - a[3], 0)
    return dx * dx + dy * dy


def tiny(exe):
    rng = random.Random(151)

    # A separate binary has minimum side 3, maximum side 7 and gap 2.
    # Scale to input nm so all parser paths agree with deployed use.
    def scale(box):
        return tuple(5 * x for x in box)

    for i in range(32):
        w, h = rng.randrange(9, 16), rng.randrange(10, 17)
        initial = (2, 2, 5, 5)
        holes = []
        for j in range(i % 5):
            x, y = rng.randrange(0, w), rng.randrange(0, h)
            r = (x, y, x + 1, y + 1)
            if distance(initial, r) >= 4 and r not in holes:
                holes.append(r)
        options = []
        for x in range(2, w - 4):
            for y in range(2, h - 4):
                for u in range(x + 3, min(x + 7, w - 2) + 1):
                    for v in range(y + 3, min(y + 7, h - 2) + 1):
                        box = (x, y, u, v)
                        if all(distance(box, b) >= 4 for b in holes):
                            options.append(box)
        want = max(measure([x]) for x in options)
        by_y = [0] * (h + 1)
        for x in options:
            by_y[x[3]] = max(by_y[x[3]], measure([x]))
        for x in options:
            want = max(want, measure([x]) + max(by_y[: x[1] - 1]))
        got, _ = solve(
            exe, 5 * w, 5 * h, [scale(r) for r in holes], [scale(initial)], 1, 100
        )
        result = [tuple(x // 5 for x in r) for r in got]
        require(
            1 <= len(result) <= 2
            and measure(result) == want
            and all(x in options for x in result)
            and all(distance(a, b) >= 4 for a, b in combinations(result, 2)),
            f"tiny optimum {i}",
        )
    print(
        "32 windows match exact enumeration of allowed boxes and vertical separations."
    )


def floors(exe):
    start = [(420, 420, 5420, 5420)]
    expected = 5000 * (5000 + 1580)
    boxes, _ = solve(exe, 5840, 7840, [], start, 1, 2100)
    require(measure(boxes) == expected and len(boxes) == 2, "two allowed rectangles")
    require(
        boxes == [(420, 420, 5420, 5420), (420, 5840, 5420, 7420)]
        or distance(*boxes) == 420**2,
        "exact gap",
    )
    boxes, _ = solve(exe, 5840, 5840, [], start, 2, 2200)
    require(boxes == start, "stable maximum square")
    print("Full-size split and saturated boundary agree.")


def main():
    BUILD.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD, ignore_cleanup_errors=True) as path:
        exe = Path(path) / "solve"
        build(exe, tiny=True)
        tiny(exe)
        build(exe)
        floors(exe)


if __name__ == "__main__":
    main()
