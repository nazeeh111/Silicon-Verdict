"""Six arithmetic generators in a disjoint finite frame. No outcome data are read."""

import itertools
import sys
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
BUILD = ROOT / "build/mirror"
OUT = BUILD / "records"
DATA = BASE / "records"
SV4 = BASE.parent / "portability"
sys.path.insert(0, str(SV4))
import candidates
import circuits
import flow
import reader
from flow import encoded, hashfile, require  # noqa: F401

METHODS = ("direct", "binary", "signed", "skew", "shared", "joint")
PLAN = "85b415937a7a970789779b7ad083f8ae8ad1d440f65e50d56de6c74fbe1f5728"
TRAIN = "084f050c6326cfb7a17d2437c289e733c520260c4400287d675c8ff472855784"
TRAINING = SV4 / "records/periods.csv"
ORIGINAL = circuits.Graph


def remaining():
    known = set()
    for frame in (
        candidates.designs.TASKS,
        candidates.prior(),
        candidates.TASKS,
        candidates.PHASES["test"],
    ):
        known.update(tuple(sorted(p)) for p in frame.values())
    pool = set(itertools.combinations(range(3, 32, 2), 2)) - known
    require(len(pool) == 51, "wrong cohort")
    return {f"k{x:02d}x{y:02d}": (x, y) for x, y in sorted(pool)}


TASKS = remaining()
JOBS = tuple(itertools.product(TASKS, METHODS))


def wrap(k):
    return (k + 128) % 256 - 128


class Basis:
    """Compile shared expressions with separate balanced positive/negative groups."""

    def __init__(self):
        self.ops = []
        self.depth = [0, 0]
        self.low = [0, 0]
        self.adders = self.positions = 0

    def emit(self, op, a, b):
        self.ops.append((op, a, b))
        if op == "<<":
            self.depth.append(self.depth[a])
            self.low.append(min(8, self.low[a] + b))
        else:
            u, v = self.low[a], self.low[b]
            self.adders += 1
            self.positions += 8 - (max(u, v) if op == "+" else v)
            self.low.append(min(u, v))
            self.depth.append(1 + max(self.depth[a], self.depth[b]))
        return len(self.ops) + 1

    def balanced(self, terms):
        while len(terms) > 1:
            terms = [
                self.emit("+", terms[i], terms[i + 1])
                if i + 1 < len(terms)
                else terms[i]
                for i in range(0, len(terms), 2)
            ]
        return terms[0]

    def compile(self, x, y, params):
        swap, minus, shift, c = params
        u, v = swap, 1 - swap
        left, right = (y, x) if swap else (x, y)
        sign = -1 if minus else 1
        basis = self.emit(
            "-" if minus else "+", u, self.emit("<<", v, shift) if shift else v
        )
        terms = {1: [], -1: []}
        for node, w in (
            (basis, c),
            (u, wrap(left - c)),
            (v, wrap(right - sign * (c << shift))),
        ):
            for polarity, k in circuits.digits(abs(w), True):
                terms[polarity if w > 0 else -polarity].append(
                    self.emit("<<", node, k) if k else node
                )
        p = self.balanced(terms[1])
        if terms[-1]:
            p = self.emit("-", p, self.balanced(terms[-1]))
        require(p == len(self.ops) + 1, "unused output")
        return (self.adders, self.depth[p], self.positions, *params), tuple(self.ops)


@lru_cache(None)
def code(x, y, method):
    require(
        3 <= x < y <= 31 and x % 2 and y % 2 and method in ("joint", "shared"),
        "graph input",
    )
    if method == "shared":
        return Basis().compile(x, y, (0, 0, 0, x))
    results = [
        Basis().compile(x, y, p)
        for p in itertools.product(range(2), range(2), range(5), range(1, 32))
    ]
    require(len(results) == 620, "search count")
    return min(results)


class Graph(ORIGINAL):
    def __init__(self, x, y, method):
        if method in METHODS[:4]:
            super().__init__(x, y, method)
            return
        self.x, self.y = x, y
        self.key, self.ops = code(x, y, method)
        self.adders = self.key[0]


@contextmanager
def tool_context():
    """Bind the published wrapper, proof scripts and per-pin parser for one process."""
    previous = []

    def change(module, **fields):
        for key, value in fields.items():
            previous.append((module, key, getattr(module, key)))
            setattr(module, key, value)

    try:
        change(circuits, Graph=Graph, TASKS=TASKS, OUT=BUILD / "ice")
        change(flow, Graph=Graph, BUILD=BUILD, OUT=OUT)
        change(reader, Graph=Graph, PHASES={"mirror": TASKS})
        with circuits.screen_context():
            yield
    finally:
        for mod, key, val in reversed(previous):
            setattr(mod, key, val)


def core_check():
    require(
        __debug__
        and hashfile(BASE / "plan.md") == PLAN
        and hashfile(TRAINING) == TRAIN,
        "changed protocol",
    )
    require(len(JOBS) == 306 and len(set(JOBS)) == 306, "duplicate row")


if __name__ == "__main__":
    from collections import Counter

    core_check()
    all_terms = Counter()
    for task, (x, y) in TASKS.items():
        g = Graph(x, y, "joint")
        all_terms[g.adders] += 1
        print(task, g.key)
    print("Word add/sub count", all_terms)
