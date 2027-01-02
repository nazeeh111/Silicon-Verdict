"""Conditional choice when an arbitrary common gain multiplies every reading."""

from fractions import Fraction as Q

from .data import require
from .meter import box, ceiling, factor


def interpret(p, ppm, values):
    # The residual gain g converts the supplied numbers to the units of
    # the timing model. C_i <= g*y_i <= f*C_i, all i with a reading.
    l, u = box(p)
    f = factor(ppm)
    names = p["names"]
    require(
        type(values) is dict and values and set(values) <= set(names),
        "supply at least one named reading",
    )
    y = {}
    for name, value in values.items():
        require(
            type(value) in (int, str) and Q(value) > 0, "positive readings required"
        )
        y[names.index(name)] = Q(value)
    a = max(l[i] / v for i, v in y.items())
    b = min(f * u[i] / v for i, v in y.items())
    require(a <= b, "no common conversion fits the evidence")
    # Over this interval the largest feasible numerator is the minimum
    # of a constant and a line, and the smallest denominator is the
    # maximum of a constant and a line. Endpoints and kinks suffice.
    cuts = {a, b} | {
        t for i, v in y.items() for t in (u[i] / v, f * l[i] / v) if a < t < b
    }

    def worst(i):
        best = Q(1)
        for g in cuts:
            high = min(u[i], g * y[i]) if i in y else u[i]
            for j in range(len(l)):
                if i == j:
                    continue
                low = max(l[j], g * y[j] / f) if j in y else l[j]
                best = max(best, high / low)
        return best

    ratios = [worst(i) for i in range(len(names))]
    # Independent analytic check. When both readings exist the gain
    # cancels in their ratio. Endpoint caps handle missing channels.
    for i in range(len(names)):
        bound = Q(1)
        for j in range(len(names)):
            if i == j:
                continue
            v = u[i] / l[j]
            if i in y:
                v = min(v, b * y[i] / l[j])
            if j in y:
                v = min(v, u[i] * f / (a * y[j]))
            if i in y and j in y:
                v = min(v, f * y[i] / y[j])
            bound = max(bound, v)
        require(bound == ratios[i], "gain calculations disagree")
    r, i = min((v, i) for i, v in enumerate(ratios))
    return {
        "choice": names[i],
        "conversion_interval": [str(a), str(b)],
        "conditional_ratio": str(r),
        "upper_ppm": ceiling(r * r),
        "every_choice": dict(zip(names, map(str, ratios), strict=True)),
    }
