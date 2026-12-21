"""Independent certificate checker. Requires only this file and results.json."""

import json
from collections import Counter
from fractions import Fraction
from itertools import product
from math import prod
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = ("original", "swapped", "alternating", "independent", "coupled")
TOP = 2**32 - 1
PLAN = "a0e2f93927bae993c7deceda81af60ac98425a8afee2c117bdaf925e917b52e8"
REVISION = "8b7f3949e9c100c98ee0ffe7962c3014c193e83a"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def original(f, k):
    a = (0, 0x35AC9E71, 0xCFFA9669)[f]
    q = 0
    for j in range(32):
        swap = j < k or (j > k and (f == 2 or (f == 1 and j % 2 == 1)))
        q |= (((a >> j) & 1) ^ int(swap)) << j
    return a, q


def options(q, x):
    """Generate possible right words by traversing the submasks."""
    m = x
    while True:
        yield q ^ m
        if m == 0:
            break
        m = (m - 1) & x


def bytes_of(v):
    return v.to_bytes(4, "little")


def distances(right, targets):
    return [
        min((b ^ out).bit_count() for out in choices)
        for b, choices in zip(
            bytes_of(right),
            zip(*(bytes_of(t) for t in targets), strict=True),
            strict=True,
        )
    ]


def distribution(q, x, ys):
    """Convolve distributions of minima, independently of the product of tails."""
    counts = Counter({8: 1})
    best = []
    for j, b in enumerate(bytes_of(q)):
        toggles = bytes_of(x)[j]
        scores = {}
        for r in options(b, toggles):
            scores[toggles ^ r] = min((r ^ bytes_of(y)[j]).bit_count() for y in ys)
        highest = max(scores.values())
        best.append({a for a, v in scores.items() if v == highest})
        combined = Counter()
        for (u, n), (v, m) in product(counts.items(), Counter(scores.values()).items()):
            combined[min(u, v)] += n * m
        counts = combined
    require(sum(counts.values()) == 2 ** x.bit_count(), "mass")
    if x.bit_count() <= 12:
        direct = Counter(min(distances(y, ys)) for y in options(q, x))
        require(counts == direct, "exhaustive histogram")
    return [counts[k] for k in range(5)], best


def audit(report):
    require(
        report["approved"] is report["physical"] is False
        and report["decision"] == "HOLD"
        and report["plan"] == PLAN
        and report["registration"] == REVISION
        and report["schema"] == "sv-carrytile-preload-1",
        "identity",
    )
    rows = report["rows"]
    require(len(rows) == 99, "panel")
    optimal = []
    small = 0
    checked = 0
    mean = [Fraction(0) for _ in range(5)]
    for i, row in enumerate(rows):
        f, k = divmod(i, 33)
        a, q = original(f, k)
        x = a ^ q
        ys = ((a + q) % 2**32, (a + q + 1) % 2**32, 0, TOP)
        require(
            [row["family"], row["ones"]] == [f, k] and row["outcomes"] == list(ys),
            "wrong stimulus",
        )
        counts, best = distribution(q, x, ys)
        require(
            counts == row["exchanges_by_score"]
            and [len(b) for b in best] == row["optimal_byte_choices"],
            "multiplicities",
        )
        optimal.append(best)
        mean = [
            v + Fraction(n, sum(counts) * 99) for v, n in zip(mean, counts, strict=True)
        ]
        if x.bit_count() <= 12:
            small += 1
            checked += sum(counts)
    joint = [a & b for a, b in zip(optimal[31], optimal[32], strict=True)]
    require(
        all(joint) and [len(b) for b in joint] == report["common_left_choices"],
        "common assignment",
    )
    populations = {k: [] for k in NAMES}
    hidden = {k: [] for k in NAMES}
    missed = {k: [] for k in NAMES}
    for i, row in enumerate(rows):
        f, k = divmod(i, 33)
        a, q = original(f, k)
        v = row["outcomes"]
        require(set(row["policies"]) == set(NAMES), "comparator set")
        for name, info in row["policies"].items():
            x, y = info["a"], info["q"]
            require(
                type(x) is type(y) is int
                and 0 <= x <= TOP
                and 0 <= y <= TOP
                and x ^ y == a ^ q
                and x & y == a & q
                and x + y == a + q,
                "not a legal exchange",
            )
            if name in ("independent", "coupled"):
                allowed = joint if name == "coupled" and i in (31, 32) else optimal[i]
                require(list(bytes_of(x)) == [min(c) for c in allowed], "choice or tie")
            else:
                m = {"original": 0, "swapped": TOP, "alternating": 0xAAAAAAAA}[name]
                require(x == (a & ~m) | (q & m), "baseline")
            profile = distances(y, v)
            require(
                profile == info["byte_minimum"] and min(profile) == info["score"],
                "objective",
            )
            populations[name].append(min(profile))
            for j, out in enumerate(v):
                if out == y:
                    hidden[name].append([f, k, j])
                missed[name].append(
                    sum(b == c for b, c in zip(bytes_of(out), bytes_of(y), strict=True))
                )
    for name, values in populations.items():
        signs = [a - b for a, b in zip(populations["coupled"], values, strict=True)]
        comp = {
            "pairs_by_score": [values.count(k) for k in range(5)],
            "settings_with_unchanged_word": 2 * len(hidden[name]),
            "settings_with_an_unchanged_byte": 2 * sum(bool(k) for k in missed[name]),
            "unchanged_byte_count": 2 * sum(missed[name]),
            "word_matches_before_doubling": hidden[name],
            "coupled_vs_policy": {
                "improved": sum(s > 0 for s in signs),
                "tied": signs.count(0),
                "worse": sum(s < 0 for s in signs),
            },
        }
        require(comp == report["summary"]["policies"][name], "summary for " + name)
    require(
        report["summary"]["mean_within_pair_probability_by_score"]
        == list(map(str, mean))
        and report["summary"]["pairs"] == 99
        and report["summary"]["settings"] == 792
        and report["summary"]["byte_checks_per_lane"] == 3168,
        "normalization",
    )
    # A distinct, post-search lower bound on unavoidable whole-word aliases.
    # A hidden output is forced only if every legal Q appears among the four words.
    minimum = 0
    for i, row in enumerate(rows):
        f, k = divmod(i, 33)
        a, q = original(f, k)
        outputs = Counter(row["outcomes"])
        if len(outputs) >= 1 << (a ^ q).bit_count():
            minimum += 2 * min(outputs[r] for r in options(q, a ^ q))
    return {
        "complete_enumerations": small,
        "assignments_enumerated": checked,
        "states_in_histograms": sum(sum(r["exchanges_by_score"]) for r in rows),
        "joint_optima": prod(len(b) for b in joint),
        "word_lower_bound": minimum,
    }


if __name__ == "__main__":
    print(audit(json.loads((HERE / "results.json").read_bytes())))
