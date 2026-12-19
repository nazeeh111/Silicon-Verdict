"""Portable evaluator for the December 19 Trace-RTL arithmetic pilot.

Adapted from prefix/add.py and prefix/learn.py (MIT, copyright 2026 Trace RTL
pilot contributors). The original notice and weight file accompany this code.
"""

import argparse
import ast
import json
import math
import random
import struct
import zipfile
from functools import lru_cache
from pathlib import Path

from manufacturing.records import digest, formatted, require

ROOT = Path(__file__).resolve().parent
UP = ROOT / "upstream"
PIN = "c923d5e6ab123ad64e0388de52df03d016905d42e06aba59beede68fe3c69f69"
WEIGHT = "46f932ac7e2277334350c52f94e06dcc126fc8286ea693da24b97e866b10f32d"
TRAIN = (12, 20, 28, 36, 44, 52, 60, 68, 76)
TEST = tuple((w, "add") for w in range(16, 73, 8)) + tuple(
    (w, k) for k in ("sub", "cin", "addsub") for w in (32, 64)
)
BASELINES = ("ripple", "skip2", "skip4", "skip8", "ks", "brent")
METHODS = ("default", "depth", "neural", "linear", "random", *BASELINES)


def locked():
    b = (UP / "inputs.json").read_bytes()
    require(digest(b) == PIN, "changed upstream inventory")
    book = json.loads(b)
    for path, info in book["files"].items():
        if info["retained"]:
            data = (UP / Path(path).name).read_bytes()
            require(
                len(data) == info["bytes"] and digest(data) == info["sha256"],
                "upstream file " + path,
            )
    return book


def block(z, key, dims):
    blob = z.read(key + ".npy")
    require(blob[:8] == b"\x93NUMPY\x01\x00", "expected NPY 1.0")
    start = 10 + int.from_bytes(blob[8:10], "little")
    shape = ast.literal_eval(blob[10:start].decode("ascii"))
    require(
        shape == {"descr": "<f8", "fortran_order": False, "shape": dims}, "array schema"
    )
    values = struct.unpack("<" + "d" * math.prod(dims), blob[start:])
    require(all(map(math.isfinite, values)), "nonfinite coefficient")
    if len(dims) == 1:
        return values
    return tuple(values[i :: dims[1]] for i in range(dims[1]))


@lru_cache(maxsize=1)
def weights():
    locked()
    require(digest((UP / "prefix.npz").read_bytes()) == WEIGHT, "network changed")
    shapes = {"a": (17,), "b": (17,), "c": (2,), "d": (2,), "linear": (18, 2)}
    sizes = ((17, 24), (24,), (24, 2), (2,))
    require(5 * sum(map(math.prod, sizes)) == 2410, "parameter count")
    for seed in range(5):
        for j, shape in enumerate(sizes):
            shapes[f"s{seed}_{j}"] = shape
    with zipfile.ZipFile(UP / "prefix.npz") as z:
        require(
            sorted(z.namelist()) == sorted(k + ".npy" for k in shapes), "array count"
        )
        return {k: block(z, k, shape) for k, shape in shapes.items()}


