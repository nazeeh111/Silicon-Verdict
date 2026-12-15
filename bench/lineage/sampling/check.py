"""Second calculation by intersecting bands around integer sample times."""

import json

from manufacturing.records import digest, require

from . import screen


def ceil(a, b):
    q, r = divmod(a, b)
    return q + int(r != 0)


def intersection(line, rate, radius, grid, total, jitter, u):
    """Return the first possible target without enumerating clock settings.

    All bounds in the inner calculation are multiplied by rate (MSa/s).
    A pair of sample indices must bracket the entire commanded separation
    range with both extreme sample times close enough to the target.
    """
    unit = 2_000_000_000
    limit = (radius - u) * rate - (total - 1) * unit
    j = jitter * rate
    if line["hold"] <= radius or limit < j:
        return None
    # Strict on integer half-fs edge inequalities, closed on the scope test.
    lower = (line["start"] + radius + 1) * rate
    upper = (line["stop"] - radius - 1) * rate
    fixed = line["fixed"] * rate
    if not grid:
        lower = max(lower, fixed)
        upper = min(upper, fixed)
    if lower > upper:
        return None
    stride = (grid or 1) * rate
    best = None
    for first in range(ceil(lower - limit, unit), (upper - j) // unit + 1):
        a = max(lower, first * unit + j)
        b = min(upper, first * unit + limit)
        for second in range(ceil(a + j, unit), (b + limit) // unit + 1):
            lo = max(a, second * unit - limit)
            hi = min(b, second * unit - j)
            smallest = ceil(lo, stride) * stride
            largest = (hi // stride) * stride
            if smallest > largest:
                continue
            for requested in (fixed // stride * stride, ceil(fixed, stride) * stride):
                x = min(largest, max(smallest, requested))
                candidate = (abs(fixed - x), x)
                if best is None or candidate < best:
                    best = candidate
    return best[1] // rate if best is not None else None


def selected(lines, rate, radius, step, total):
    matches = {
        k: intersection(item, rate, radius, step, total, 4000, 6000)
        for k, item in lines.items()
    }
    return {k: p for k, p in matches.items() if p is not None}


def verify(doc):
    require(
        set(doc["scenarios"]) == set(screen.TESTS)
        and doc["jitter"] == 4000
        and doc["u"] == 6000
        and doc["physical"] is doc["approved"] is False
        and doc["decision"] == "HOLD",
        "wrong scenario",
    )
    checks = 0
    for name, trial in doc["scenarios"].items():
        radius, step = trial["radius"], trial["step"]
        lines = doc["windows"][trial["models"]]
        require(
            len(lines) == 6
            and (trial["models"], radius, step) == screen.TESTS[name]
            and set(trial["reader"]) == {"clear", "single", "both"},
            "coverage",
        )
        for label, total in (("clear", 2), ("single", 3), ("both", 4)):
            summary = trial["reader"][label]
            table = summary["counts_from_one_gsa"]
            cap = ceil(total * 2_000_000_000, radius - 10_000)
            require(
                cap == summary["period_independent_sufficient_msa"]
                and len(table) == ceil(cap, 1000),
                "truncated rate range",
            )
            successes = []
            failed = []
            first = None
            for gsa, count in enumerate(table, 1):
                got = selected(lines, gsa * 1000, radius, step, total)
                require(len(got) == count, "different integer-rate census")
                checks += len(lines)
                if count == 6:
                    successes.append(gsa)
                    if first is None:
                        first = got
                else:
                    failed.append(gsa)
            record = summary["minimum_witness"]
            if successes:
                require(
                    successes[0] == summary["min_integer_gsa"]
                    and record["choices"] == first
                    and record["rate_msa"] == successes[0] * 1000
                    and summary["missed_after_first"]
                    == [f for f in failed if f > successes[0]]
                    and summary["all_integers_from_gsa"] == max(failed, default=0) + 1
                    and successes[-1] == len(table),
                    "wrong rate claim",
                )
            else:
                require(
                    record
                    is summary["min_integer_gsa"]
                    is summary["all_integers_from_gsa"]
                    is None
                    and bool(trial["blocked"]),
                    "unjustified absence of a solution",
                )
            for rate in screen.DISPLAY:
                extra = summary["illustrations"][str(rate)]
                require(
                    extra["choices"] == selected(lines, rate, radius, step, total)
                    and extra["count"] == len(extra["choices"]),
                    "different illustrated target",
                )
                checks += len(lines)
    return checks


def main():
    raw = screen.OUTPUT.read_bytes()
    require(digest(raw) == screen.EXPECTED, "different sample screen")
    print(verify(json.loads(raw)), "setting and rate comparisons match. HOLD")


if __name__ == "__main__":
    main()
