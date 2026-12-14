"""A byte compiler. It never reads timing or logic from the new designs."""

import csv
import hashlib
import itertools
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT / "benchmark/unmapped"
MIRROR = HOME.parent / "mirror"
RESULT = HOME / "records"
sys.path.insert(0, str(MIRROR))
import programs as project
from programs import encoded, hashfile, require

TRAINING = MIRROR / "records/placements.csv"
FIT_DATA = "005789574762933b3d7dfefe5a2f074112f0793bbe3ada8895e5abc231271a5f"
PRIOR = "6d333cfc9f5c5789e53545ee0e00430f58e73ccd4d21f2418f79265c045d68ea"
METHODS = (*project.METHODS, "analytic", "learned", "digits")
SUPPORT = ("signed", "binary", "shared")
FEATURES = (
    "delay",
    "stages",
    "active",
    "operators",
    "minus",
    "work",
    "shared",
    "shift_drop",
    "output_mass",
    "carry",
    "max_terms",
)
PARAMS = tuple(itertools.product(range(2), range(2), range(5), range(1, 64)))
FRAME = {
    f"k{x:02}x{y:02}": (x, y) for x, y in itertools.combinations(range(33, 64, 2), 2)
}
TRAIN_METHODS = ("signed", "binary", "shared", "joint")


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def order():
    require(
        hashfile(HOME / "plan.md") == PRIOR
        and len(FRAME) == 120
        and len(PARAMS) == 1260
        and not FRAME.keys() & project.TASKS.keys(),
        "changed design space",
    )
    return sorted(FRAME, key=lambda k: sha(("sv-before|" + k).encode()))


def group(terms):
    """Compile supplied signed terms in a fixed order, shifts then sign groups."""
    g = project.Basis()
    stack = {1: [], -1: []}
    for source, sign, k in terms:
        require(source in (0, 1) and sign in stack and 0 <= k <= 7, "digit")
        stack[sign].append(g.emit("<<", source, k) if k else source)
    p = g.balanced(stack[1])
    if stack[-1]:
        p = g.emit("-", p, g.balanced(stack[-1]))
    require(p == len(g.ops) + 1, "index of output")
    return tuple(g.ops)


