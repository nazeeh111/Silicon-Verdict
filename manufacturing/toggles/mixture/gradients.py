"""Recover the two nonnegative edge energies on each retained branch."""

from functools import lru_cache
from math import ceil, floor

from ..shared import edges
from ..shift import gateproof
from .screen import PINS, SCALE, N, require

FACTOR = SCALE // 10**9


def represent(mode):
    """Rational response for each changed edge, with compressed signed stimuli."""
    require(mode in PINS and FACTOR * 10**9 == SCALE, "unknown projection")
    original, graphs, nets = edges.pair(mode)
    ports = nets[0].names
    items, meta = edges.generate(graphs, nets)
    print(mode, "changed", len(items), meta["changed_vertices"], flush=True)
    active, _ = gateproof.verify(gateproof.read(), mode, False, transposed=False)
    require(
        sorted(active) == ports and gateproof.gates.key(active) == original["response"],
        "different stimulus",
    )
    a, b = map(edges.fixed_edges, graphs)
    data = []
    for name in sorted(items):
        delta, p, q = items[name]
        if name[1] < len(ports):
            require(not p and not q, "fixed branch")
            p = edges.square(name, a.get(name, 0), {})
            q = edges.square(name, b.get(name, 0), {})
        terms = []
        for key in sorted(set(delta) | set(p) | set(q)):
            x = FACTOR * p.get(key, 0)
            y = FACTOR * q.get(key, 0)
            require(x - y == FACTOR * delta.get(key, 0), "edge gradient mismatch")
            terms.append((*key, floor(x), ceil(x), floor(y), ceil(y)))
        data.append(terms)
    identifiers = sorted(items)
    # Each sign is a bit vector, over every word. Zero means no transition.
    full = (1 << N) - 1
    planes = []
    for key in ports:
        before, after = active[key]
        require(0 <= before <= full and 0 <= after <= full, "unexpected pin")
        planes.append((after & ~before, before & ~after))
    return identifiers, data, planes


def moments(planes, word):
    if word is None:

        @lru_cache(maxsize=100000)
        def count(i, j):
            a, b = planes[i]
            c, d = planes[j]
            return ((a & c) | (b & d)).bit_count() - ((a & d) | (b & c)).bit_count()

        return count
    require(type(word) is int and 0 <= word < N, "launch outside census")
    x = [((p >> word) & 1) - ((q >> word) & 1) for p, q in planes]
    return lambda i, j: x[i] * x[j]


def evaluate(model, word):
    """Directed coefficient sums. Only the sign of the moment affects rounding."""
    labels, data, planes = model
    dot = moments(planes, word)
    entries = []
    for name, row in zip(labels, data, strict=True):
        L = H = A = B = 0
        for i, j, x, y, u, v in row:
            z = dot(i, j)
            if not z:
                continue
            if z < 0:
                x, y, u, v = y, x, v, u
            L += z * x
            H += z * y
            A += z * u
            B += z * v
        require(L <= H and A <= B and H >= 0 and B >= 0, "nonphysical retained score")
        entries.append([max(0, L), H, max(0, A), B])
    return entries
