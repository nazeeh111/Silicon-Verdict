"""Reachable signed rows with the exact stationary product mask at both edges."""

from benchmark.product.sources import need, sha
from benchmark.product.truth import INPUTS, MASK, product

from . import pairs


def part(row, values):
    word = row["bit"]
    pins = row["path"]
    source = row["launch"]
    left = MASK
    # At the capture data pin the initial level is precisely V_j.
    right = pairs.match(INPUTS[word], pins[-1][1])
    for w, level, *_ in pins:
        left &= pairs.match(values[w], level)
        right &= pairs.match(values[w], 1 - level)
    solo = left & pairs.flip(right, source)
    side_values = [values[w] for w in set(row["side"].values())]
    n, w = pairs.common(left, right, side_values)
    first = (pairs.first(left), pairs.first(right)) if left and right else None
    equal = solo
    for v in side_values:
        equal &= MASK ^ (v ^ pairs.flip(v, source))
    return {
        "direction": (left.bit_count() * right.bit_count(), first),
        "equal": (n, w),
    }, (solo, equal)


def direct(row, values):
    directions = MASK
    for w, p, *_ in row["path"]:
        a, b, _ = values[w]
        directions &= (a ^ b) & pairs.match(a, p)
    same = stable = directions
    for w in row["side"].values():
        a, b, s = values[w]
        same &= MASK ^ (a ^ b)
        stable &= s
    need(stable & same == stable, "stability contradicts settled endpoints")
    return directions, same, stable


def functional(word, row, result, condition):
    u, v = result["u"], result["v"]
    mask = result["mask"]
    need(
        mask == product(u) ^ v and result["q2"] == product(v) ^ mask, "wrong held mask"
    )
    which = row["launch"]

    def vectors(value):
        return [MASK * ((value >> i) & 1) for i in range(16)]

    a = word.apply(
        vectors(u), vectors(mask), which if condition == "single_stable" else None
    )
    b = word.apply(vectors(v), vectors(mask))
    need(
        all(
            (a[k].value, b[k].value) == (p * MASK, (1 - p) * MASK)
            for k, p, *_ in row["path"]
        ),
        "bad signed trial",
    )
    for k in row["side"].values():
        if condition.endswith(("equal", "stable")):
            need(a[k].value == b[k].value, "bad side trial")
        if condition == "single_stable":
            need(a[k].stable == MASK, "unstable side trial")


def solve(word, row, tables, values):
    j = row["bit"]
    a, b = row["path"][0], row["path"][-1]
    need(
        a[0] == word.current[row["launch"]] and b[0] == word.ends[j],
        "wrong conditioned endpoints",
    )
    sides = set(row["side"].values())
    need(
        all(
            k in word.c.reach and word.c.reach[k] <= word.c.reach[b[0]]
            for k in sides | {p[0] for p in row["path"]}
        ),
        "outside endpoint cone",
    )
    records = [part(row, v) for v in tables]
    out = {}
    for k in ("direction", "equal"):
        choices = [r[k] for r, _ in records]
        hits = []
        for bit, (n, w) in enumerate(choices):
            need(bool(n) == (w is not None), "rectangle example")
            if n:
                need(
                    (pairs.answer(*w)["mask"] >> j) & 1 == bit,
                    "wrong mask equivalence class",
                )
                hits.append(w)
        out["programmable_" + k] = {
            "count": sum(n for n, w in choices),
            "witness": pairs.answer(*min(hits)) if hits else None,
        }
    found = direct(row, values)
    for i, k in enumerate(("direction", "equal", "stable")):
        x = found[i]
        if i < 2:
            left, right = [part[i] for _, part in records]
            need(
                left & right == 0
                and left | right == x
                and out["programmable_" + k]["count"] >= x.bit_count(),
                "single-change projection",
            )
        witness = None
        if x:
            u = pairs.first(x)
            witness = pairs.answer(u, u ^ (1 << row["launch"]))
        out["single_" + k] = {
            "count": x.bit_count(),
            "witness": witness,
            "bits": sha(x.to_bytes(8192, "little")),
        }
    for key, item in out.items():
        if item["witness"]:
            functional(word, row, item["witness"], key)
    return out, found[-1]
