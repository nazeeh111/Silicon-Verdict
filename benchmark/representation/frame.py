"""Issue an untouched reference sample and a deliberately difficult sample."""

import argparse
import csv
import itertools as it
import json
import sys
from collections import Counter
from fractions import Fraction as F
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "unmapped"))
import rewrite as r
from rewrite import encoded, hashfile, require, sha

# Historical modules prepend several sibling directories, including another
# evidence.py. Resolve our own entry points first after loading that engine.
sys.path.insert(0, str(HERE))
PROJECT = r.project
METHODS = ("signed", "split", "direct", "binary", "fold")
PRIOR = {
    "gain": (
        "d03983e27346ad16befd7b118317b6f0c4fb59360e016ad870a0cd0aae354b0b",
        "094070d6ac859a202df78af92b78479c879fbac79635e9a02a5e6d40b914ca99",
    ),
    "split": (
        "67df357ca52249c10b895404cb544f3e6e5d6822919529788428e8f25b8aa1c7",
        "92669f5a919808063ee652c82e218526bf416f4b994c0a2a250050cebd900312",
    ),
}
PLAN = "725b12580151cea0f9d6b6d963833da7fdb220aeb18d18bb61a332eab66afb4e"
DATA = HERE / "records"
BOOK = DATA / "programs.json"
BUILD = ROOT / "build/representation"
OUT = BUILD / "records"
ORDER = ("base", "names", "order", "both")
STAGES = ("map", *(a + "-" + b for a, b in it.product(ORDER, ("left", "right"))))


def task(k):
    x, y = map(int, k[1:].split("x"))
    require(
        k == f"k{x}x{y}" and 1 <= x < y <= 127 and (x & y & 1) == 1, "unexpected task"
    )
    return x, y


def ops(x, y, method):
    require(method in METHODS, "unknown recipe")
    if method in ("split", "fold"):
        require(65 <= x < y <= 127 and (x & y & 1) == 1, "coefficient restriction")
        folded = method == "fold"
        u, v = (128 - x, 128 - y) if folded else (x - 64, y - 64)
        rows = list(r.code(u, v, "signed"))
        end = len(rows) + 1
        rows.extend([("+", 0, 1), ("<<", end + 1, 7 if folded else 6)])
        rows.append(("-", end + 2, end) if folded else ("+", end, end + 2))
    else:
        rows = list(r.code(x, y, method))
    require(r.exact(rows) == (x, y), "coefficient proof")
    return [list(q) for q in rows]


def program(x, y, m):
    return r.Program(x, y, ops(x, y, m))


def risk(x, y):
    scores = []
    for m in METHODS:
        if m != "direct":
            g = program(x, y, m)
            scores.append((g.adders, r.features(g.ops)[0]))
    return sum((x - a) * (y - b) < 0 for (x, y), (a, b) in it.combinations(scores, 2))


def frame():
    pool = {f"k{x}x{y}": risk(x, y) for x, y in it.combinations(range(97, 128, 2), 2)}
    order = sorted(pool, key=lambda k: sha(("sv-presentation-1|" + k).encode()))
    sample = order[:24]
    stress = sorted(order[24:], key=lambda k: -pool[k])[:8]
    require(len(pool) == 120 and len(set(sample + stress)) == 32, "selection failure")
    return sample, stress, pool


def features(instructions, period, flags):
    require(
        type(period) is int and period > 0 and type(flags) is int and flags >= 0,
        "bad map",
    )
    depths = [0, 0]
    reuse = Counter()
    counts = Counter()
    for op, a, b in instructions:
        counts[op] += 1
        reuse[a] += 1
        if op in ("+", "-"):
            reuse[b] += 1
            depths.append(1 + max(depths[a], depths[b]))
        else:
            depths.append(depths[a] + int(op == "*"))
    return (
        F(period, 10**6),
        F(min(flags, 12), 4),
        F(counts["+"], 8),
        F(counts["-"], 4),
        F(counts["*"], 2),
        F(counts["<<"], 8),
        F(max(depths), 8),
        F(max((reuse[i] for i in range(2, len(depths))), default=0), 4),
    )


