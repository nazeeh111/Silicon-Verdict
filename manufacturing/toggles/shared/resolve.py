"""Check shared-error witnesses directly on the two unreduced networks."""

import argparse
import gzip
import json
from collections import defaultdict
from fractions import Fraction as Q

from ..shift.recount import SIDES, require, sha
from . import decision as d
from . import edges as e
from .edges import HERE

BILLION = 10**9


def expand(model):
    keys = sorted(model["sources"])
    p = len(keys)
    g = model["diagonal"]
    remaining = [model["sources"][k][0] for k in keys] + g[:]
    weights = {}

    def add(i, j, w):
        require(
            0 <= i < j < len(remaining)
            and (i, j) not in weights
            and type(w) is int
            and w > 0,
            "repeated edge",
        )
        weights[i, j] = w
        remaining[i] -= w
        remaining[j] -= w

    for i, j, w in model["direct"]:
        add(i, j, w)
    for i, j, w in model["mutual"]:
        add(i + p, j + p, w)
    for i, k in enumerate(keys):
        for j, w in model["sources"][k][1]:
            add(i, j + p, w)
    require(min(remaining) >= 0, "negative shunt")
    for i, c in enumerate(remaining):
        if c:
            weights[-1, i] = c
    return weights


def solve(matrix):
    """Fraction-free elimination and substitution for an anchored network."""
    n = len(matrix)
    check = [row[:] for row in matrix]
    prev = 1
    for k, row in enumerate(matrix):
        pivot = row[k]
        require(pivot > 0, "network is not anchored")
        for line in matrix[k + 1 :]:
            for j in range(k + 1, n + 1):
                line[j], rem = divmod(pivot * line[j] - line[k] * row[j], prev)
                require(rem == 0, "fraction-free elimination failed")
            line[k] = 0
        prev = pivot
    value = [Q(0)] * n
    for k in reversed(range(n)):
        row = matrix[k]
        value[k] = Q(row[n] - sum(row[j] * value[j] for j in range(k + 1, n)), row[k])
    for row in check:
        require(sum(row[i] * value[i] for i in range(n)) == row[n], "charge balance")
    return value


def energy(weights, x, den=1):
    """Return exact nominal contributions, with a common integer denominator."""
    p = len(x)
    adj = defaultdict(dict)
    for (u, v), c in weights.items():
        require(type(c) is int and c > 0, "invalid perturbed branch")
        if u >= p:
            adj[u][v] = c
        if v >= p:
            adj[v][u] = c
    free = set(adj)
    values = {-1: 0, **dict(enumerate(x))}
    while free:
        stack = [free.pop()]
        ids = []
        while stack:
            node = stack.pop()
            ids.append(node)
            for k in adj[node].keys() & free:
                free.remove(k)
                stack.append(k)
        rows = []
        for k in ids:
            diag = sum(adj[k].values())
            row = [diag if j == k else -adj[k].get(j, 0) for j in ids]
            rhs = sum(c * values[j] for j, c in adj[k].items() if j < p)
            rows.append([*row, rhs])
        values.update(zip(ids, solve(rows), strict=True))
    return {
        key: Q(c, den) * (values[key[0]] - values[key[1]]) ** 2
        for key, c in weights.items()
    }


def label(q):
    return int(q > 0) - int(q < 0)


