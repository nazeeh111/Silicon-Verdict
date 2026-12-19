"""Exact displacement transfer between two anchored capacitive islands.

The loser minimizer's change can also be applied to the winner. The trial
upper bound on the winner yields a lower bound on their signed difference.
Only the last binary export converts exact rational values to intervals.
"""

from dataclasses import dataclass
from fractions import Fraction as Q

from .edges import require
from .resolve import solve

DEN = 100
R = Q(1, DEN)
Z = Q(0)


def minimum(a, b, c, span):
    """Minimum of a*t*t + b*t + c for |t| <= span, over the rationals."""
    require(span >= 0, "negative displacement limit")
    if a > 0 and abs(b) <= 2 * a * span:
        return c - Q(b * b, 4 * a)
    return c + a * span * span - abs(b) * span


def lower(q, alpha, g, span, center):
    """The key's uncertainty enters affinely at fixed displacement."""
    return min(
        minimum(q * (1 + u), 2 * alpha * (u - center), g * (u - center), span)
        for u in (-R, R)
    )


@dataclass(frozen=True)
class Pair:
    """External terminals have IDs less than p. Ground is -1."""

    free: tuple
    keys: tuple
    c: tuple

    @classmethod
    def make(cls, free, a, b):
        nodes = tuple(sorted(free))
        keys = tuple(sorted(a.keys() | b.keys()))
        require(nodes and len(nodes) == len(set(nodes)), "free labels")
        require(
            keys and all(i < j and j in nodes for i, j in keys), "unexpected terminal"
        )
        require(
            all(type(w) is int and w > 0 for net in (a, b) for w in net.values()),
            "edge weight",
        )
        return cls(
            nodes, keys, tuple(tuple(net.get(k, 0) for k in keys) for net in (a, b))
        )

    def drops(self, side, drive, signs):
        """Solve at a feasible common error pattern. Missing weights stay zero."""
        n = len(self.free)
        index = {k: t for t, k in enumerate(self.free)}
        require(min(self.free) >= len(drive), "source and free labels collide")
        rows = [[0] * (n + 1) for _ in self.free]
        external = [0] * n
        for (i, j), w, s in zip(self.keys, self.c[side], signs, strict=True):
            require(type(s) is int and -1 <= s <= 1, "outside box")
            t = w * (DEN + s)
            b = index[j]
            rows[b][b] += t
            if i in index:
                a = index[i]
                rows[a][a] += t
                rows[b][a] -= t
                rows[a][b] -= t
            else:
                require(-1 <= i < len(drive), "unknown terminal")
                rows[b][-1] += 0 if i == -1 else t * drive[i]
                external[b] += t
        require(min(external) > 0, "missing local anchor")
        potential = dict(zip(self.free, solve(rows), strict=True))
        return tuple(
            (potential[i] if i in index else Z if i == -1 else drive[i]) - potential[j]
            for i, j in self.keys
        )

    def span(self, loser, drops, signs, steps=3):
        """Component maximum principle followed by rowwise refinement."""
        nodes = set(self.free)
        fixed = {k: 0 for k in nodes}
        adj = {k: {} for k in nodes}
        force = {k: Z for k in nodes}
        for (i, j), w, z, s in zip(self.keys, self.c[loser], drops, signs, strict=True):
            v = w * abs(z) * (1 + abs(s))
            force[j] += v
            if i in nodes:
                force[i] += v
                adj[i][j] = w
                adj[j][i] = w
            else:
                fixed[j] += w
        require(min(fixed.values()) > 0, "isolated free node")
        # Multiply every force and denominator by DEN to avoid scaling errors.
        uniform = max(Q(force[k], (DEN - 1) * fixed[k]) for k in nodes)
        caps = {k: uniform for k in nodes}
        for _ in range(steps):
            caps = {
                k: min(
                    caps[k],
                    Q(
                        force[k]
                        + (DEN + 1) * sum(w * caps[i] for i, w in adj[k].items()),
                        (DEN - 1) * (fixed[k] + sum(adj[k].values())),
                    ),
                )
                for k in nodes
            }
        return tuple(caps.get(i, Z) + caps[j] for i, j in self.keys)

    def evaluate(self, drive, loser, signs):
        good = 1 - loser
        zl = self.drops(loser, drive, signs)
        zw = self.drops(good, drive, signs)
        left = [w * z * z for w, z in zip(self.c[loser], zl, strict=True)]
        right = [w * z * z for w, z in zip(self.c[good], zw, strict=True)]
        gradient = tuple(a - b for a, b in zip(left, right, strict=True))
        value = sum(g * (DEN + s) for g, s in zip(gradient, signs, strict=True)) / DEN
        return Point(signs, zl, zw, gradient, sum(left), sum(right), value)

    def transfer(self, loser, point, steps=3):
        spans = self.span(loser, point.zl, point.signs, steps)
        adjusts = (
            lower(a - b, a * x - b * y, g, d, Q(s, DEN))
            for a, b, x, y, g, d, s in zip(
                self.c[loser],
                self.c[1 - loser],
                point.zl,
                point.zw,
                point.gradient,
                spans,
                point.signs,
                strict=True,
            )
        )
        return point.value + sum(adjusts)

    def compare(self, drive, loser):
        nominal = self.evaluate(drive, loser, (0,) * len(self.keys))
        support = sum(map(abs, nominal.gradient))
        first = nominal.value - R * support - R * R * nominal.loser_energy / (1 - R)
        transfer = self.transfer(loser, nominal)
        signs = tuple(int(g < 0) - int(g > 0) for g in nominal.gradient)
        corner = self.evaluate(drive, loser, signs)
        require(
            first <= corner.value and transfer <= corner.value,
            "incompatible component enclosures",
        )
        return Response(nominal, support, first, transfer, corner)


@dataclass(frozen=True)
class Point:
    signs: tuple
    zl: tuple
    zw: tuple
    gradient: tuple
    loser_energy: Q
    winner_energy: Q
    value: Q


@dataclass(frozen=True)
class Response:
    nominal: Point
    support: Q
    projection: Q
    transfer: Q
    witness: Point
