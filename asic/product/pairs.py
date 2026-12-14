"""Exact counts for directed two-vector patterns from one-word truth tables."""

from math import prod

from benchmark.product.sources import need
from benchmark.product.truth import INPUTS, MASK, product


def first(bits):
    need(bits > 0, "empty witness")
    return (bits & -bits).bit_length() - 1


def common(initial, final, side):
    """Return the cardinality and first lexicographic pair with equal side words.

    Each stack item covers a disjoint Cartesian rectangle. Split on both
    possible levels of a side pin, throwing out the two cross-level rectangles.
    Equality is invariant to duplicate or inverted pins. The loop drops a
    rectangle when either projection is empty.
    """
    if not initial or not final:
        return 0, None
    pool = initial | final
    keys = set()
    for mask in side:
        ones = mask & pool
        if ones and ones != pool:
            keys.add(min(ones, pool ^ ones))
    fields = sorted(
        keys, key=lambda m: (min((initial & m).bit_count(), (final & m).bit_count()), m)
    )
    stack = [(initial, final, 0)]
    total = 0
    answer = None
    while stack:
        left, right, i = stack.pop()
        if i == len(fields):
            total += left.bit_count() * right.bit_count()
            pair = (first(left), first(right))
            if answer is None or pair < answer:
                answer = pair
            continue
        mask = fields[i]
        a = left & mask
        b = right & mask
        if a and b:
            stack.append((a, b, i + 1))
        if a != left and b != right:
            stack.append((left ^ a, right ^ b, i + 1))
    return total, answer


def flip(words, bit):
    s = 1 << bit
    sel = INPUTS[bit]
    return ((words & sel) >> s) | ((words & (MASK ^ sel)) << s)


def level(value, word):
    return (value >> word) & 1


def answer(before, after):
    need(
        type(before) is int
        and type(after) is int
        and min(before, after) >= 0
        and max(before, after) < 65536,
        "word range",
    )
    m = after ^ product(before)
    return {"u": before, "v": after, "mask": m, "q2": product(after) ^ m}


def match(word, polarity):
    return word if polarity else MASK ^ word


def record(
    domain,
    count,
    pair,
    pins,
    sides,
    source,
    endpoint,
    values,
    stable,
    require_equal=False,
):
    if not count:
        need(pair is None, "spurious witness")
        return {"count": 0, "witness": None}
    u, v = pair
    value = answer(u, v)
    need(
        ((u ^ v) >> source) & 1
        and ((product(u) ^ product(v)) >> endpoint) & 1
        and all(
            level(values[k], u) == p and level(values[k], v) == 1 - p for k, p in pins
        ),
        "invalid arc transition",
    )
    if require_equal:
        need(
            all(level(values[w], u) == level(values[w], v) for w in sides),
            "nonconstant side input",
        )
    if domain == "feedback":
        need(product(u) == v, "feedback mismatch")
    if domain in ("single", "stable"):
        need((u ^ v) == 1 << source, "multi-bit witness")
        if domain == "stable":
            need(all(level(stable[k], u) for k in sides), "unresolved side pin")
    return {"count": count, "witness": value}


def counts(spec, values, second, stable):
    """Vectors in ‘second’ are evaluated on F(U) for every U, independently of v."""
    source = spec["launch"]
    endpoint = spec["bit"]
    pins = spec["pins"]
    sides = sorted(set(spec["sides"]))
    left = right = direct = stable_set = MASK
    for k, p in pins:
        left &= match(values[k], p)
        right &= match(values[k], 1 - p)
        direct &= match(second[k], 1 - p)
    direct &= left
    unit = left & flip(right, source)

    def solution(domain, count, witness, equal=False):
        return record(
            domain, count, witness, pins, sides, source, endpoint, values, stable, equal
        )

    def fixed(domain, bits, equal=False):
        pair = None
        if bits:
            u = first(bits)
            pair = (u, product(u) if domain == "feedback" else u ^ (1 << source))
        return solution(domain, bits.bit_count(), pair, equal)

    pairs = prod((left.bit_count(), right.bit_count()))
    data = {
        "programmable": {
            "direction": solution(
                "programmable", pairs, (first(left), first(right)) if pairs else None
            )
        },
        "feedback": {"direction": fixed("feedback", direct)},
        "single": {"direction": fixed("single", unit)},
    }
    n, w = common(left, right, [values[k] for k in sides])
    data["programmable"]["equal"] = solution("programmable", n, w, True)
    for k in sides:
        direct &= MASK ^ (values[k] ^ second[k])
        unit &= MASK ^ (values[k] ^ flip(values[k], source))
        stable_set &= stable[k]
    data["feedback"]["equal"] = fixed("feedback", direct, True)
    data["single"]["equal"] = fixed("single", unit, True)
    data["single"]["stable"] = fixed("stable", unit & stable_set, True)
    for domain in data.values():
        need(
            0 <= domain["equal"]["count"] <= domain["direction"]["count"] <= 2**32,
            "count is outside domain",
        )
    for category in ("equal", "direction"):
        need(
            data["programmable"][category]["count"]
            >= max(data[k][category]["count"] for k in ("feedback", "single")),
            "missing subset",
        )
    return data