def fixed(n, k):
    out = [0]
    for i in range(1, n):
        if k == "bk":
            d = (i + 1) & -(i + 1)
        elif k == "ks":
            d = 1 << (i.bit_length() - 1)
        elif k == "brent":
            d = min((i + 1) & -(i + 1), (i + 1) // 2)
        elif k.startswith("skip"):
            width = int(k[4:])
            d = width if (i + 1) % width == 0 else 1
        else:
            require(k == "ripple", "unsupported topology")
            d = 1
        out.append(min(i, d))
    return out


def random_graph(n, r):
    width = r.choice((2, 3, 4, 5, 6, 8, 12, 16))
    offset = r.randrange(width)
    keep = r.choice((0.0, 0.4, 0.65, 0.8, 1.0))
    graph = [0]
    for i in range(1, n):
        if (i - offset) % width == 0 and r.random() < keep:
            d = width
        elif r.random() < 0.86:
            d = 1
        else:
            d = r.choice((2, 3, 4, 8))
        graph.append(min(i, d))
    return graph


def candidates(n):
    require(type(n) is int and 8 <= n <= 80, "width")
    rng = random.Random(418 + n)
    bank = [fixed(n, k) for k in ("ripple", "skip2", "skip4", "skip8", "bk", "ks")]
    for width in (3, 4, 5, 6, 8):
        for start in range(width, n - 1, width):
            for end in range(start + 1, n, width):
                p = fixed(n, "ripple")
                for i in range(start, end, width):
                    p[i] = width
                bank.append(p)
    bank.extend(random_graph(n, rng) for _ in range(768))
    return tuple(dict.fromkeys((*g[:-1], 1) for g in bank))


def features(p):
    n = len(p)
    require(
        p[0] == 0
        and all(type(d) is int and 0 < d <= i for i, d in enumerate(p[1:], 1)),
        "stride",
    )
    nodes = set()

    def block_cost(i, d):
        if d <= 1 or (i, d) in nodes:
            return
        nodes.add((i, d))
        half = d // 2
        block_cost(i, half)
        block_cost(i - half, d - half)

    for i, d in enumerate(p[:-1]):
        block_cost(i, d)
    f = [1 / n, n, len(nodes) / n]
    f.extend(
        sum(a <= d <= b for d in p[:-1]) / n
        for a, b in ((2, 2), (3, 4), (5, 8), (9, n))
    )
    for threshold in (1, 2):
        dep = [0]
        fan = [0] * n
        saved = 0
        for i, step in enumerate(p[:-1]):
            d = 1 if step <= threshold else step
            j = i + 1 - d
            fan[j] += 1
            dep.append(1 + max(dep[j], (d - 1).bit_length()))
            saved += d - 1
        f.extend(
            (max(dep), sum(dep) / n, max(fan), sum(x > 1 for x in fan) / n, saved / n)
        )
    return tuple(f)


def dense(x, w, b):
    return tuple(
        sum(a * y for a, y in zip(x, row, strict=True)) + c
        for row, c in zip(w, b, strict=True)
    )


def infer(f):
    net = weights()
    z = tuple((x - a) / b for x, a, b in zip(f, net["a"], net["b"], strict=True))

    def units(v):
        return tuple(u * d + c for u, d, c in zip(v, net["d"], net["c"], strict=True))

    predicted = []
    for seed in range(5):
        w, b, u, v = (net[f"s{seed}_{j}"] for j in range(4))
        h = tuple(map(math.tanh, dense(z, w, b)))
        predicted.append(units(dense(h, u, v)))
    linear = units(dense((*z, 1), net["linear"], (0.0, 0.0)))
    pessimistic = []
    for group, bias in zip(zip(*predicted, strict=True), (0.5, -0.5), strict=True):
        mean = sum(group) / 5
        sigma = math.sqrt(sum((x - mean) ** 2 for x in group) / 5)
        pessimistic.append(mean + bias * sigma)
    return (*predicted, linear, tuple(pessimistic))


@lru_cache(maxsize=40)
def scored(n):
    bank = candidates(n)
    return [(g, f, infer(f)) for g in bank for f in (features(g),)]


def select(n, op):
    require(
        n not in TRAIN and op in ("add", "sub", "cin", "addsub"),
        "operation or training overlap",
    )
    bank = scored(n)
    floor = 0.12 if op == "add" else 0.25
    cap = 43 if op == "add" else 39

    def cost(t):
        area, slack = t
        return area + 10 * max(0, floor - slack)

    def choose(j):
        return list(min(bank, key=lambda it: cost(it[2][j]))[0])

    heuristic = min(bank, key=lambda it: it[1][2] + 10 * max(0, it[1][12] - cap))
    picks = {
        "default": None,
        "depth": list(heuristic[0]),
        "neural": choose(6),
        "linear": choose(5),
        "random": list(random.Random(207 + n).choice(bank)[0]),
    }
    for k in BASELINES:
        picks[k] = fixed(n, k)
    control = {"skip3": fixed(n, "skip3"), **{f"seed{i}": choose(i) for i in range(5)}}
    return picks, control


def construct(n, op, p=None):
    require(
        type(n) is int and 8 <= n <= 80 and op in ["add", "sub", "addsub", "cin"],
        "parameters",
    )
    if p is not None:
        require(len(p) == n, "carry count")
        features(p)
    extra = {"add": "", "sub": "", "addsub": ", input sub", "cin": ", input cin"}[op]
    lines = [f"module top(input [{n - 1}:0] a,b{extra}, output [{n - 1}:0] y);"]
    if p is None:
        lines.append(
            "assign y = "
            + {
                "add": "a+b",
                "sub": "a-b",
                "addsub": "sub ? a-b : a+b",
                "cin": "a+b+cin",
            }[op]
            + ";"
        )
        return "\n".join(lines + ["endmodule", ""])
    inv = {"add": "b", "sub": "~b", "addsub": "b ^ {" + str(n) + "{sub}}", "cin": "b"}[
        op
    ]
    c0 = {"add": "1'b0", "sub": "1'b1", "addsub": "sub", "cin": "cin"}[op]
    lines.extend(
        [
            f"wire [{n - 1}:0] t = {inv};",
            f"wire [{n - 1}:0] z = a ^ t;",
            f"wire [{n - 1}:0] g = a & t;",
            f"wire [{n - 1}:0] c;",
            f"assign c[0] = {c0};",
        ]
    )
    memo = {}

    def block(lo, hi):
        require(lo <= hi, "interval")
        if lo == hi:
            return f"g[{lo}]", f"z[{lo}]"
        if (lo, hi) not in memo:
            mid = (lo + hi) // 2
            gl, pl = block(lo, mid)
            gh, ph = block(mid + 1, hi)
            gn = f"g_{lo}_{hi}"
            pn = f"p_{lo}_{hi}"
            lines.extend(
                [f"wire {gn} = {gh} | ({ph} & {gl});", f"wire {pn} = {ph} & {pl};"]
            )
            memo[lo, hi] = (gn, pn)
        return memo[lo, hi]

    for i in range(n - 1):
        d = p[i] or 1
        lo = i + 1 - d
        gh, ph = block(lo, i)
        lines.append(f"assign c[{i + 1}] = {gh} | ({ph} & c[{lo}]);")
    lines.append("assign y = z ^ c;")
    return "\n".join(lines + ["endmodule", ""])


def audit():
    locked()
    frozen = json.loads((UP / "frozen.json").read_bytes())
    check = json.loads((UP / "audit-frozen.json").read_bytes())
    predicted = []
    counter = []
    counts = {}
    for n, op in TEST:
        picks, controls = select(n, op)
        predicted.extend([n, op, k, p] for k, p in picks.items())
        counter.extend([n, op, k, p] for k, p in controls.items())
        counts[str(n)] = len(scored(n))
        print(n, op, len(scored(n)), "candidates", flush=True)
    for actual, expected in ((predicted, frozen["jobs"]), (counter, check)):
        for x, y in zip(actual, expected, strict=True):
            require(x == y, f"prediction {x} != {y}")
    require(
        frozen["weights"] == WEIGHT and (len(predicted), len(counter)) == (154, 84),
        "choice census",
    )
    tested = {}
    for filename, items in (("train", None), ("test", predicted), ("audit", counter)):
        old = [
            json.loads(s)
            for s in (UP / (filename + ".jsonl")).read_bytes().splitlines()
        ]
        observed = set()
        for x in old:
            n, op, p = x["n"], x["op"], x["p"]
            h = digest(construct(n, op, p).encode())
            require(h == x["sha"] and h not in observed, "upstream RTL bytes")
            observed.add(h)
            if items is None:
                require(
                    n in TRAIN and op == "add" and x["sat"], "upstream training scope"
                )
        tested[filename] = len(observed)
        if items is not None:
            known = {digest(construct(n, op, p).encode()) for n, op, k, p in items}
            if filename == "test":
                require(known == observed, "test support")
                prior = observed
            else:
                require(observed <= known <= observed | prior, "audit support")
    return {
        "schema": "sv-trace-pilot-1",
        "physical": False,
        "approved": False,
        "weight": WEIGHT,
        "neural_parameters": 2410,
        "ridge_parameters": 36,
        "test_decisions": len(predicted),
        "auxiliary_decisions": len(counter),
        "candidate_counts": counts,
        "matches": tested,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    cfg = parser.parse_args()
    report = audit()
    dest = ROOT / "receipt.json"
    blob = formatted(report)
    if cfg.record:
        with dest.open("xb") as out:
            out.write(blob)
    require(dest.read_bytes() == blob, "different reconstruction")
    print(digest(blob), report)
