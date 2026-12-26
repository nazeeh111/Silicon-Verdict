"""Check Boolean programs with scalar arithmetic independent of the model runtime."""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCK = HERE / "upstream" / "release.json"
RELEASE = json.loads(LOCK.read_text())
MODES = {"sparse": "", "dense": "off", "shift": "shuffle", "contract": None}
CONTROLS = ("direct", "generate", "majority", "split")
SIZES = {
    "active": 1287121,
    "per_expert": 822400,
    "shared": 464721,
    "total": 1000503121,
    "trainable": 1216 * 822400,
    "experts": 1216,
}
EXPERTS = frozenset(map(str, range(1216)))
SETTINGS = {"beam": 12, "seed": 829, "extra": 1, "bonus": 0.55, "policy": 1}
BUILD = HERE.parents[1] / "build" / "sparse"


def need(test, detail):
    if not test:
        raise ValueError(detail)


def sha(path):
    """Digest a stored file or its exact, already loaded binary contents."""
    if isinstance(path, bytes):
        return hashlib.sha256(path).hexdigest()
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def canonical(obj):
    return (
        json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
    ).encode()


def exact(value, bound):
    return type(value) is int and 0 <= value < bound


def bits(p, mask, row):
    """Consume low bits first, multiplying disjoint pairs before applying phase."""
    value = 0
    for term in range(3):
        part = (row & 3) == 3 if term < p else (row & 1)
        row >>= 1 + (term < p)
        value += part ^ ((mask >> term) & 1)
    return value


def evaluate(gates, roots, n, row):
    live = [(row >> index) & 1 for index in range(n)]
    # Enumerating truth tables makes the signed AND convention explicit.
    for a, b, kind in gates:
        index = 2 * live[a] + live[b]
        live.append(((8, 2, 4, 1, 6)[kind] >> index) & 1)
    total = 0
    for weight, code in zip((1, 2), roots, strict=True):
        bit = live[code // 2] if code >= 0 else 0
        total += weight * (bit ^ (code & 1))
    return total


def check_program(p, mask, sol):
    need(exact(p, 4) and exact(mask, 8), "task")
    need(type(sol) is dict and set(sol) == {"gates", "roots", "charge"}, "program keys")
    gates, roots = sol["gates"], sol["roots"]
    need(type(gates) is list and len(gates) <= 7 + p, "gate bound")
    n = 3 + p
    charge = 0
    for j, g in enumerate(gates):
        need(type(g) is list and len(g) == 3, "gate record")
        a, b, k = g
        need(exact(b, n + j) and exact(a, b) and exact(k, 5), "operand order")
        charge += 17 if k == 4 else 10
    need(
        type(roots) is list
        and len(roots) == 2
        and all(type(c) is int and -2 <= c < 2 * (n + len(gates)) for c in roots),
        "root range",
    )
    need(type(sol["charge"]) is int and charge == sol["charge"], "charge mismatch")
    for row in range(1 << n):
        need(
            evaluate(gates, roots, n, row) == bits(p, mask, row),
            f"arithmetic mismatch {p=} {mask=} {row=}",
        )
    return charge


def audit(record):
    """No network, PyTorch, upstream implementation or tensor files required."""
    need(
        type(record) is dict
        and set(record) == {"schema", "pinned", "sizes", "search", "groups"},
        "schema",
    )
    need(
        record["schema"] == "sv-sparse-1" and record["pinned"] == sha(LOCK),
        "model identity",
    )
    need(
        canonical(record["sizes"]) == canonical(SIZES)
        and canonical(record["search"]) == canonical(SETTINGS),
        "search settings",
    )
    groups = record["groups"]
    need(type(groups) is list and len(groups) == 16, "incomplete study")
    out = {}
    for (p, method), group in zip(
        ((p, m) for p in range(4) for m in MODES), groups, strict=True
    ):
        need(
            set(group) == {"p", "method", "visits", "cases"}
            and group["method"] == method
            and exact(group["p"], 4)
            and group["p"] == p,
            "group order",
        )
        visits = group["visits"]
        need(
            type(visits) is dict
            and all(
                k in EXPERTS and type(v) is int and v > 0 for k, v in visits.items()
            ),
            "expert ID or count",
        )
        cases = group["cases"]
        need(type(cases) is list and len(cases) == 8, "missing task")
        decisions = 0
        for mask, case in enumerate(cases):
            need(
                set(case) == {"mask", "calls", "programs"}
                and exact(case["mask"], 8)
                and case["mask"] == mask,
                "phase order",
            )
            calls = case["calls"]
            need(exact(calls, 1 + 12 * (7 + p)) and calls > 0, "decision count")
            decisions += calls
            solutions = case["programs"]
            need(
                type(solutions) is list
                and len(set(map(canonical, solutions))) == len(solutions),
                "duplicate program",
            )
            charges = [check_program(p, mask, sol) for sol in solutions]
            need(charges == sorted(charges), "program order")
            out[p, mask, method] = solutions[0] if solutions else None
        need(
            sum(visits.values()) == (decisions if method in ("sparse", "shift") else 0),
            "expert visit count",
        )
    return out
