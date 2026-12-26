"""Bitwise verifier independent of the byte optimizer and its tie-breaking loops."""

import gzip
import hashlib
import json
from functools import lru_cache
from pathlib import Path

BASE = Path(__file__).resolve().parent
MASK = (1 << 32) - 1
PLAN = "9b074445a166fcaa96f3aeef5e4baf948ab81bdde8afaf82ee937c8a64b20ea6"
PRIOR = "6a7cfc0d88408afd118d7a0121cddd3acad8afbef53fa9a7a71fa9065bb7ca9b"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def add(a, b, c):
    return (a ^ b ^ c, int(a + b + c >= 2))


def optimum(start, stored, width=32):
    """State includes the actual worst completed byte, not a threshold."""
    require(width > 0 and width % 8 == 0, "word width")
    p = start ^ stored
    # carry for S(0), carry for S(1), ones, distance to each sum,
    # smallest score of a completed byte
    states = {(0, 1, 0, 0, 0, 4): (1, (0, 0, 0))}
    for j in range(width):
        new = {}
        original = (start + stored) >> j & 1
        prior = stored >> j & 1
        for (c, d, w, h, k, worst), (n, best) in states.items():
            for q in [0, 1]:
                a = (p >> j & 1) ^ q
                r, x = add(a, q, c)
                s, y = add(a, q, d)
                w1, h1, k1 = w + q, h + (q ^ r), k + (q ^ s)
                score = worst
                if (j + 1) % 8 == 0:
                    score = min(score, w1, 8 - w1, h1, k1)
                    w1 = h1 = k1 = 0
                key = (x, y, w1, h1, k1, score)
                cost = (
                    best[0] + (original ^ r),
                    best[1] + (prior ^ q),
                    best[2] | (q << j),
                )
                count, prev = new.get(key, (0, cost))
                new[key] = (count + n, min(prev, cost))
        states = new
    counts = [
        sum(n for (*_, score), (n, _) in states.items() if score >= floor)
        for floor in range(5)
    ]
    maximum = max(k[-1] for k in states)
    best = min(t for k, (_, t) in states.items() if k[-1] == maximum)
    require(counts[0] == 2**width, "lost word")
    return counts, maximum, best


def mask_table():
    buf = gzip.decompress(
        (BASE.parents[2] / "asic/carrytile/records/common-input.json.gz").read_bytes()
    )
    require(hashlib.sha256(buf).hexdigest() == PRIOR, "prior paths")
    inputs = {(carry, k): set() for carry in (0, 1) for k in range(33)}
    for group in json.loads(buf)["results"].values():
        for result in group.values():
            for row in result["strict"]["classes"]:
                inputs[tuple(row[:2])].update(bit for lane in row[8] for bit in lane)
    return {key: sum(1 << i for i in indices) for key, indices in inputs.items()}


def scores(a, q):
    out = []
    for j in range(0, 32, 8):
        out.append(
            min(
                (((q ^ word) >> j) & 255).bit_count()
                for word in (0, MASK, a + q, a + q + 1)
            )
        )
    return out


@lru_cache(None)
def solve(a, b):
    return optimum(a, b)


def validate(rows):
    require(len(rows) == 99, "one row per setting")
    masks = mask_table()
    for j, item in enumerate(rows):
        family, k = divmod(j, 33)
        start = [0, 0x35AC9E71, 0xCFFA9669][family]
        p = [0, 0xAAAAAAAA, MASK][family] & ~((2 << k) - 1) | ((1 << k) - 1)
        original = start ^ p
        require(
            item["index"] == j
            and item["p"] == p
            and item["k"] == k
            and item["original"] == [start, original],
            "wrong input",
        )
        counts, floor, best = solve(start, original)
        require(
            item["ordered_at_least"] == counts
            and [2 * n for n in item["pairs_at_least"]] == counts
            and item["floor"] == floor
            and list(best) == item["tie"],
            "wrong optimum or count",
        )
        a, q = item["a"], item["q"]
        check = j in (31, 32)
        require(
            item["matched_example"] is check
            and (a == 0xE10F0F0F if check else q == best[2])
            and a ^ q == p
            and min(scores(a, q)) == floor
            and item["distances"] == scores(a, q) == scores(MASK ^ a, MASK ^ q),
            "preload",
        )
        require([masks[0, k], masks[1, k]] == item["masks"], "target list")
        change = ((a + q) ^ (a + q + 1)) & MASK
        require(change == (1 << min(k + 1, 32)) - 1, "carry range")
        for c in (0, 1):
            other = (MASK - a) + (MASK - q) + c
            active = a + q + c
            require(
                (active ^ other) & MASK == MASK ^ change
                and ((start + original + c) ^ active) & change == 0,
                "different transition",
            )
            t = item["masks"][1 - c]
            for u, v in ((active, other), (c * MASK, c * MASK)):
                require(((q ^ u) ^ (MASK ^ q ^ v)) & t == t, "paired visibility")
    return True


if __name__ == "__main__":
    require(hashlib.sha256((BASE / "plan.md").read_bytes()).hexdigest() == PLAN, "plan")
    doc = json.loads((BASE / "operands.json").read_bytes())
    require(doc["plan"] == PLAN, "data identity")
    validate(doc["rows"])
    print("Verified all 99 complementary pairs and exact counts at all five floors.")
