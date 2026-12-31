"""Prove a combinational miter zero using exact bit slices or bounded Yosys SAT.

An AIGER literal is twice the variable index, with its low bit set for
negation. Only input bits reachable from the current output are enumerated.
"""

from collections import Counter
from hashlib import sha256

LIMIT = 22


def need(ok, why="unsupported proof graph"):
    if not ok:
        raise ValueError(why)


def read(raw, outputs):
    lines = iter(raw.decode("ascii").splitlines())
    tag, m, i, l, o, a = next(lines).split()
    m, i, l, o, a = map(int, (m, i, l, o, a))
    need(
        tag == "aag"
        and m == i + a
        and l == 0
        and o == outputs
        and 0 <= i <= 512
        and 0 <= a <= 400000
    )
    for j in range(1, i + 1):
        need(int(next(lines)) == j * 2)
    targets = [int(next(lines)) for _ in range(o)]
    need(all(0 <= x <= 2 * m + 1 for x in targets))
    gates = {}
    for j in range(i + 1, m + 1):
        out, u, v = map(int, next(lines).split())
        need(out == 2 * j and 0 <= v < out and 0 <= u < out)
        gates[j] = u, v
    names = {}
    for line in lines:
        if line == "c":
            break
        key, _, name = line.partition(" ")
        if key.startswith("i"):
            n = 1 + int(key[1:])
            need(1 <= n <= i and n not in names and name)
            names[n] = name
    need(len(names) == i)
    return names, gates, targets


def trace(target, gates):
    # Even unreachable inputs are allowed arbitrary values.
    stack = [target // 2]
    visited = set()
    while stack:
        k = stack.pop()
        if not k or k in visited:
            continue
        visited.add(k)
        stack.extend(v // 2 for v in gates.get(k, ()))
    ordered = sorted(visited)
    return [k for k in ordered if k not in gates], [k for k in ordered if k in gates]


def enumerate_bit(target, pins, order, gates, names):
    width = 1 << len(pins)
    fanout = Counter(lit // 2 for k in order for lit in gates[k])
    fanout[target // 2] += 1

    def chunk(offset, n):
        limit = (1 << n) - 1
        signals = {0: 0}
        for j, k in enumerate(pins):
            block = 1 << j
            if block < n:
                signals[k] = limit ^ (limit // ((1 << block) + 1))
            else:
                signals[k] = limit if offset & block else 0
        remaining = fanout.copy()

        def take(lit):
            key = lit // 2
            v = signals[key]
            remaining[key] -= 1
            if remaining[key] == 0:
                del signals[key]
            return v ^ limit if lit & 1 else v

        for k in order:
            u, v = gates[k]
            signals[k] = take(u) & take(v)
        return take(target)

    # Restrict peak live column storage even on very wide gate graphs.
    step = min(
        width, 1 << max(10, min(20, 28 - (len(order) + len(pins) + 1).bit_length()))
    )
    for offset in range(0, width, step):
        v = chunk(offset, step)
        if v:
            word = offset + (v & -v).bit_length() - 1
            return {names[k]: int(bool(word & (1 << j))) for j, k in enumerate(pins)}
    return None


def prove(data, count, fallback=None, diagnose=None):
    names, gates, targets = read(data, count)
    modes = []
    for index, lit in enumerate(targets):
        pins, order = trace(lit, gates)
        if len(pins) > LIMIT:
            need(fallback is not None, "a wide cone requires SAT replay")
            fallback(index)
            mode = "sat"
        else:
            example = enumerate_bit(lit, pins, order, gates, names)
            if example is not None:
                if diagnose is not None:
                    diagnose(example)
                entries = (
                    ", ".join(f"{k}={v}" for k, v in example.items()) or "all inputs"
                )
                raise ValueError(
                    f"counterexample on mismatch bit {index}. {entries}. Unlisted inputs may be zero."
                )
            mode = "all"
        modes.append([mode, len(pins), len(order)])
    return {"aig_sha256": sha256(data).hexdigest(), "cones": modes}
