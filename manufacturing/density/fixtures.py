"""Compare the accelerated sweep with direct square enumeration on small windows."""

import subprocess
from itertools import groupby
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from manufacturing.records import require

from .compute import BUILD, apply, compile_grid


def alternative(w, h, rect, minimum=200, gap=84):
    # Indices refer to 5 nm cells. Use squared physical distances in nm.
    field = [bytearray(w) for _ in range(h)]
    feasible = 0
    for x in range(w - minimum + 1):
        for y in range(h - minimum + 1):

            def away(z, x=x, y=y):
                a, b, c, d = z
                dx = max(0, a - x - minimum, x - c)
                dy = max(0, b - y - minimum, y - d)
                return (5 * dx) ** 2 + (5 * dy) ** 2 >= 420**2

            if all(away(q) for q in rect):
                feasible += 1
                for row in field[y : y + minimum]:
                    row[x : x + minimum] = b"\x01" * minimum

    def capacity(row):
        total = 0
        for key, group in groupby(row):
            if key:
                length = len(list(group))
                # Enumerate the feasible counts of fillers in this run.
                total += max(
                    [0]
                    + [
                        min(k * 1000, length - gap * (k - 1))
                        for k in range(1, 1 + length // minimum)
                        if k * minimum + gap * (k - 1) <= length
                    ]
                )
        return total

    cells = sum(map(sum, field))
    return (
        feasible,
        cells * 25,
        25 * sum(map(capacity, field)),
        25 * sum(map(capacity, zip(*field))),
    )


def test(exe):
    rng = Random(125603)
    cases = [
        (200, 200, []),
        (200, 201, [(0, 0, 1, 1)]),
        (2400, 200, []),
        (200, 4150, []),
        (285, 201, [(284, 0, 285, 201)]),  # Single permitted x at 420 nm clearance
        (284, 201, [(283, 0, 284, 201)]),  # Miss by 5 nm
        (261, 261, [(260, 260, 261, 261)]),  # Euclidean distance just over 420 nm
        (260, 260, [(259, 259, 260, 260)]),
        (305, 214, [(0, 0, 5, 10), (294, 176, 305, 207)]),
        (309, 226, [(10, 198, 16, 209)]),
        (210, 310, [(32, 2, 54, 4)]),
        (300, 300, [(0, 0, 300, 300)]),
    ]
    for _ in range(9):
        w, h = rng.randrange(289, 309), rng.randrange(210, 227)
        x, y = rng.randrange(1, 16), rng.randrange(1, 170)
        cases.append((w, h, [(x, y, x + 4, y + 6)]))
    for w, h, rect in cases:
        want = alternative(w, h, rect)
        observed = apply(exe, w * 5, h * 5, [[v * 5 for v in q] for q in rect])
        require(
            want
            == tuple(
                observed[k]
                for k in ("origins", "envelope_nm2", "rows_nm2", "columns_nm2")
            ),
            "disagreement " + repr((w, h, rect, want, observed)),
        )
    for case in (
        "1000 1000 1\n0 0 1001 5",
        "999 999 0",
        "2000 2000 0 EXTRA",
        "1000 1000 1\n0 0 20 0",
    ):
        run = subprocess.run(
            [exe], input=case, text=True, capture_output=True, check=False
        )
        require(run.returncode != 0, "accepted invalid geometry")
    print(len(cases), "direct-vs-sweep windows and four rejections passed.")


if __name__ == "__main__":
    BUILD.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=BUILD, ignore_cleanup_errors=True) as temp:
        test(compile_grid(Path(temp)))
