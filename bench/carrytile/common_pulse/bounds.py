"""Exact difference of two positive minimum passing periods.

The observation tuple is (lower_fs, upper_fs, direct_failed, neural_failed).
An unbounded endpoint is None. Both finite endpoints of every returned
difference interval are open. No unverified telemetry is accepted by the CLI.
"""

from fractions import Fraction
from itertools import product


def validate(observations, radius):
    if type(radius) is not int or radius < 0 or not observations:
        raise ValueError("nonnegative integer lane tolerance and observations required")
    for a, b, d, n in observations:
        if (
            type(a) not in (int, Fraction)
            or type(b) not in (int, Fraction)
            or not 0 < a <= b
            or type(d) is not bool
            or type(n) is not bool
        ):
            raise ValueError("invalid observation")


def smaller(x, y):
    if x is None:
        return y
    return min(x, y)


def project(observations, radius=0, shared=True):
    """Eliminate each period variable by matching all of its lower/upper bounds."""
    validate(observations, radius)
    lower = [0, 0]
    upper = [None, None]
    direct_slower = neural_slower = False
    for left, right, direct, neural in observations:
        for i, failed in enumerate((direct, neural)):
            if failed:
                lower[i] = max(lower[i], left - radius)
            else:
                upper[i] = smaller(upper[i], right + radius)
        if shared and direct != neural:
            direct_slower |= direct
            neural_slower |= neural
    if any(h is not None and h <= l for l, h in zip(lower, upper, strict=True)):
        return None
    lo = None if upper[1] is None else lower[0] - upper[1]
    hi = None if upper[0] is None else upper[0] - lower[1]
    if direct_slower:
        lo = max(lo, -2 * radius)
    if neural_slower:
        hi = min(hi, 2 * radius)
    if lo is not None and hi is not None and hi <= lo:
        return None
    return lo, hi


def constraints(observations, radius, shared):
    """Independently retain the pulse variables in a difference-constraint graph.

    An edge (a,b,c,k) means b-a <= c, strictly when k is negative.
    The second distance coordinate counts strict edges with negative sign.
    This catches strict cycles of weight zero, including a forced tie.
    """
    validate(observations, radius)
    # Node 0 is the fixed origin, 1 and 2 are the two thresholds.
    edges = [(1, 0, 0, -1), (2, 0, 0, -1)]
    size = 3
    for left, right, direct, neural in observations:
        for i, failed in enumerate((direct, neural)):
            if not shared or not i:
                pulse = size
                size += 1
                edges.extend(((0, pulse, right, 0), (pulse, 0, -left, 0)))
            if failed:
                edges.append((i + 1, pulse, radius, -1))
            else:
                edges.append((pulse, i + 1, radius, 0))

    def paths(source):
        dist = [(0, 0) if source is None or v == source else None for v in range(size)]
        # Every simple walk alternates pulse nodes and at most three other
        # vertices, except the two positivity edges. It has at most six edges.
        for _ in range(min(size, 7)):
            changed = False
            for a, b, c, k in edges:
                if dist[a] is None:
                    continue
                candidate = (dist[a][0] + c, dist[a][1] + k)
                if dist[b] is None or candidate < dist[b]:
                    dist[b] = candidate
                    changed = True
            if not changed:
                return dist
        return None

    if paths(None) is None:
        return None
    bounds = [paths(start)[end] for start, end in ((1, 2), (2, 1))]
    if any(v is not None and v[1] >= 0 for v in bounds):
        raise ArithmeticError("finite difference limit unexpectedly closed")
    return (
        None if bounds[0] is None else -bounds[0][0],
        None if bounds[1] is None else bounds[1][0],
    )


def sign(interval):
    """Direction is strict even when zero is an unattained endpoint."""
    if interval is None:
        return None
    low, high = interval
    if low is not None and low >= 0:
        return 1
    if high is not None and high <= 0:
        return -1
    return None


def penalty(interval, prediction):
    """Infimum and supremum of the cost of choosing the predicted faster method."""
    if interval is None or prediction not in (-1, 1):
        return None
    low, high = interval
    if prediction == 1:
        low, high = (None if high is None else -high), (None if low is None else -low)
    return max(0, low or 0), None if high is None else max(0, high)


def describe(interval, prediction):
    if interval is None:
        return {"state": "incompatible", "order": None}
    order = sign(interval)
    decision = "unresolved" if order is None else "resolved"
    if order and prediction in (-1, 1):
        decision = "agreement" if order == prediction else "reversal"

    def exact(pair):
        return [str(v) if v is not None else None for v in pair] if pair else None

    return {
        "state": decision,
        "order": order,
        "open_direct_minus_neural_fs": exact(interval),
        "penalty_inf_sup_fs": exact(penalty(interval, prediction)),
    }


def compare(observations, prediction):
    cases = {}
    for radius, shared in product((0, 1, 25000, 100000), (False, True)):
        limit = project(observations, radius, shared)
        if limit != constraints(observations, radius, shared):
            raise ArithmeticError("independent pulse projection disagreement")
        cases.setdefault(str(radius), {})["shared" if shared else "separate"] = describe(
            limit, prediction
        )
    return cases
