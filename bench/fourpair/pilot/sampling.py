"""Integer one-sided tolerance designs for a prespecified sample and policy menu."""

from fractions import Fraction
from functools import cache
from math import comb

from ...model import require

PLANS = (1, 4, 16)
CONTENT = (90, 95)
SCALE = 10**8
ALPHA_DEN = 20


def positive_count(n):
    return type(n) is int and n > 0


def specification(n, population, m):
    require(
        positive_count(n)
        and type(population) is int
        and population in CONTENT
        and type(m) is int
        and m in PLANS,
        "unknown enrollment, content or selection family",
    )


@cache
def qualifies(n, misses, population, m):
    """Is the (misses+1)-th largest value a valid upper tolerance limit?"""
    specification(n, population, m)
    require(type(misses) is int and 0 <= misses < n, "invalid number above the limit")
    p = Fraction(population, 100)
    a, b = p.numerator, p.denominator
    prob = sum(comb(n, k) * a ** (n - k) * (b - a) ** k for k in range(misses + 1))
    return ALPHA_DEN * m * prob <= b**n


def upper_index(n, population, m):
    """Index among increasing upper bounds, None when even the maximum fails."""
    specification(n, population, m)
    if not qualifies(n, 0, population, m):
        return None
    lo, hi = 0, n
    while hi > lo + 1:
        s = (lo + hi) // 2
        if qualifies(n, s, population, m):
            lo = s
        else:
            hi = s
    return n - 1 - lo


def minimum(misses, population, m):
    require(
        type(misses) is int and 0 <= misses <= 3,
        "planning table covers zero to three misses",
    )
    n = misses + 1
    while not qualifies(n, misses, population, m):
        n += 1
    return n


def best_floor(n, m):
    """Under IID sampling, guaranteed content if every device verifiably passes."""
    specification(n, 90, m)
    lo, hi = 0, SCALE
    target = SCALE**n
    while hi > lo + 1:
        trial = (lo + hi) // 2
        if trial**n * ALPHA_DEN * m <= target:
            lo = trial
        else:
            hi = trial
    return [lo, hi]


def evaluate(upper, population, m):
    """Extended real upper order statistic. Unknown is +infinity, never dropped."""
    require(
        all(x is None or (type(x) is int and x >= 0) for x in upper),
        "integer losses or unbounded required",
    )
    n = len(upper)
    index = upper_index(n, population, m)
    observed = sorted(x for x in upper if x is not None)
    if index is None:
        reason, value = "too_few_units", None
    elif index >= len(observed):
        reason, value = "unbounded", None
    else:
        reason, value = "finite_if_iid_and_joint_bounds_hold", observed[index]
    return {
        "rank_ascending": None if index is None else index + 1,
        "upper_fs": value,
        "status": reason,
        "units": n,
        "unknown": n - len(observed),
    }


def design():
    return {
        "schema": "sv-four-pilot-design-1",
        "interpretation": "conditional_planning_only",
        "confidence_percent": 95,
        "fabrication_approval": False,
        "physical_measurements": 0,
        "all_three_pass_content_scale": SCALE,
        "unit": "independent_draw_from_fixed_population",
        "families": [
            {
                "policy_count": m,
                "all_three_pass_content": best_floor(3, m),
                "one_unit_content": best_floor(1, m),
                "enrollment": [
                    {
                        "content_percent": p,
                        "minimum_units_for_0_through_3_misses": [
                            minimum(k, p, m) for k in range(4)
                        ],
                    }
                    for p in CONTENT
                ],
            }
            for m in PLANS
        ],
    }
