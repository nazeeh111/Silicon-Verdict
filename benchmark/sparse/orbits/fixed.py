"""Independent lower-bound check. Inputs stay fixed. Keep both phases explicitly."""

import itertools

from ..program import need


# Allocate one bit per concrete truth column, including the opposite polarity.
def literals(truth):
    return (1 << truth) | (1 << (255 - truth))


def members(word):
    while word:
        flag = word & -word
        yield flag.bit_length() - 1
        word -= flag


def verify(prices):
    """Reject a prefix whenever one more gate would beat any stated price."""
    upper = max(prices.values())
    need(upper <= 70 and min(prices.values()) >= 20, "outside verification range")
    forbid = [[0] * 256 for _ in range(upper + 18)]
    for (a, b), value in prices.items():
        for charge in range(value):
            forbid[charge][a] |= literals(b)
            forbid[charge][b] |= literals(a)
    # Every useful last gate of a minimum implementation builds one of the
    # two outputs from a prefix already containing its distinct partner.
    by_price = [set() for _ in range(upper - 10)]
    inputs = [sum(((i >> j) & 1) << i for i in range(8)) for j in range(3)]
    by_price[0].add(sum(literals(x) for x in inputs))
    low = (1 << 128) - 1
    add = [[literals(i & j) for j in range(256)] for i in range(256)]
    diff = [[literals(i ^ j) for j in range(256)] for i in range(256)]
    counts = []
    for cost, states in enumerate(by_price):
        if states:
            counts.append((cost, len(states)))
        for state in states:
            values = list(members(state))
            products = sums = 0
            for x, y in itertools.combinations(values, 2):
                products |= add[x][y]
                sums |= diff[x][y]
            for price, new in ((cost + 10, products), (cost + 17, sums)):
                if price >= upper:
                    continue
                new &= ~(state | literals(0))
                disallowed = forbid[price]
                if any(new & disallowed[v] for v in values):
                    raise ValueError(f"violated lower bound at price {price}")
                if price < len(by_price):
                    # Both phases would give the exact same child.
                    bucket = by_price[price]
                    for v in members(new & low):
                        bucket.add(state | literals(v))
        states.clear()
    return counts
