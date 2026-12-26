"""Choose complementary stored operands with an exact worst-byte guarantee."""

import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

from bench.carrytile import protocol
from bench.carrytile.targets import check, stimulus
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
PLAN = "9b074445a166fcaa96f3aeef5e4baf948ab81bdde8afaf82ee937c8a64b20ea6"
SOURCE = "8ce667f11999f339b6f8866674dfefd5e24e4f81"
M = (1 << 32) - 1
HEADLINES = (31, 32)
SPECIAL = 0xE10F0F0F
PATH = HERE / "operands.json"


def load():
    payload = PATH.read_bytes()
    doc = json.loads(payload)
    require(
        formatted(doc) == payload
        and doc["plan"] == PLAN
        and doc["source"] == SOURCE
        and doc["decision"] == "HOLD"
        and doc["physical"] is doc["approved"] is False,
        "unregistered operands",
    )
    return doc


def byte(word, pos):
    return word >> (pos * 8) & 255


def distance(q, s, t):
    return min(
        q.bit_count(), 8 - q.bit_count(), (q ^ s).bit_count(), (q ^ t).bit_count()
    )


def distances(a, q):
    s = (a + q) & M
    return [distance(byte(q, j), byte(s, j), byte(s + 1, j)) for j in range(4)]


@lru_cache(None)
def transitions(p, carry):
    """The two sums share the same octets but possibly different carries."""
    rows = []
    for q in range(256):
        ab = (p ^ q) + q
        lo, hi = ab + carry[0], ab + carry[1]
        rows.append(((lo >> 8, hi >> 8), distance(q, lo & 255, hi & 255), lo & 255, q))
    return rows


def search(a0, q0, nbytes=4):
    """Count prefixes meeting each floor. Retain the best tie break per carry pair."""
    p = a0 ^ q0
    levels = []
    for floor in range(5):
        frontier = {(0, 1): (1, (0, 0, 0))}
        for j in range(nbytes):
            out = {}
            s0 = byte(a0 + q0, j)
            original = byte(q0, j)
            for carry, (count, (cost, flips, code)) in frontier.items():
                for nxt, d, s, q in transitions(byte(p, j), carry):
                    if d >= floor:
                        current = (
                            cost + (s ^ s0).bit_count(),
                            flips + (q ^ original).bit_count(),
                            code + (q << (8 * j)),
                        )
                        old, best = out.get(nxt, (0, current))
                        out[nxt] = (old + count, min(best, current))
            frontier = out
        count = sum(x for x, _ in frontier.values())
        best = min((score for _, score in frontier.values()), default=None)
        levels.append((count, best))
    counts = [n for n, _ in levels]
    require(
        counts == sorted(counts, reverse=True)
        and counts[0] == 1 << (8 * nbytes)
        and all(not (t % 2) for t in counts),
        "pair counts",
    )
    floor = max(j for j, n in enumerate(counts) if n)
    return counts, floor, levels[floor][1]


def row(index):
    r = protocol.TRIALS[8 * index]
    a0, q0 = r.operands()
    p = a0 ^ q0
    k = index % 33
    require(
        r.ones == k and (p ^ ((p + 1) & M)) == (1 << min(32, k + 1)) - 1,
        "propagate mask",
    )
    counts, floor, tie = search(a0, q0)
    q = tie[2]
    return {
        "index": index,
        "k": k,
        "p": p,
        "original": [a0, q0],
        "floor": floor,
        "ordered_at_least": counts,
        "pairs_at_least": [n // 2 for n in counts],
        "tie": list(tie),
        "a": p ^ q,
        "q": q,
    }


def selection():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "plan changed")
    prior, _ = stimulus.frozen()
    rows = [row(j) for j in range(99)]
    special = all(
        min(distances(SPECIAL, SPECIAL ^ rows[j]["p"])) == rows[j]["floor"]
        for j in HEADLINES
    )
    for j, r in enumerate(rows):
        fixed = j in HEADLINES and special
        if fixed:
            r["a"] = SPECIAL
            r["q"] = SPECIAL ^ r["p"]
        r["matched_example"] = fixed
        r["distances"] = distances(r["a"], r["q"])
        r["masks"] = [
            prior["rows"][str(8 * j + 4 * carry + 1)]["union"] for carry in range(2)
        ]
        require(
            r["distances"] == distances(M ^ r["a"], M ^ r["q"])
            and min(r["distances"]) == r["floor"],
            "distance",
        )
    return {
        "schema": "sv-paired-words-v1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "source": SOURCE,
        "plan": PLAN,
        "previous": check.WORDS,
        "rows": rows,
    }


