"""Compare a fixed choice on both locations, including cost when signs are ambiguous."""

from collections import Counter
from fractions import Fraction
from itertools import combinations
from statistics import mean

from ..model import LANES, positive, require, screened_lanes
from ..study import BANKS, compare, usable_intervals

ARMS = ("direct", "conventional", "graph")


def decimals(values):
    return [float(v) for v in values]


def loss(costs, i):
    """Sharp regrets over the box of possible paired periods."""
    lo, hi = costs[i]
    others = [x for k, x in enumerate(costs) if k != i]
    return (
        lo / min(lo, min(x[1] for x in others)) - 1,
        hi / min(hi, min(x[0] for x in others)) - 1,
    )


def difference(costs, i, j):
    if i == j:
        return Fraction(0), Fraction(0)
    extrema = []
    for w, (minimum, _) in enumerate(costs):
        stop = min(b for a, b in costs)
        for v in {stop, *(lo for lo, hi in costs)}:
            if not minimum <= v <= stop:
                continue
            intervals = [
                (v, v) if k == w else (max(v, lo), hi)
                for k, (lo, hi) in enumerate(costs)
            ]
            a, b = intervals[i]
            c, d = intervals[j]
            extrema.extend([(a - d) / v, (b - c) / v])
    return (min(extrema), max(extrema))


def validate_periods(f):
    for key in ("periods_ps", "corrected_ps"):
        table = f.get(key)
        require(
            type(table) is dict
            and set(table) == set(map(str, LANES))
            and all(positive(x) for x in table.values()),
            "all periods must be finite and positive",
        )


def evaluate(f, r, index):
    validate_periods(f)
    bank = BANKS[index]
    samples = usable_intervals(r, screened_lanes(f))
    labels = [k for pair in bank for k in pair]
    periods = {
        name: {int(k): v for k, v in f[key].items()}
        for name, key in (("extracted", "periods_ps"), ("corrected", "corrected_ps"))
    }
    rank = {
        k: [max(stage[x] for x in pair) for pair in bank]
        for k, stage in periods.items()
    }
    picks = {k: min(range(len(v)), key=v.__getitem__) for k, v in rank.items()}
    picks.update({name: i for i, name in enumerate(ARMS)})
    comparisons = {}
    for name, predictions in periods.items():
        comparisons[name] = {
            ARMS[i] + "_vs_" + ARMS[j]: compare(predictions, samples, bank[i], bank[j])
            for i, j in combinations(range(3), 2)
        }
    ready = all(samples[k] is not None for k in labels)
    row = {
        "die": r["die_id"],
        "lab": r["lab"],
        "lot": r["lot"],
        "raw": r["run_sha256"],
        "setup": r["setup_sha256"],
        "task": f["task"][str(labels[0])],
        "lane_status": {str(k): r["status"][k] for k in labels},
        "lanes_ps": {str(k): samples[k] for k in labels},
        "modeled_pair_ps": rank,
        "sign_checks": comparisons,
        "eligible": ready,
        "choices": {k: ARMS[n] for k, n in picks.items()},
        "loss": None,
        "difference": None,
    }
    if ready:
        intervals = [
            tuple(
                max(Fraction(str(samples[lane][j])) for lane in copies) for j in (0, 1)
            )
            for copies in bank
        ]
        row["costs_ps"] = {k: decimals(x) for k, x in zip(ARMS, intervals, strict=True)}
        row["loss"] = {k: decimals(loss(intervals, n)) for k, n in picks.items()}
        row["difference"] = decimals(
            difference(intervals, picks["corrected"], picks["extracted"])
        )
    return row


def report(frozen, records, absent, published):
    validate_periods(frozen)
    require(
        len(records) + len(absent) == len(frozen["enrolled"]), "incomplete accounting"
    )
    pairs = [evaluate(frozen, r, i) for r in records for i in range(2)]
    groups = []
    for bank in BANKS:
        t = frozen["task"][str(bank[0][0])]
        cases = [x for x in pairs if x["task"] == t]
        valid = [s for s in cases if s["eligible"]]
        estimate = None
        if valid:

            def average(rows):
                return [mean(x["difference"][k] for x in rows) for k in range(2)]

            estimate = {
                "mean_corrected_minus_extracted_regret": average(valid),
                "leave_one_die_out": {
                    x["die"]: average([s for s in valid if s is not x]) for x in valid
                }
                if len(valid) > 1
                else None,
                "mean_regret": {
                    policy: [
                        mean(x["loss"][policy][i] for x in valid) for i in range(2)
                    ]
                    for policy in valid[0]["loss"]
                },
            }
        counts = {
            policy: {
                arm: dict(
                    Counter(s["sign_checks"][policy][arm]["status"] for s in cases)
                )
                for arm in (
                    "direct_vs_conventional",
                    "direct_vs_graph",
                    "conventional_vs_graph",
                )
            }
            for policy in ("extracted", "corrected")
        }
        groups.append(
            {
                "task": t,
                "expected": len(frozen["enrolled"]),
                "absent": len(absent),
                "unavailable": len(cases) - len(valid),
                "complete_cases": len(valid),
                "signs": counts,
                "conditional_on_complete_cases": estimate,
            }
        )
    return {
        "schema": "sv-two-vehicle-report-1",
        "evidence": "fixture"
        if frozen["evidence"] == "fixture"
        else "declared_asic_data",
        "independent_origin_verified": False,
        "authorizes_testing": False,
        "publishable_without_review": False,
        "published_sha256": published,
        "model_sha256": frozen["model_sha256"],
        "absent": absent,
        "tasks": groups,
        "records": pairs,
    }
