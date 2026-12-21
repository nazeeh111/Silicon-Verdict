"""Exact byte-wise optimization of the starting operand under pairwise bit exchange."""

import argparse
import math
from collections import Counter
from fractions import Fraction
from pathlib import Path

from firmware.carrytile import MASK, Trial
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
REVISION = "8b7f3949e9c100c98ee0ffe7962c3014c193e83a"
PLAN = "a0e2f93927bae993c7deceda81af60ac98425a8afee2c117bdaf925e917b52e8"
LOCK = HERE / "results.json"
BASELINES = {"original": 0, "swapped": MASK, "alternating": 0xAAAAAAAA}
POLICIES = (*BASELINES, "independent", "coupled")
PAPER = (31, 32)


def answers(a, q):
    return [(a + q) & MASK, (a + q + 1) & MASK, 0, MASK]


def distances(q, values):
    """One row per complete command, one column per byte."""
    return [
        [(((q ^ value) >> (8 * j)) & 255).bit_count() for j in range(4)]
        for value in values
    ]


def score(q, values):
    return [min(col) for col in zip(*distances(q, values), strict=True)]


def possibilities(a, q, values, j):
    x = ((a ^ q) >> (8 * j)) & 255
    fixed = ((a & q) >> (8 * j)) & 255
    choices = {k: [] for k in range(5)}
    for left in range(256):
        if (left & ~x) != fixed:
            continue
        right = left ^ x
        d = min((right ^ ((value >> (8 * j)) & 255)).bit_count() for value in values)
        choices[d].append(left)
    return choices


def find(a, q):
    banks = [possibilities(a, q, answers(a, q), j) for j in range(4)]
    # Count assignments whose minimum reaches the threshold by a product of tails.
    tails = [
        math.prod(sum(len(b[d]) for d in range(k, 5)) for b in banks) for k in range(6)
    ]
    hist = [tails[k] - tails[k + 1] for k in range(5)]
    require(sum(hist) == 1 << (a ^ q).bit_count() and tails[-1] == 0, "exchange count")
    maxima = [max(k for k, options in b.items() if options) for b in banks]
    return [b[k] for b, k in zip(banks, maxima, strict=True)], hist, maxima


def join(candidates):
    return int.from_bytes(bytes(min(v) for v in candidates), "little")


def row(index, a, q, solved, common):
    choices, hist, maxima = solved
    values = answers(a, q)
    solo = join(choices)
    left = {name: a ^ ((a ^ q) & mask) for name, mask in BASELINES.items()}
    left["independent"] = solo
    left["coupled"] = common if index in PAPER else solo
    policies = {}
    for name, new_a in left.items():
        new_q = new_a ^ a ^ q
        require(
            (a & q) == (new_a & new_q) and a + q == new_a + new_q, "arithmetic changed"
        )
        minima = score(new_q, values)
        require(
            all(x <= y for x, y in zip(minima, maxima, strict=True)), "wrong optimum"
        )
        if name in ("coupled", "independent"):
            require(minima == maxima, "lost a local maximum")
        policies[name] = {
            "a": new_a,
            "q": new_q,
            "byte_minimum": minima,
            "score": min(minima),
        }
    return {
        "family": index // 33,
        "ones": index % 33,
        "outcomes": values,
        "exchanges_by_score": hist,
        "optimal_byte_choices": list(map(len, choices)),
        "policies": policies,
    }


def summarize(rows):
    summary = {}
    for name in POLICIES:
        hist = [0] * 5
        hidden = Counter()
        counts = Counter()
        examples = []
        for r in rows:
            item = r["policies"][name]
            hist[item["score"]] += 1
            distance = distances(item["q"], r["outcomes"])
            for j, values in enumerate(distance):
                # Both starting carries reach each result once over active and held controls.
                hidden["bytes"] += 2 * values.count(0)
                hidden["any_byte"] += 2 * int(0 in values)
                hidden["whole_word"] += 2 * int(not any(values))
                if not any(values):
                    examples.append([r["family"], r["ones"], j])
            change = r["policies"]["coupled"]["score"] - item["score"]
            counts["improved" if change > 0 else "tied" if not change else "worse"] += 1
        summary[name] = {
            "pairs_by_score": hist,
            "settings_with_unchanged_word": hidden["whole_word"],
            "settings_with_an_unchanged_byte": hidden["any_byte"],
            "unchanged_byte_count": hidden["bytes"],
            "word_matches_before_doubling": examples,
            "coupled_vs_policy": {k: counts[k] for k in ("improved", "tied", "worse")},
        }
    fractions = [
        sum(
            Fraction(r["exchanges_by_score"][k], sum(r["exchanges_by_score"]))
            for r in rows
        )
        / len(rows)
        for k in range(5)
    ]
    require(sum(fractions) == 1, "normalization")
    return {
        "policies": summary,
        "mean_within_pair_probability_by_score": [str(v) for v in fractions],
        "pairs": len(rows),
        "settings": 8 * len(rows),
        "byte_checks_per_lane": 32 * len(rows),
    }


def solve():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "plan drift")
    inputs = [
        Trial(f, k, 0, False, False).operands() for f in range(3) for k in range(33)
    ]
    solved = [find(a, q) for a, q in inputs]
    jointly = [
        set(x) & set(y) for x, y in zip(*(solved[i][0] for i in PAPER), strict=True)
    ]
    require(all(jointly), "no common optimum for the paper pair")
    common = join(jointly)
    rows = [row(i, a, q, solved[i], common) for i, (a, q) in enumerate(inputs)]
    return {
        "schema": "sv-carrytile-preload-1",
        "registration": REVISION,
        "plan": PLAN,
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "rows": rows,
        "common_left_choices": [len(s) for s in jointly],
        "summary": summarize(rows),
    }


def load():
    result = solve()
    require(LOCK.read_bytes() == formatted(result), "unmatched solution")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    if args.record:
        with LOCK.open("xb") as f:
            f.write(formatted(solve()))
    report = load()
    for i in PAPER:
        info = report["rows"][i]["policies"]["coupled"]
        print(i, f"{info['a']:08X}", f"{info['q']:08X}", info["byte_minimum"])
    for name, stats in report["summary"]["policies"].items():
        print(
            name,
            {k: v for k, v in stats.items() if k != "word_matches_before_doubling"},
        )
    print(
        "Uniform within pairs, equal pair weights",
        report["summary"]["mean_within_pair_probability_by_score"],
    )
    print(
        "Common choices per byte",
        report["common_left_choices"],
        digest(LOCK.read_bytes()),
    )