def values(table, i, second):
    require(
        type(i) is int and 0 <= i < 792 and type(second) is bool, "invalid scenario"
    )
    row = table["rows"][i // 8]
    flip = M if second else 0
    return row["a"] ^ flip, row["q"] ^ flip


def analyze(doc):
    """Keep the unique targets and weighted nominations distinct."""
    paths, _ = check.read_paths()
    result = {}
    for name in ("original", "coupled", "applied", "new"):
        totals = Counter()
        for i in range(1, 792, 4):
            row = doc["rows"][i // 8]
            carry = i // 4 % 2
            t = 1 - carry
            a, q = (
                values(doc, i, False) if name == "new" else stimulus.operands(i, name)
            )
            pairs = [(a, q), (M ^ a, M ^ q)]
            end = [(x + y + t) & M for x, y in pairs]
            low = (1 << min(row["k"] + 1, 32)) - 1
            require(
                (end[0] ^ end[1]) == M ^ low
                and (end[0] ^ ((sum(row["original"]) + t) & M)) & low == 0,
                "low sum",
            )
            mask = row["masks"][carry]
            inputs = paths[carry, row["k"]]
            require(
                mask == sum(1 << k for k in set().union(*inputs)) and mask & ~low == 0,
                "target domain",
            )
            active = [u ^ v for u, v in zip(end, (q, M ^ q), strict=True)]
            bypass = [t * M ^ z for z in (q, M ^ q)]
            require(
                (active[0] ^ active[1]) == low and (bypass[0] ^ bypass[1]) == M,
                "complement identity",
            )
            totals["settings"] += 1
            totals["targets"] += mask.bit_count()
            totals["additional_arithmetic_rows"] += int(bool(mask & ~active[0]))
            totals["mixed_arithmetic_rows"] += int(
                bool(mask & active[0]) and bool(mask & active[1])
            )
            totals["paired_branches_need_both"] += int(
                bool(mask & ~(active[0] & bypass[0]))
                and bool(mask & ~(active[1] & bypass[1]))
            )
            totals["nominations"] += sum(map(len, inputs))
            for branch, bits in (("sum", active), ("copy", bypass)):
                for arm, pattern in (
                    ("first", bits[0]),
                    ("second", bits[1]),
                    ("pair", bits[0] | bits[1]),
                ):
                    key = branch + "_" + arm
                    totals[key] += (mask & pattern).bit_count()
                    totals[key + "_nominations"] += sum(
                        (pattern >> b) & 1 for group in inputs for b in group
                    )
            totals["byte_floor_" + str(min(distances(a, q)))] += 1
        require(
            totals["targets"] == 720 and totals["nominations"] == 6885,
            "different published targets",
        )
        result[name] = dict(sorted(totals.items()))
    return result


def main():
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    doc = selection()
    analysis = analyze(doc)
    for name, s in analysis.items():
        print(name, {k: v for k, v in s.items() if "nomination" not in k}, flush=True)
    for file, item in ((PATH, doc), (HERE / "predictions.json", analysis)):
        payload = formatted(item)
        if args.record and not file.exists():
            with file.open("xb") as f:
                f.write(payload)
        require(file.read_bytes() == payload, "different " + file.name)
        print(file.name, digest(payload))
    print("Floors", dict(Counter(r["floor"] for r in doc["rows"])))
    print("Examples", *[doc["rows"][j] for j in HEADLINES])


if __name__ == "__main__":
    main()
