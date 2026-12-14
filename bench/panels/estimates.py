"""Preserve the sampling strata, missingness, pairing and die-level dependence."""

import random
from collections import Counter, defaultdict
from itertools import combinations
from statistics import mean

from ..model import require

STRICT = ("agrees", "reverses")
REPEATS = 5000


def interval(rows):
    """Mean bounds conditional on the specified estimable rows."""
    return [mean(x) for x in zip(*rows, strict=True)] if rows else None


def identify(r, n, e):
    """Partial identification under arbitrary unresolved outcomes."""
    require(0 <= r <= n <= e, "tally")
    return {
        "resolved": n,
        "eligible": e,
        "reversals": r,
        "among_resolved": r / n if n else None,
        "all_eligible_bounds": [r / e, (r + e - n) / e] if e else None,
    }


def sensitivity(rows):
    """Retain whole-device counts when leaving a die out or drawing it again."""
    blocks = defaultdict(lambda: [0, 0, 0])
    for row in rows:
        group = blocks[row["lot"], row["lab"], row["die"]]
        group[0] += row["status"] == "reverses"
        group[1] += row["status"] in STRICT
        group[2] += row["eligible"]
    totals = tuple(map(sum, zip(*blocks.values(), strict=True)))
    result = identify(*totals)
    result.update(
        devices=len(blocks), leave_one_out=[], bootstrap_95=None, unresolved_draws=None
    )
    strata = defaultdict(list)
    for (lot, lab, die), data in sorted(blocks.items()):
        reduced = identify(*(x - y for x, y in zip(totals, data, strict=True)))
        result["leave_one_out"].append(dict(reduced, lot=lot, lab=lab, die=die))
        strata[lot, lab].append(data)
    if not strata or any(
        sum(n > 0 for _, n, _ in group) < 5 for group in strata.values()
    ):
        return result
    rng = random.Random(329144)
    valid = []
    for _ in range(REPEATS):
        r, n = 0, 0
        for group in strata.values():
            for a, b, _ in rng.choices(group, k=len(group)):
                r += a
                n += b
        if n:
            valid.append(r / n)
    result["unresolved_draws"] = REPEATS - len(valid)
    if len(valid) >= 0.95 * REPEATS:
        valid.sort()
        result["bootstrap_95"] = [
            valid[int((len(valid) - 1) * q)] for q in (0.025, 0.975)
        ]
    return result


def crossed(a, b):
    """Compare physical winner identities. Forecast changes are a different event."""
    require(
        a["methods"] == b["methods"]
        and all(a[k] == b[k] for k in ("die", "lot", "lab", "tag"))
        and a["condition"] != b["condition"],
        "unmatched operating conditions",
    )
    if a["status"] not in STRICT or b["status"] not in STRICT:
        return "unresolved"

    def winning(row):
        return row["methods"][
            row["methods"].index(row["forecast"]) ^ int(row["status"] == "reverses")
        ]

    return "switches" if winning(a) != winning(b) else "same"


def estimate(rows):
    by_cell = defaultdict(list)
    repeats = defaultdict(dict)
    group_names = ("task", "witness", "first", "second")
    for row in rows:
        group = (row["task"], row["witness"], *row["methods"])
        cell = (row["lot"], row["lab"], row["die"], row["tag"], *group)
        condition = row["condition"]
        require(condition not in repeats[cell], "duplicate response")
        repeats[cell][condition] = row
        by_cell[(*group, condition)].append(row)
    output = []
    for key, sample in sorted(by_cell.items()):
        estimates = [r["regret_ps"] for r in sample if r["regret_ps"] is not None]
        tally = Counter(r["status"] for r in sample)
        codes = Counter(t for r in sample for t in r["copy_quality"])
        output.append(
            {
                **dict(zip((*group_names, "condition"), key, strict=True)),
                "planned": len(sample),
                "outcomes": dict(tally),
                "copy_intervals": dict(codes),
                "primary": sensitivity(sample),
                "mean_worst_copy_regret_ps": interval(estimates),
                "estimable_regret": len(estimates),
                "worst_copy": dict(Counter(r["worst_copy"] for r in sample)),
            }
        )
    across = defaultdict(Counter)
    for (lot, lab, die, tag, *group), cases in sorted(repeats.items()):
        for a, b in combinations(sorted(cases), 2):
            across[(*group, a, b)][crossed(cases[a], cases[b])] += 1
    shifts = [
        {
            **dict(zip((*group_names, "condition_a", "condition_b"), key, strict=True)),
            "outcomes": dict(freq),
            "planned": sum(freq.values()),
        }
        for key, freq in sorted(across.items())
    ]
    return {"strata": output, "within_device": shifts}