def record(q):
    # Compact fingerprint even when a reduced numerator has thousands of digits.
    def encode(n):
        buf = n.to_bytes(n.bit_length() // 8 + 1, "little", signed=True)
        return len(buf).to_bytes(4, "little") + buf

    v = Q(q, BILLION)
    return {
        "fF": format(float(v), ".14g"),
        "exact_sha256": sha(encode(v.numerator) + encode(v.denominator)),
    }


def recompute(weights, x, row, p, expected):
    require(0 < p < BILLION, "test radius")
    before = [energy(c, x) for c in weights]
    scores = [sum(g.values(), Q(0)) for g in before]
    original = scores[0] - scores[1]
    win = int(original > 0)
    other = 1 - win
    require(
        row[0] <= original * e.UNIT <= row[1] and original != 0,
        "different nominal answer",
    )
    keys = sorted(weights[0].keys() | weights[1].keys())
    gradient = {k: before[other].get(k, 0) - before[win].get(k, 0) for k in keys}
    support = sum(map(abs, gradient.values()), Q(0))
    require(row[2] <= support * e.UNIT <= row[3], "different support")
    moves = {k: -label(v) for k, v in gradient.items()}
    radius = Q(p, BILLION)
    new = []
    residuals = []
    for i, edges in enumerate(weights):
        trial = {key: c * (BILLION + p * moves[key]) for key, c in edges.items()}
        after = sum(energy(trial, x, BILLION).values(), Q(0))
        new.append(after)
        limit = Q(row[5 + 2 * i], e.UNIT) * radius**2 / (1 - radius)
        linear = scores[i] + radius * sum(v * moves[k] for k, v in before[i].items())
        require(0 <= linear - after <= limit, "unbounded loss from relaxation")
        residuals.append(linear - after)
    diff = new[other] - new[win]
    require(
        diff == abs(original) - radius * support + residuals[win] - residuals[other],
        "identity mismatch",
    )
    lower, upper = d.bounds(row, p)
    scaled = diff * e.UNIT * BILLION * (BILLION - p)
    require(lower <= scaled <= upper, "direct answer outside response")
    if expected == "reversible":
        require(upper < 0 and diff < 0, "failed adversarial witness")
    if expected == "stable":
        require(diff > 0, "false guarantee")
    return {
        "nominal_winner": SIDES[win],
        "perturbed_winner": SIDES[new.index(min(new))] if diff else "tie",
        "radius_ppb": p,
        "nominal_margin": record(abs(original)),
        "signed_margin": record(diff),
        "support": record(support),
        "corrections": [record(q) for q in residuals],
        "direction_counts": [sum(t == s for t in moves.values()) for s in (-1, 0, 1)],
        "direction_sha256": sha(bytes(moves[k] + 1 for k in keys)),
    }


def evaluate(mode, simulate, keep):
    root = e.SHIFT / mode
    witness = json.loads((root / "witness.json").read_bytes())
    projected = gzip.decompress((root / "projected.json.gz").read_bytes())
    require(witness["projected"] == sha(projected), "network identity")
    graphs = json.loads(projected)["cases"]
    paths = HERE / (mode + "-direct.json")
    raw = gzip.decompress((HERE / (mode + "-bounds.bin.gz")).read_bytes())
    report = json.loads((HERE / (mode + "-report.json")).read_bytes())
    require(
        sha(raw) == report["source"]
        and report["revision"] == e.REV
        and report["plan"] == e.PLAN,
        "study identity",
    )
    cases = report["examples"]
    require(
        "lowest_independent" in cases
        and any(k.startswith("stable") for k in cases)
        and ("reversible" in cases) == report["forecasts"]["some_reversal_at_percent"],
        "incomplete direct requests",
    )
    words = sorted({w for w, _ in cases.values()})
    n = len(graphs["west"]["model"]["sources"])
    needed = [i for i in words if str(i) not in witness["traces"]]
    traces = {str(k): witness["traces"][str(k)] for k in words if k not in needed}
    if simulate:
        from ..shift.witness import capture

        observed = capture(mode, words)
        require(
            all(observed[k] == v for k, v in traces.items()), "different pin states"
        )
        traces = observed
    elif needed:
        require(not keep, "capture the unrecorded inputs")
        old = json.loads(paths.read_bytes())["traces"]
        traces.update({str(k): old[str(k)] for k in needed})
    print(mode, "recomputing", cases, flush=True)
    weights = [expand(graphs[k]["model"]) for k in SIDES]
    samples = {}
    for name, (word, p) in cases.items():
        a, b = traces[str(word)]
        require(
            len(a) == len(b) == n and not set(a + b) - {"0", "1"}, "incomplete witness"
        )
        x = [int(v) - int(u) for u, v in zip(a, b, strict=True)]
        row = e.OUT.unpack_from(raw, word * e.OUT.size)
        tag = "stable" if name.startswith("stable") else name
        outcome = recompute(weights, x, row, p, tag)
        samples[name] = {"word": word, **outcome}
        print(
            name,
            word,
            p,
            outcome["nominal_margin"]["fF"],
            outcome["signed_margin"]["fF"],
            flush=True,
        )
    data = {
        "assignment": mode,
        "plan": e.PLAN,
        "record": report["source"],
        "traces": traces,
        "measurements": 0,
        "approved": False,
        "decision": "HOLD",
        "controls": samples,
    }
    if keep:
        with paths.open("x") as stream:
            stream.write(json.dumps(data, sort_keys=True, indent=2) + "\n")
    require(data == json.loads(paths.read_bytes()), "changed witness")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=e.MODES)
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--simulate", action="store_true")
    opt = parser.parse_args()
    evaluate(opt.mode, opt.simulate, opt.record)
