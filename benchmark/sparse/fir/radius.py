"""Exact first aggregate loss tie, allowing any nonnegative offset radius.

Quarter-femtosecond units make all possible interval boundaries integral.
The aggregate root itself may be rational. The selected policy is never
recomputed from perturbed periods.
"""

from fractions import Fraction as Q

from ..accumulate import sensitivity as S
from ..program import need


def root(profiles):
    """Find the first nonnegative sum of monotone upper envelopes."""

    def value(r):
        return sum(p.endpoint(r)["value_quarter_fs"] for p in profiles)

    origin = value(0)
    need(origin <= 0, "orient the difference toward zero")
    if not origin:
        return {
            "radius_ps": "0",
            "quarter_fs": "0",
            "bracket": [0, 0],
            "values": [0, 0],
        }
    # All lines have intercepts divisible by 4 and slopes in 0, 2, 4.
    # Crossings therefore lie on integer abscissas, all bounded by half
    # the range of intercepts. The sum is affine beyond the last one.
    bases = [b for p in profiles for lines, *_ in p.rows for m, b in lines]
    need(
        all(b % 4 == 0 for b in bases)
        and all(
            m in (0, 2, 4) for p in profiles for lines, *_ in p.rows for m, b in lines
        ),
        "new slope or base scale",
    )
    left, right = 0, 1 + (max(bases) - min(bases)) // 2
    end = value(right)
    if end < 0:
        slope = value(right + 1) - end
        need(slope >= 0, "nonmonotone tail")
        if slope == 0:
            return None
        right += (-end + slope - 1) // slope
    while right - left > 1:
        mid = (left + right) // 2
        if value(mid) >= 0:
            right = mid
        else:
            left = mid
    low, high = value(left), value(right)
    need(low < 0 <= high, "tie not bracketed")
    r = left + Q(-low, high - low)
    # Independent evaluation of every affine comparison at the rational root.
    exact = 0
    for p in profiles:
        exact += max(min(b + r * m for m, b in lines) for lines, *_ in p.rows)
    need(exact == 0 and left < r <= right, "wrong root")
    return {
        "radius_ps": str(r / S.PS),
        "quarter_fs": str(r),
        "bracket": [left, right],
        "values": [low, high],
    }


def first_ties(games):
    """Games are (period matrix, mapped choice, fitted choice, map hashes)."""
    out = {}
    for pool in ("source", "mapped"):
        for settings, part in S.PARTITIONS.items():
            profiles = []
            for table, a, b, identity in games:
                if a == b:
                    continue
                ids = identity if pool == "mapped" else {k: k for k in table}
                profiles.append(S.Bounds(table, a, b, ids, part))
            nominal = sum(p.upper.endpoint(0)["value_quarter_fs"] for p in profiles)
            oriented = [p.reverse if nominal > 0 else p.upper for p in profiles]
            out[pool + "-" + settings] = {"sum_fs": nominal // 4, "tie": root(oriented)}
            need(
                all(v["sum_fs"] * 4 == nominal for v in out.values()),
                "origin depends on pooling",
            )
    return out
