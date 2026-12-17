"""Check line-constrained packing by enumerating every tiny legal rectangle."""

import argparse
import bisect
import itertools
import random
import subprocess
import tempfile
from pathlib import Path

SMALL, LARGE, CLEARANCE = 3, 7, 2
HERE = Path(__file__).resolve().parent
CPP = HERE / "strip.cpp"


def gap(a, b):
    dx = max(0, a[0] - b[2], b[0] - a[2])
    dy = max(0, a[1] - b[3], b[1] - a[3])
    return dx**2 + dy**2


def cost(a):
    return (a[2] - a[0]) * (a[3] - a[1])


def inside(a, line):
    return a[1] <= line < a[3]


def valid(a, w, h):
    x, y, u, v = a
    return (
        min(x, y, w - u, h - v) >= CLEARANCE
        and SMALL <= u - x <= LARGE
        and SMALL <= v - y <= LARGE
    )


def brute(w, h, line, obstacles):
    endings = []
    for x in range(CLEARANCE, w - CLEARANCE - SMALL + 1):
        for y in range(
            max(CLEARANCE, line - LARGE + 1), min(line, h - CLEARANCE - SMALL) + 1
        ):
            for dx in range(SMALL, min(w - CLEARANCE - x, LARGE) + 1):
                for dy in range(
                    max(SMALL, line - y + 1), min(h - CLEARANCE - y, LARGE) + 1
                ):
                    item = (x, y, x + dx, y + dy)
                    if all(gap(item, o) >= CLEARANCE**2 for o in obstacles):
                        endings.append((x + dx, x, dx * dy))
    endings.sort()
    stops = [i[0] for i in endings]
    score = [0]
    for _, x, area in endings:
        j = bisect.bisect_right(stops, x - CLEARANCE)
        score.append(max(score[-1], score[j] + area))
    return len(endings), score[-1]


def solve(exe, w, h, wires, fixed, line, starts=()):
    initial = fixed + list(starts)
    text = f"{w * 5} {h * 5} {len(wires)} {len(initial)} 1\n"
    for rec in [*wires, *initial]:
        text += " ".join(str(5 * k) for k in rec) + "\n"
    result = subprocess.run(
        [exe, "row", str(line)],
        input=text,
        check=True,
        text=True,
        capture_output=True,
        timeout=30,
    )
    rows = [tuple(int(a) // 5 for a in s.split()) for s in result.stdout.splitlines()]
    assert all(r in rows for r in fixed)
    assert all(valid(r, w, h) for r in rows)
    assert all(gap(r, s) >= CLEARANCE**2 for r, s in itertools.combinations(rows, 2))
    assert all(gap(r, s) >= CLEARANCE**2 for r in rows for s in wires)
    assert all(r in fixed or inside(r, line) for r in rows)
    return sum(cost(r) for r in rows) - sum(cost(q) for q in fixed), [
        r for r in rows if r not in fixed
    ]


def verify(exe, count):
    rng = random.Random(41700)
    rectangles = 0
    kinds = set()
    for k in range(count):
        w, h = rng.randint(10, 24), rng.randint(10, 19)
        line = rng.randrange(h)
        fixed = []
        wires = []
        for _ in range(rng.randint(0, 5)):
            x, y = rng.randrange(w), rng.randrange(h)
            shape = (x, y, min(w, x + rng.randint(1, 4)), min(h, y + rng.randint(1, 5)))
            if (
                valid(shape, w, h)
                and not inside(shape, line)
                and all(gap(shape, r) >= 4 for r in fixed + wires)
            ):
                fixed.append(shape)
            elif all(gap(shape, r) >= 4 for r in fixed):
                wires.append(shape)
        n, expected = brute(w, h, line, fixed + wires)
        actual, rows = solve(exe, w, h, wires, fixed, line)
        if expected != actual:
            raise ValueError((w, h, line, fixed, wires, actual, expected))
        if rows:
            assert solve(exe, w, h, wires, fixed, line, rows[:1])[0] == expected
        kinds.add(len(rows))
        rectangles += n
    if count >= 60:
        assert {0, 1, 2} <= kinds
    print("ORACLE", count, rectangles, "possible rectangles", sorted(kinds))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--trials", type=int, default=200)
    cli.add_argument("--binary", type=Path)
    args = cli.parse_args()
    with tempfile.TemporaryDirectory() as f:
        executable = Path(f) / "tiny"
        if not args.binary:
            subprocess.run(
                [
                    "c++",
                    "-O2",
                    "-std=c++17",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-DMICRO_CHECK",
                    str(CPP),
                    "-o",
                    str(executable),
                ],
                check=True,
                timeout=900,
            )
        verify(args.binary or executable, args.trials)


if __name__ == "__main__":
    main()
