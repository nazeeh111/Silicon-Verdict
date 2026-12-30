"""Inverse design for a requested share of all input weight."""

from fractions import Fraction
from math import ceil

from . import audit, solve
from .records import ps, require


def threshold(candidates, p, budget, total, achieved):
    """Minimum preset cost at this error and greatest error inside this budget.

    These answer different questions. They may select different rosters.
    """
    keep = p.keep
    goal = Fraction(p.goal)
    need = ceil(goal * total)
    index = audit.inputs(candidates, p)
    base = solve.universe(candidates, p.grid, p.delivery)
    maximum = sum(w for _, w in base.values())
    free = solve.universe(candidates, p.grid, 0)
    limit = sum(w for _, w in free.values())
    result = {
        "target": str(goal),
        "required_weight": need,
        "met": achieved >= need,
        "unlimited_fraction": str(Fraction(maximum, total)),
        "perfect_delivery_unlimited_fraction": str(Fraction(limit, total)),
        "minimum_settings": None,
        "minimum_requests_fs": None,
        "greatest_delivery_fs": None,
        "at_limit_requests_fs": None,
    }
    if maximum >= need:
        upper = len(keep) + len(solve.cover(base, keep))
        # Search outwards so very small targets do not invoke a large intermediate budget.
        low, high = len(keep) - 1, len(keep)
        while high < upper and solve.solve(base, high, keep)[0] < need:
            low, high = high, min(upper, high + max(1, high - len(keep)))
        while high - low > 1:
            mid = (low + high) // 2
            if solve.solve(base, mid, keep)[0] >= need:
                high = mid
            else:
                low = mid
        value, points = solve.solve(base, high, keep)
        require(
            value >= need
            and len(points) == high
            and solve.score(base, points) == value
            and not audit.possible(base, high - 1, need, keep),
            "minimum cost witness",
        )
        result.update(minimum_settings=high, minimum_requests_fs=list(points))
    require(
        (
            result["minimum_settings"] is not None
            and (budget is None or result["minimum_settings"] <= budget)
        )
        == result["met"],
        "coverage and minimum resource disagree",
    )

    def capacity(jobs):
        return (
            sum(w for _, w in jobs.values())
            if budget is None
            else solve.solve(jobs, budget, keep)[0]
        )

    if limit >= need and capacity(free) >= need:
        left = 0
        right = 1 + max(
            min((b.high - b.low) // 2 for b in c.bounds)
            for c in candidates
            if c.trial.id in free
        )
        while right - left > 1:
            mid = (left + right) // 2
            jobs = solve.universe(candidates, p.grid, mid)
            if capacity(jobs) >= need:
                left = mid
            else:
                right = mid
        last = audit.eligible(index, p.grid, left)
        later = audit.eligible(index, p.grid, left + 1)
        value, points = solve.solve(last, budget, keep)
        cap = (
            len(keep) + sum(len(seq) for seq, _ in later.values())
            if budget is None
            else budget
        )
        require(
            value >= need
            and sum(audit.support(last, points).values()) == value
            and set(keep) <= set(points)
            and (budget is None or len(points) <= budget)
            and all(p.grid.clip(t, t) == (t, t) for t in points)
            and not audit.possible(later, cap, need, keep),
            "tolerance witness",
        )
        result.update(greatest_delivery_fs=left, at_limit_requests_fs=list(points))
    else:
        require(
            budget is not None
            and not audit.possible(free, budget, need, keep)
            or budget is None
            and limit < need,
            "incorrect no-solution report",
        )
    error = result["greatest_delivery_fs"]
    require(
        (error is not None and error >= p.delivery) == result["met"],
        "tolerance and goal disagree",
    )
    return result


def explain(result):
    target = result["target"]
    minimum = result["minimum_settings"]
    tolerance = result["greatest_delivery_fs"]
    status = "met" if result["met"] else "missed"
    lines = [f"Coverage goal {target} {status}."]
    if minimum is None:
        lines.append(
            f"More settings alone cannot help. The ceiling here is {result['unlimited_fraction']}."
        )
    else:
        times = " / ".join(map(ps, result["minimum_requests_fs"]))
        lines.append(
            f"Minimum cost at this error · {minimum} settings including retained ones ({times} ps)."
        )
    if tolerance is None:
        lines.append("Even perfect delivery misses the goal within this budget.")
        if Fraction(result["perfect_delivery_unlimited_fraction"]) < Fraction(target):
            lines.append(
                "At perfect delivery the unlimited ceiling is "
                + result["perfect_delivery_unlimited_fraction"]
                + "."
            )
    else:
        times = " / ".join(map(ps, result["at_limit_requests_fs"]))
        lines.append(
            f"The goal survives ±{ps(tolerance)} ps with the stated budget ({times} ps), then fails one fs later."
        )
    return " ".join(lines)
