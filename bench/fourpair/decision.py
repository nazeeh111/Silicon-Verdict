"""Score paired launches without imputing a missing device or unresolved order."""

import math
from collections import Counter, defaultdict
from fractions import Fraction

from ..fourway import catalog, plan
from ..model import require
from . import independent, ranks


def average(terms):
    return sum(map(Fraction, terms), Fraction(0)) / len(terms)


def enclose(x, k):
    v = float(x)
    if (k == 0 and v > x) or (k == 1 and v < x):
        return math.nextafter(v, math.inf if k else -math.inf)
    return v


def rail_difference(left, right):
    # Exchanged minus original, after the run reader has subtracted clocked
    # idle. These contrasts concern the enabled pair of copies on one rail.
    if left is None or right is None:
        require(left is right, "unpaired rail channel")
        return None
    require(len(left) == len(right) > 0, "rail repetitions")
    return {
        m: [
            enclose(
                average([r[m][k] for r in right])
                - average([r[m][1 - k] for r in left]),
                k,
            )
            for k in (0, 1)
        ]
        for m in catalog.NAMES
    }


def evaluate(left, right):
    data = (left, right)
    result = {
        "forecasts": [v["forecast"] for v in data],
        "endpoint_decisions": [v["status"] for v in data],
        "lanes": [v["lanes"] for v in data],
        "method_ps": [v["method_ps"] for v in data],
        "status": "unresolved",
    }
    if not all(item["forecast"]["passed"] for item in data):
        result["status"] = "screened"
        return result
    boxes = [ranks.fs_box(v["method_ps"]) for v in data]
    if None in boxes:
        return result
    joint = ranks.compare(*boxes)
    independent.verify(*boxes, joint)
    picks = [catalog.NAMES.index(v["forecast"]["pick"]) for v in data]
    regrets = [ranks.fixed_regret(box, i) for box, i in zip(boxes, picks, strict=True)]
    result.update(
        status="bounded",
        method_boxes_fs=boxes,
        forecast_switch=picks[0] != picks[1],
        forecast_total_excess_fs=[sum(z) for z in zip(*regrets, strict=True)],
        joint=joint,
    )
    return result


def paired(block, tag, results, summaries):
    first, second = [block["runs"][mode] for mode in catalog.LAYOUTS]
    vector = catalog.read()["vectors"][tag]
    row = {
        "lab": block["lab"],
        "lot": block["lot"],
        "device": block["die"],
        "condition": block["condition"],
        "runs": [first, second],
        "key": tag,
        "group": vector["group"],
        "bit_index": vector["bit"],
        "coverage": [results[run]["kind"] for run in (first, second)],
        "rail_exchanged_minus_original_pj": None,
    }
    if first not in summaries or second not in summaries:
        for endpoint in plan.ENDPOINTS:
            row[endpoint] = {"status": "unpaired"}
        return row
    a, b = (summaries[key][tag] for key in (first, second))
    row["collateral_samples"] = [a["collateral_samples"], b["collateral_samples"]]
    row["rail_exchanged_minus_original_pj"] = rail_difference(
        a["two_copies_minus_idle_pj"], b["two_copies_minus_idle_pj"]
    )
    for endpoint in plan.ENDPOINTS:
        row[endpoint] = evaluate(a[endpoint], b[endpoint])
    return row


def summarize(entries):
    """Finite enrolled population, including unknown switches for unavailable rows."""
    status = Counter(x["status"] for x in entries)
    counts = Counter()
    lower = upper = forced = possible = 0
    for row in entries:
        if row["status"] != "bounded":
            upper += 6
            possible += 1
            continue
        possibilities = row["joint"]["winner_change"]
        counts["|".join(possibilities)] += 1
        forced += int(possibilities == ["switch"])
        possible += int("switch" in possibilities)
        changes = row["joint"]["strict_reversal_counts"]
        lower += min(changes)
        upper += max(changes)
    return {
        "enrolled": len(entries),
        "status": dict(status),
        "bounded_winner_relations": dict(counts),
        "strict_winner_switches": [forced, possible],
        "strict_reversed_pairs": [lower, upper],
        "planned_method_pairs": 6 * len(entries),
    }


def report(roster, outcomes, end, summaries):
    rows = []
    cohort = defaultdict(list)
    for block in roster["blocks"]:
        for tag in roster["selected"]:
            row = paired(block, tag, outcomes["runs"], summaries)
            rows.append(row)
            cohort[block["condition"], tag].append(row)
    groups = []
    for (condition, tag), members in sorted(cohort.items()):
        require(
            len(members)
            == roster["devices"]
            == len({(r["lot"], r["device"]) for r in members}),
            "device coverage",
        )
        groups.append(
            {
                "condition": condition,
                "key": tag,
                "group": members[0]["group"],
                **{k: summarize([r[k] for r in members]) for k in plan.ENDPOINTS},
            }
        )
    return {
        "schema": "sv-four-pair-score-1",
        "source": roster["source"],
        "origin_verified": False,
        "physical_admission": False,
        "authorizes_operation": False,
        "eligible_for_training": False,
        "roster": outcomes["roster"],
        "outcomes": end,
        "layouts": list(catalog.LAYOUTS),
        "devices": roster["devices"],
        "run_status": dict(Counter(v["kind"] for v in outcomes["runs"].values())),
        "rows": rows,
        "by_condition_and_probe": groups,
    }