def training():
    result = {}
    for study, pins in PRIOR.items():
        folder = HERE.parent / study / "records"
        book, actual = (folder / k for k in ("programs.json", "costs.csv"))
        require((hashfile(book), hashfile(actual)) == pins, "old data changed")
        sources = json.loads(book.read_bytes())["programs"]
        with actual.open(newline="") as handle:
            data = list(csv.DictReader(handle))
        rows = {(z["task"], z["method"]): z for z in data}
        require(
            len(rows) == len(data) == 9 * len(sources),
            "duplicate or missing training row",
        )
        for name in sorted(sources):
            x, y = task(name)
            require(65 <= x < y <= 95 and name not in result, "overlap")
            result[name] = {}
            for m in METHODS[:-1]:
                record = rows[name, m]
                base = sources[name][m]
                code = ops(x, y, m)
                require(
                    code == base["ops"]
                    and sha(r.Program(x, y, code).render().encode())
                    == base["source"]
                    == record["rtl"],
                    "training graph",
                )
                period, flags, cost = map(
                    int,
                    (record["mapped_fs"], record["mapped_limits"], record["target"]),
                )
                require(
                    record["left_issues"] == record["right_issues"] == "[]"
                    and cost == max(int(record["left"]), int(record["right"])),
                    "training coverage",
                )
                result[name][m] = (features(code, period, flags), cost - period)
    require(len(result) == 120, "wrong development bank")
    return result


def solve(matrix, rhs):
    """Exact elimination on the strictly positive definite normal matrix."""
    n = len(rhs)
    aug = [[*map(F, row), F(y)] for row, y in zip(matrix, rhs, strict=True)]
    for i in range(n):
        d = aug[i][i]
        require(d > 0, "not positive definite")
        aug[i] = [v / d for v in aug[i]]
        for j in range(n):
            if j != i:
                f = aug[j][i]
                aug[j] = [x - f * y for x, y in zip(aug[j], aug[i], strict=True)]
    return [row[-1] for row in aug]


def dot(a, b):
    return sum(v * w for v, w in zip(a, b, strict=True))


def train(previous):
    n = 8
    mat = [[F(4 * int(j == k)) for k in range(n)] for j in range(n)]
    rhs = [F(0)] * n
    for group in previous.values():
        require(set(group) == set(METHODS[:-1]), "unbalanced training")
        rows = list(group.values())
        center = [sum(col) / 4 for col in zip(*(a for a, _ in rows), strict=True)]
        mean = F(sum(v for _, v in rows), 4)
        for a, y in rows:
            z = [v - b for v, b in zip(a, center, strict=True)]
            for j in range(n):
                rhs[j] += z[j] * (y - mean)
                for k in range(n):
                    mat[j][k] += z[j] * z[k]
    beta = solve(mat, rhs)
    require(
        all(dot(a, beta) == b for a, b in zip(mat, rhs, strict=True)),
        "nonstationary fit",
    )
    return beta


def register():
    require(hashfile(HERE / "plan.md") == PLAN, "changed analysis plan")
    prior = training()
    weights = train(prior)
    ordinary, stress, pool = frame()
    programs = {}
    for name in ordinary + stress:
        require(name not in prior, "observed task")
        x, y = task(name)
        programs[name] = {}
        for m in METHODS:
            g = program(x, y, m)
            programs[name][m] = {
                "source": sha(g.render().encode()),
                "ops": [list(w) for w in g.ops],
                "adders": g.adders,
            }
    return {
        "evidence": "unplaced_programs",
        "physical": False,
        "approved": False,
        "plan": PLAN,
        "training": {name: list(h) for name, h in PRIOR.items()},
        "beta_fs": [str(z) for z in weights],
        "sample": ordinary,
        "stress": stress,
        "risk": pool,
        "tie_order": list(METHODS),
        "contexts": list(STAGES[1:]),
        "programs": programs,
    }


def read():
    book = register()
    require(BOOK.read_bytes() == encoded(book), "different design allocation")
    return book


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issue", action="store_true")
    parser.add_argument("--exhaustive", action="store_true")
    args = parser.parse_args()
    if args.issue:
        DATA.mkdir(exist_ok=True)
        with BOOK.open("xb") as f:
            f.write(encoded(register()))
    d = read()
    if args.exhaustive:
        for key in d["sample"] + d["stress"]:
            for m in METHODS:
                program(*task(key), m).exhaustive()
    print(
        hashfile(BOOK),
        len(d["sample"]),
        "ordinary",
        len(d["stress"]),
        "stress. No measurements.",
    )
