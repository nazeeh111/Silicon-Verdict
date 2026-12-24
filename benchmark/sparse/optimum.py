"""Exhaustive weighted lower bound for the three-input full adder, up to polarity."""

from functools import lru_cache
from itertools import combinations, product

from .program import check_program, need


def sig(v):
    return min(v, 255 - v)


@lru_cache(None)
def successors(a, b):
    # All signs on each operand. The output has free phase.
    both = {sig(x & y) for x in (a, a ^ 255) for y in (b, b ^ 255)}
    return tuple((k, 10) for k in sorted(both - {0})) + ((sig(a ^ b), 17),)


def bound(ceiling):
    need(ceiling in (63, 64), "unsupported cost limit")
    init = tuple(sorted(map(sig, (170, 204, 240))))
    targets = {sig(150), sig(232)}
    layer = {init: 0}
    trail = []
    while layer:
        trail.append(len(layer))
        after = {}
        for state, cost in layer.items():
            if targets.issubset(state):
                return trail, state, cost
            possible = {}
            for a, b in combinations(state, 2):
                for out, delta in successors(a, b):
                    price = cost + delta
                    if (
                        price <= ceiling
                        and out
                        and out not in state
                        and (out not in possible or price < possible[out])
                    ):
                        possible[out] = price
            for out, price in possible.items():
                if (
                    price + 10 * sum(y != out and y not in state for y in targets)
                    > ceiling
                ):
                    continue
                nxt = tuple(sorted((*state, out)))
                if nxt not in after or price < after[nxt]:
                    after[nxt] = price
        layer = after
    return trail, None, None


def witness(p, mask):
    """Propagate/generate with phase on edges. The AND of two negations implements a negated OR."""
    gates = [[2 * j, 2 * j + 1, 0] for j in range(p)]
    n = 3 + p

    def add(x, y, *, xor=False):
        (a, i), (b, j) = sorted((x, y))
        gates.append([a, b, 4 if xor else i + 2 * j])
        return n + len(gates) - 1, (i ^ j) if xor else 0

    a, b, c = [(n + j if j < p else p + j, (mask >> j) & 1) for j in range(3)]
    propagate = add(a, b, xor=True)
    low, u = add(propagate, c, xor=True)
    generate, _ = add(a, b)
    forward, _ = add(propagate, c)
    high, _ = add((generate, 1), (forward, 1))
    return {"gates": gates, "roots": [2 * low + u, 2 * high + 1], "charge": 64 + 10 * p}


def minimum(p):
    return 64 + 10 * p


def verify():
    sizes, state, cost = bound(63)
    need(
        state is cost is None and sizes == [1, 15, 180, 1987, 8309, 243],
        "cheaper solution or enumeration drift",
    )
    _, state, cost = bound(64)
    need(state is not None and cost == 64, "failed positive control")
    for p, m in product(range(4), range(8)):
        need(
            check_program(p, m, witness(p, m)) == minimum(p), "constructive upper bound"
        )
    return sizes


if __name__ == "__main__":
    print("frontiers below 64", verify(), "checked 32 constructive witnesses")
