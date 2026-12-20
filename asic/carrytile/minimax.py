"""Exact minimax check of a common lane offset in a balanced three-method design.

The input is six directed layouts, retaining twelve method periods per corner.
Every value is in femtoseconds. No independence assumptions, priors or sampling.
"""

from fractions import Fraction as F
from itertools import permutations

from manufacturing.records import require

METHODS = ("default", "neural", "skip8")
EDGES = (("default", "neural"), ("neural", "skip8"), ("default", "skip8"))
SIGNS = (1, 1, -1)


def oriented(table):
    require(set(table) == set(permutations(METHODS, 2)), "need all six layouts")
    for (a, b), pair in table.items():
        require(
            set(pair) == {a, b}
            and all(type(n) is int and n > 0 for n in pair.values()),
            "integer periods",
        )
    return [
        (table[i, j][i] - table[i, j][j], table[j, i][i] - table[j, i][j])
        for i, j in EDGES
    ]


def fit(table):
    d = oriented(table)
    means = [F(p + n, 2) for p, n in d]
    slots = [F(p - n, 2) for p, n in d]
    c = means[0] + means[1] - means[2]
    low, median, high = sorted(slots)
    h = (high - low) / 2
    center = (high + low) / 2
    distance = abs(median - center)
    step = min(distance, max(F(0), (abs(c) - h + distance) / 4))
    s = center + (step if median >= center else -step)

    def required(slot):
        residuals = [abs(v - slot) for v in slots]
        return max(max(residuals) / 2, (abs(c) + sum(residuals)) / 6)

    z = required(s)
    # Supply a concrete optimal fit, including the per-layout nuisance intercept.
    radius = [2 * z - abs(v - s) for v in slots]
    budget = sum(radius)
    require(min(radius) >= 0 and budget >= abs(c), "no consistent interval")
    u = [
        m - (c * sgn * b / budget if budget else F(0))
        for m, b, sgn in zip(means, radius, SIGNS, strict=True)
    ]
    require(u[2] == u[0] + u[1], "inconsistent fitted contrasts")
    theta = {"default": u[2], "neural": u[1], "skip8": F(0)}
    offsets = {}
    residuals = []
    for (i, j), values in sorted(table.items()):
        a = values[i] - theta[i] - s
        b = values[j] - theta[j]
        offset = (a + b) / 2
        label = i + "/" + j
        offsets[label] = {
            "offset": str(offset),
            "residuals": [str(a - offset), str(b - offset)],
        }
        residuals.extend((abs(a - offset), abs(b - offset)))
    z0 = required(F(0))
    require(max(residuals) == z and z <= z0, "bad residual bound")
    return {
        "oriented_fs": d,
        "means_fs": list(map(str, means)),
        "role_fs": list(map(str, slots)),
        "cycle_fs": str(c),
        "half_range_fs": str(h),
        "median_offset_fs": str(distance),
        "slot_cost_fs": str(s),
        "minimum_fs": str(z),
        "without_slot_fs": str(z0),
        "theta_fs": {k: str(v) for k, v in theta.items()},
        "witness_fs": offsets,
    }
