"""Verify one-percent decisions with integers and approximate trial voltages.

No project imports. Reads projected networks, the original status arrays,
byte-bench traces and one-percent witnesses. Never uses the saved lower bound
as evidence of robustness. Unfinished linear solves widen every certificate.
"""

import argparse
import gzip
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = 10**18  # signed changes in integer voltage units
SCORE = 10**13  # stored interval endpoints per fF
UNIT = 10**9 * S * S  # integer score per fF before denominator of error
PINS = {
    "mixed": (
        "0f9a2c0822d089168bd7f81da849a17a263896114212bbb7e2060a7c5a7f51e7",
        "d316c17913f286f4b329c21559a4894196865c97f36e9885ec66988c1423ffdd",
        "59dedf8d3cc0ede30bb45200efe31d97b97f99cc4856a3b00fc293f394df8f57",
    ),
    "swapped": (
        "4272d80df137b6bd271195cf33b0c6742ee47026a32df4ce667f74a3d27735d3",
        "f13143965179a381b5d04e89b5bf6bdcd71afd86ccc52bbfa03e308ac10904e6",
        "570b9b532baf913dfdfe0f4b4beb8f745e01690e81d15d9dc54e4bd2dc4c8ff3",
    ),
}
RESULTS = {
    "mixed": "3c2910421be78ef547b3ff4f1e1395fa48480c81f0346fbb92c4f2f80f5d5227",
    "swapped": "98ac1c2c0c9832a0dc519744e26887c145165bcead0ae9828509d668eef134c0",
}
NAMES = ("west", "east")


def must(ok, why):
    if not ok:
        raise ValueError(why)


def sha(raw):
    return sha256(raw).hexdigest()