def code(x, y, method):
    if method == "direct":
        return (("*", 0, x), ("*", 1, y), ("+", 2, 3))
    if method == "skew" and x == 3:
        # Original compiler elides the identity multiplication at floor(3/2).
        return (("+", 0, 1), ("*", 1, y // 2), ("+", 0, 3), ("<<", 4, 1), ("+", 2, 5))
    if method == "skew":
        return (
            ("+", 0, 1),
            ("*", 0, x // 2),
            ("*", 1, y // 2),
            ("+", 3, 4),
            ("<<", 5, 1),
            ("+", 2, 6),
        )
    if method == "shared":
        return project.Basis().compile(x, y, (0, 0, 0, x))[1]
    require(method in ("signed", "binary"), "unknown recoding")
    return group(
        (src, s, k)
        for src, c in enumerate((x, y))
        for s, k in project.circuits.digits(c, method == "signed")
    )


def exact(ops):
    """Coefficient-vector oracle in the residue ring. Check indices and liveness."""
    co = [(1, 0), (0, 1)]
    used = set()
    for op, a, b in ops:
        require(type(a) is type(b) is int and 0 <= a < len(co), "node binding")
        used.add(a)
        if op in ("+", "-"):
            require(0 <= b < len(co), "node input")
            used.add(b)
            co.append(
                tuple(
                    (u + v if op == "+" else u - v) % 256
                    for u, v in zip(co[a], co[b], strict=True)
                )
            )
        else:
            require(
                (op == "*" and 0 < b < 256) or (op == "<<" and 0 < b < 8),
                "shift or multiply",
            )
            co.append(tuple((v * (b if op == "*" else 1 << b)) % 256 for v in co[a]))
    require(used == set(range(len(co) - 1)), "dead graph")
    return co[-1]


class Program(project.ORIGINAL):
    def __init__(self, x, y, ops):
        self.x, self.y, self.ops = x, y, tuple(tuple(v) for v in ops)
        require(exact(self.ops) == (x, y), "wrong coefficient pair")
        self.adders = sum(op in ("+", "-") for op, _, _ in self.ops)


def features(ops):
    # Structural zero uses -1. Ignore reconvergence and constant cancellation.
    # Half adders have XOR depth two and carry depth one. A full adder
    # uses p=x xor y, g=x and y, p xor c, g or (p and c).
    words = [(0,) * 8, (0,) * 8]
    depths = [0, 0]
    terms = [1, 1]
    uses = [0] * (2 + len(ops))
    plus = minus = work = active = dropped = span = 0
    for op, a, b in ops:
        uses[a] += 1
        if op == "<<":
            dropped += sum(v >= 0 for v in words[a][8 - b :])
            words.append((-1,) * b + words[a][: 8 - b])
            depths.append(depths[a])
            terms.append(terms[a])
            continue
        require(op in ("+", "-"), "no multiplier in search")
        uses[b] += 1
        plus += op == "+"
        minus += op == "-"
        carry = -1
        start = False
        contiguous = 0
        out = []
        for x, y in zip(words[a], words[b], strict=True):
            if op == "-":
                if y < 0 and not start:
                    out.append(x)
                    continue
                if not start:
                    start = True
                    carry = 0
                y = y + 1 if y >= 0 else 0
            c = carry
            if x >= 0 and y >= 0 and c >= 0:
                propagate = max(x, y) + 2
                value = max(propagate, c) + 2
                carry = max(propagate, c) + 2
                work += 5
            else:
                count = int(x >= 0) + int(y >= 0) + int(c >= 0)
                latest = max(x, y, c)
                if count == 2:
                    value, carry = latest + 2, latest + 1
                    work += 2
                else:
                    value, carry = latest, -1
            contiguous = contiguous + 1 if carry >= 0 else 0
            span = max(span, contiguous)
            active += carry >= 0
            out.append(value)
        words.append(tuple(out))
        depths.append(max(depths[a], depths[b]) + 1)
        terms.append(terms[a] + terms[b])
    return (
        max(words[-1]),
        depths[-1],
        active,
        plus + minus,
        minus,
        work,
        sum(max(z - 1, 0) for z in uses[2:]),
        dropped,
        sum(max(0, b) for b in words[-1]),
        span,
        max(terms),
    )


def analytic(f):
    return f[:4]


def delta(a, b):
    return tuple(
        math.log((x + (i > 0)) / (y + (i > 0)))
        for i, (x, y) in enumerate(zip(a, b, strict=True))
    )


def fit():
    require(hashfile(TRAINING) == FIT_DATA, "changed training table")
    with TRAINING.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    grouped = {}
    for r in rows:
        if r["task_status"] == "qualified_model" and r["method"] in TRAIN_METHODS:
            k, m = r["task"], r["method"]
            x, y = project.TASKS[k]
            g = project.Graph(x, y, m)
            require(
                sha(g.render().encode()) == r["rtl"]
                and r["fully_qualified"] == "1"
                and max(int(r[v + "_tt"]) for v in ("left", "right"))
                == int(r["target_fs"]),
                "invalid earlier source or placement",
            )
            require(m not in grouped.setdefault(k, {}), "duplicate")
            grouped[k][m] = (features(g.ops), int(r["target_fs"]))
    require(
        len(grouped) == 50 and set(grouped) == set(project.TASKS) - {"k27x31"},
        "fit scope",
    )
    design = []
    for k, items in sorted(grouped.items()):
        f, t = items["signed"]
        for method in TRAIN_METHODS[1:]:
            ff, tt = items[method]
            dx = delta(ff, f)
            design.append((dx, math.log(tt / t) - dx[0]))
    require(len(design) == 150, "missing contrast")
    rms = [
        math.sqrt(math.fsum(r[j] ** 2 for r, _ in design) / len(design))
        for j in range(len(FEATURES))
    ]
    ix = [j for j, s in enumerate(rms) if s > 0]
    z = [tuple(row[j] / rms[j] for j in ix) for row, _ in design]
    cols = list(zip(*z, strict=True))
    bounds = [[min(q), max(q)] for q in cols]
    target = [y for _, y in design]
    dot = lambda a, b: math.fsum(x * y for x, y in zip(a, b, strict=True))
    A = [
        [dot(a, b) + 4 * (i == j) for j, b in enumerate(cols)] + [dot(a, target)]
        for i, a in enumerate(cols)
    ]
    n = len(A)
    for j in range(n):
        # Positive definite normal matrix after the fixed quadratic penalty.
        pivot = A[j][j]
        require(pivot > 0, "indefinite ridge system")
        A[j] = [x / pivot for x in A[j]]
        for i in range(n):
            if i != j:
                A[i] = [a - A[i][j] * b for a, b in zip(A[i], A[j], strict=True)]
    beta = [r[-1] for r in A]
    errors = [dot(v, beta) - truth for v, truth in zip(z, target, strict=True)]
    require(
        max(abs(dot(a, errors) + 4 * b) for a, b in zip(cols, beta, strict=True))
        < 1e-9,
        "ridge equations",
    )
    return {
        "rows": len(design),
        "training": FIT_DATA,
        "excluded": "k27x31",
        "weights": {
            FEATURES[j]: [
                j,
                round(rms[j], 12),
                round(beta[i], 12),
                *[round(x, 12) for x in bounds[i]],
            ]
            for i, j in enumerate(ix)
        },
    }


def forecast(feature, reference, model):
    ratios = delta(feature, reference)
    terms = [ratios[0]]
    clipped = []
    for name, (j, rms, b, low, high) in model["weights"].items():
        x = ratios[j] / rms
        if x < low - 1e-9 or x > high + 1e-9:
            clipped.append(name)
        terms.append(b * min(high, max(low, x)))
    return round(math.fsum(terms) * 1e6), clipped


def menu(x, y):
    for m in SUPPORT:
        yield m, code(x, y, m), None
    for p in PARAMS:
        costs, ops = project.Basis().compile(x, y, p)
        yield list(p), ops, costs


def select(x, y, model):
    ref = features(code(x, y, "signed"))
    winners = {}
    ranking = hashlib.sha256()
    for i, (key, ops, costs) in enumerate(menu(x, y)):
        require(exact(ops) == (x, y), "generated coefficients")
        f = features(ops)
        z, clips = forecast(f, ref, model)
        ranking.update(f"{i} {f} {z}\n".encode())
        entry = {
            "parameter": key,
            "features": list(f),
            "estimate": z,
            "clipped": clips,
            "ordinal": i,
        }
        orders = {"analytic": (*analytic(f), i), "learned": (z, *analytic(f), i)}
        if costs:
            orders["joint"] = costs
        for name, score in orders.items():
            if name not in winners or score < winners[name][0]:
                winners[name] = score, entry
    best = {k: v[1] for k, v in winners.items()}
    require(best["learned"]["estimate"] <= 0, "Signed was available at zero")
    return {
        "choice": best,
        "digest": ranking.hexdigest(),
        "gap": best["analytic"]["estimate"] - best["learned"]["estimate"],
    }


def source(x, y, p):
    if isinstance(p, str):
        return code(x, y, p)
    require(tuple(p) in PARAMS, "invalid basis parameters")
    return project.Basis().compile(x, y, p)[1]


def frame():
    model = fit()
    rows = {k: select(*FRAME[k], model) for k in order()}
    ordinary = order()[:24]
    stress = sorted(set(FRAME) - set(ordinary), key=lambda k: (-rows[k]["gap"], k))[:8]
    return {
        "prior": PRIOR,
        "schema": "sv-compiler-1",
        "model": model,
        "features": list(FEATURES),
        "eligibility": rows,
        "sample": ordinary,
        "stress": stress,
        "physical": False,
        "evidence": "before_mapping",
        "approved": False,
    }


def tasks(data):
    return {k: FRAME[k] for k in data["sample"] + data["stress"]}


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--create", action="store_true")
    a = p.parse_args()
    out = frame()
    table = RESULT / "frame.json"
    if a.create and not table.exists():
        RESULT.mkdir(exist_ok=True)
        with table.open("xb") as f:
            f.write(encoded(out))
    require(table.read_bytes() == encoded(out), "compiler forecast changed")
    print(hashfile(table), out["sample"], out["stress"])
