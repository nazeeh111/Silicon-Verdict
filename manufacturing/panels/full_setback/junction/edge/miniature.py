"""Check the small row solver by enumerating entire neighbor menus first."""

import argparse
import hashlib
import random
import subprocess
from itertools import product
from pathlib import Path

from manufacturing.records import formatted, require

SMALL, LARGE, GAP = 3, 7, 5


def area(box):
    if box is None:
        return 0
    x, y, u, v = box
    return (u - x) * (v - y)


def distance(a, b):
    x, y, u, v = a
    l, bottom, r, top = b
    return max(0, l - u, x - r) ** 2 + max(0, bottom - v, y - top) ** 2


def free(r, boxes):
    return all(distance(r, b) >= GAP**2 for b in boxes)


def test_set():
    for w in range(1, 27):
        yield w, [], []
    # Include an edge of minimum height with exact (3,4) corner clearance,
    # its one-step failure, a carried menu and a menu shared by three islands.
    for left in range(1, 9):
        for low in (6, 7, 8, 9, 10, 11):
            yield 14, [(left, low, left + 2, low + 1)], []
    for w in (12, 15, 17, 23, 27):
        for x in range(0, w - LARGE + 1, 2):
            yield w, [], [[(x, y, x + 7, 13) for y in range(6, 11)]]
    yield 24, [], [[(5, 8, 12, 15), (5, 11, 12, 15)]]
    yield 24, [], [[(0, 6, 3, 10)], [(8, 10, 11, 14)], [(16, 9, 22, 14)]]
    yield 29, [(13, -2, 14, 4)], [[(0, 6, 5, 10)], [(22, 12, 29, 16)]]
    yield 41, [], [[(x, 10, x + 3, 13)] for x in (0, 9, 18, 27, 36)]
    rng = random.Random(3901732)
    for i in range(228):
        w = rng.randrange(7, 37)
        fixed = []
        for _ in range(i % 5):
            x, y = rng.randrange(-6, w + 2), rng.randrange(-6, 15)
            fixed.append((x, y, x + rng.randrange(1, 7), y + rng.randrange(1, 5)))
        menus = []
        x = rng.randrange(0, min(w, 9))
        while x + SMALL <= w:
            b = rng.randrange(x + SMALL, min(w, x + LARGE) + 1)
            available = set()
            for _ in range(rng.randrange(1, 5)):
                y = rng.randrange(2, 15)
                r = (x, y, b, y + rng.randrange(SMALL, LARGE + 1))
                if free(r, fixed):
                    available.add(r)
            if available:
                menus.append(sorted(available))
            x = b + GAP + rng.randrange(4)
        yield w, fixed, menus


def enumerate_cases(case):
    """Enumerate all legal rectangles first, without prefix-frontier states."""
    w, fixed, menus = case
    choices = []
    for a in range(w):
        for b in range(a + SMALL, min(a + LARGE, w) + 1):
            for h in range(SMALL, LARGE + 1):
                if free((a, 0, b, h), fixed):
                    choices.append((a, 0, b, h))
    maximum = 0
    completions = 0
    for chosen in product(*([None, *m] for m in menus)):
        occupied = tuple(r for r in chosen if r is not None)
        allowed = [[] for _ in range(w)]
        for r in choices:
            if free(r, occupied):
                allowed[r[0]].append((r[2], area(r)))

        suffix = [0] * (w + GAP + 1)
        for a in range(w - 1, -1, -1):
            suffix[a] = suffix[a + 1]
            for b, value in allowed[a]:
                suffix[a] = max(suffix[a], value + suffix[b + GAP])
        maximum = max(maximum, sum(map(area, occupied)) + suffix[0])
        completions += 1
    return maximum, completions, len(choices)


def encode(case):
    w, fixed, menus = case
    tokens = [w, len(fixed), len(menus)]
    for r in fixed:
        tokens.extend(r)
    for m in menus:
        tokens.extend([m[0][0], m[0][2], len(m)])
        for _, y, _, v in m:
            tokens.extend((y, v))
    return " ".join(map(str, tokens)) + "\n"


def candidate(line, case, optimum):
    w, fixed, menus = case
    score, n, *values = map(int, line.split())
    require(score == optimum and n >= 0 and len(values) == 4 * n, "small score")
    groups = [set(m) for m in menus]
    boxes = []
    for i in range(n):
        r = tuple(values[4 * i : 4 * i + 4])
        x, y, u, v = r
        require(
            0 <= x < u <= w
            and y >= 0
            and SMALL <= u - x <= LARGE
            and SMALL <= v - y <= LARGE,
            "side",
        )
        if y:
            require(any(r in group for group in groups), "foreign alternative")
            groups = [m for m in groups if r not in m]
        require(free(r, boxes) and free(r, fixed), "illegal contact")
        boxes.append(r)
    require(sum(map(area, boxes)) == score, "false area")
    return boxes


def run(binary):
    cases = list(test_set())
    source = "".join(encode(c) for c in cases).encode()
    replies = subprocess.check_output([str(binary)], input=source, timeout=900)
    rows = replies.splitlines()
    require(len(rows) == len(cases), "incomplete small run")
    total = solutions = active = three = exact = 0
    for case, row in zip(cases, rows, strict=True):
        optimum, number, pool = enumerate_cases(case)
        total += pool
        solutions += number
        boxes = candidate(row, case, optimum)
        if any(z[1] > 0 for z in boxes):
            active += 1
        if sum(z[1] == 0 for z in boxes) >= 3:
            three += 1
        exact += int(
            any(
                distance(a, b) == GAP**2 and a[1] < b[1] and a[2] < b[0]
                for a in boxes
                for b in boxes + case[1]
            )
        )
    require(three and active and exact, "unexercised controls")
    return {
        "cases": len(rows),
        "base_pool": total,
        "menu_settings": solutions,
        "returned_neighbors": active,
        "three_or_more_along_edge": three,
        "positive_x_exact_diagonal": exact,
        "inputs": hashlib.sha256(source).hexdigest(),
        "outputs": hashlib.sha256(replies).hexdigest(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    print(formatted(run(parser.parse_args().binary.resolve())).decode(), end="")