def quotient(a, b):
    must(b > 0, "nonpositive divisor")
    return -((-a) // b)


def unpack(doc):
    ports = sorted(doc["sources"])
    n = len(ports)
    incident = [doc["sources"][k][0] for k in ports] + doc["diagonal"][:]
    weights = {}

    def edge(i, j, c):
        must(
            0 <= i < j < len(incident)
            and type(c) is int
            and c > 0
            and (i, j) not in weights,
            "bad capacitor",
        )
        weights[i, j] = c
        incident[i] -= c
        incident[j] -= c

    for i, j, c in doc["direct"]:
        edge(i, j, c)
    for i, tag in enumerate(ports):
        for j, c in doc["sources"][tag][1]:
            edge(i, n + j, c)
    for i, j, c in doc["mutual"]:
        edge(n + i, n + j, c)
    for j, c in enumerate(incident):
        must(c >= 0, "negative fixed shunt")
        if c:
            weights[-1, j] = c
    return weights


def keep(a, b):
    # Take the transitive closure from every differing free-node edge.
    must(
        a["floating"] == b["floating"] and a["sources"].keys() == b["sources"].keys(),
        "mismatched endpoints",
    )
    n = len(a["sources"])
    left, right = map(unpack, (a, b))
    keys = left.keys() | right.keys()
    changed = {k for k in keys if left.get(k) != right.get(k)}
    free = {i for k in changed for i in k if i >= n}
    adjacency = [(i, j) for i, j in keys if i >= n]
    while True:
        count = len(free)
        for i, j in adjacency:
            if i in free or j in free:
                free.update([i, j])
        if count == len(free):
            break
    selected = sorted(changed | {(i, j) for i, j in keys if j in free})
    weights = [[net.get(k, 0) for k in selected] for net in (left, right)]
    return n, sorted(free), selected, weights


def trial(x, free, keys, w, steps):
    """Inexact successive substitution. The residual accounts for all error."""
    n = len(x)
    anchor = dict.fromkeys(free, 0)
    neighbors = {i: [] for i in free}
    rhs = dict.fromkeys(free, 0)
    values = {
        -1: 0,
        **{i: j * S for i, j in enumerate(x)},
        **dict.fromkeys(free, 0),
    }
    for (i, j), z in zip(keys, w, strict=True):
        if j < n:
            continue
        if i < n:
            anchor[j] += z
            rhs[j] += z * values[i]
        else:
            neighbors[i].append((j, z))
            neighbors[j].append((i, z))
    must(all(v > 0 for v in anchor.values()), "unanchored component")
    diag = {k: anchor[k] + sum(z for _, z in row) for k, row in neighbors.items()}
    for _ in range(steps):
        same = True
        for k in free:
            v = (rhs[k] + sum(z * values[i] for i, z in neighbors[k])) // diag[k]
            if values[k] != v:
                same = False
                values[k] = v
        if same:
            break
    residual = {
        k: diag[k] * values[k] - sum(z * values[i] for i, z in neighbors[k]) - rhs[k]
        for k in free
    }
    drop = [values[i] - values[j] for i, j in keys]
    total = sum(c * d * d for c, d in zip(w, drop, strict=True))
    error = sum(quotient(t * t, anchor[i]) for i, t in residual.items())
    return total, total - error, drop, residual, anchor, neighbors


def verify_drop(x, graph, loser, pattern, steps=100):
    n, free, keys, v = graph
    must(len(x) == n and all(i in {-1, 0, 1} for i in x), "drive")
    must(
        len(keys) == len(pattern) and set(pattern) <= set("0+-"),
        "infeasible sign pattern",
    )
    a, b = v[loser], v[1 - loser]
    hi, lo, za, ra, ground, adj = trial(x, free, keys, a, steps)
    hi2, lo2, zb, rb, _, _ = trial(x, free, keys, b, steps)
    # The displacement forcing includes the nonzero nominal residual.
    forcing = {k: 100 * abs(ra[k]) for k in free}
    for (i, j), c, z in zip(keys, a, za, strict=True):
        if j >= n:
            forcing[j] += c * abs(z)
        if i >= n:
            forcing[i] += c * abs(z)
    start = max((quotient(forcing[k], 99 * ground[k]) for k in free), default=0)
    cap = dict.fromkeys(free, start)
    for _ in range(8):
        cap = {
            k: min(
                cap[k],
                quotient(
                    forcing[k] + 101 * sum(w * cap[i] for i, w in adj[k]),
                    99 * (ground[k] + sum(w for _, w in adj[k])),
                ),
            )
            for k in free
        }
    lower = 100 * (hi - hi2) - 200 * sum(abs(ra[k] - rb[k]) * cap[k] for k in free)
    for (i, j), c, d, p, q in zip(keys, a, b, za, zb, strict=True):
        D = cap.get(i, 0) + cap.get(j, 0)
        # Relax all three terms independently and discard positive curvature.
        lower -= (
            abs(c * p * p - d * q * q)
            + 2 * abs(c * p - d * q) * D
            + 101 * max(d - c, 0) * D * D
        )

    def shifted(t):
        return [
            w * {"-": 99, "0": 100, "+": 101}[s]
            for w, s in zip(t, pattern, strict=True)
        ]

    h, l, *_ = trial(x, free, keys, shifted(a), steps)
    h2, l2, *_ = trial(x, free, keys, shifted(b), steps)
    must(lower <= h - l2, "contradictory interval")
    return (lo - hi2, hi - lo2), lower, (l - h2, h - l2)


def overlaps(box, stored, scale):
    l, h = stored
    return (
        0 <= h - l <= 1
        and box[0] * SCORE <= h * UNIT * scale
        and box[1] * SCORE >= l * UNIT * scale
    )


def read(mode):
    root = HERE.parent / "shift" / mode
    net = gzip.decompress((root / "projected.json.gz").read_bytes())
    codes = gzip.decompress((HERE / (mode + "-status.bin.gz")).read_bytes())
    pin = (HERE / (mode + "-signals.json")).read_bytes()
    must(
        tuple(map(sha, (net, codes, pin))) == PINS[mode], "changed projection or input"
    )
    graphs = json.loads(net)["cases"]
    graph = keep(*(graphs[k]["model"] for k in NAMES))
    witness = json.loads(pin)
    words = [i for i in range(65536) if codes[8 * i + 7] == 0]
    must(
        words == witness["order"]
        and len(codes) == 524288
        and not witness["physical"]
        and not witness["approved"],
        "eligibility",
    )
    return graph, witness["signals"], words


def audit(mode):
    graph, pins, words = read(mode)
    raw = (HERE / (mode + "-refined.json")).read_bytes()
    must(sha(raw) == RESULTS[mode], "different witnesses")
    data = json.loads(raw)
    must(
        data["decision"] == "HOLD"
        and data["approved"] is False
        and data["measurements"] == 0
        and data["assignment"] == mode
        and data["ppb"] == 10**7
        and data["units_per_fF"] == SCORE
        and data["projection"] == PINS[mode][0]
        and data["signals"] == PINS[mode][2],
        "scope",
    )
    must(
        data["key_sha256"] == sha(json.dumps(graph[2], separators=(",", ":")).encode()),
        "edge ordering",
    )
    must(set(data["cases"]) == set(map(str, words)) == set(pins), "subset")
    labels = Counter()
    for word in words:
        before, after = pins[str(word)]
        drive = [int(j) - int(i) for i, j in zip(before, after, strict=True)]
        case = data["cases"][str(word)]
        side = NAMES.index(case["nominal_loser"])
        nominal, lower, valid = verify_drop(drive, graph, side, case["perturbation"])
        must(
            nominal[0] > 0 and overlaps(nominal, case["bands"]["nominal"], 1),
            "nominal margin",
        )
        must(overlaps(valid, case["bands"]["feasible"], 100), "feasible solution")
        tag = "stable" if lower > 0 else "reversible" if valid[1] < 0 else "open"
        print(
            mode,
            word,
            tag,
            lower * SCORE // (100 * UNIT),
            quotient(valid[1] * SCORE, 100 * UNIT),
            flush=True,
        )
        must(tag == case["label"], "uncorroborated outcome " + str(word))
        labels[tag] += 1
    must(
        data["counts"] == {k: labels[k] for k in ("stable", "open", "reversible")},
        "distribution",
    )
    print(mode, len(words), dict(labels), sha(raw), "check passed", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=PINS)
    opt = cli.parse_args()
    for tag in (opt.mode,) if opt.mode else PINS:
        audit(tag)
