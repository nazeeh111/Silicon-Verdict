"""Compare pre-published signs to integrated setup requirements.

One record per candidate and logical copy. Signs use first minus second.
The maximum and the stable-side predicate have separate outputs.
"""

from collections import Counter

from manufacturing.comparison import CORNERS
from manufacturing.records import require

from . import panel


def selection(periods):
    require(
        len(periods) == 2 and all(type(v) is int and v > 0 for v in periods),
        "bad periods",
    )
    return panel.role(*periods)


def penalty(periods, choice):
    require(choice in ("first", "second", "tie", "withheld"), "bad prediction")
    return (
        None
        if choice in ("tie", "withheld")
        else periods[choice == "second"] - min(periods)
    )


def relation(a, b):
    require(
        a in ("first", "second", "tie", "withheld")
        and b in ("first", "second", "tie", "withheld"),
        "unknown order",
    )
    if "withheld" in (a, b):
        return "withheld"
    if "tie" in (a, b):
        return "tie"
    return "same" if a == b else "reversed"


def pair(order, periods, ceiling):
    label = selection(periods)
    delta = periods[0] - periods[1]
    return {
        "periods_fs": periods,
        "delta_fs": delta,
        "order": label,
        "separation_fs": abs(delta),
        "ceiling_fs": ceiling,
        "control_margin_fs": min(periods) - ceiling,
        "agreement": {k: relation(v, label) for k, v in order.items()},
        "loss_fs": {k: penalty(periods, v) for k, v in order.items()},
    }


def compare_arm(arm, job, isolated, studies):
    require(
        all(isolated[k] == job[k] for k in ("task", "methods", "sha256")),
        "forecast mismatch",
    )
    base = isolated["cost_fs"]
    known = None not in base
    pred = isolated["predicted"]
    require(pred == (selection(base) if known else "withheld"), "wrong earlier target")
    forecasts = {**job["order"], "isolated": pred}
    for k, v in job["cost"].items():
        require(forecasts[k] == panel.role(*v), "changed preliminary forecast")
    earlier = {k: (penalty(base, v) if known else None) for k, v in forecasts.items()}
    records = {}
    decisions = []
    locations = []
    for layout in panel.SIDES:
        data = studies[layout]
        require(
            data["side"] == layout and data["approved"] is data["physical"] is False,
            "study identity",
        )
        corner = {}
        for view in CORNERS:
            result = data["corners"][view]
            ceiling = result["ceiling_fs"]
            require(
                ceiling == max(result["reference_fs"].values()) > 0, "reference ceiling"
            )
            members = data["assembly"]
            copies = []
            for idx in (1, 2):
                ids = []
                for pos, tag in enumerate(("first", "second")):
                    (lane,) = [
                        int(k)
                        for k, row in members.items()
                        if row["arm"] == arm
                        and row["copy"] == idx
                        and row["role"] == tag
                    ]
                    require(
                        members[str(lane)]["sha256"] == job["sha256"][pos], "wrong role"
                    )
                    ids.append(lane)
                values = [result["bank_fs"][str(n)] for n in ids]
                scope = data["paths"]["limiting"][arm][view]
                counts = [scope["lanes"][str(n)]["count"] for n in ids]
                comparison = {
                    **pair(forecasts, values, ceiling),
                    "lanes": ids,
                    "copy": idx,
                    "stable_word_counts": counts,
                }
                decisions.append(comparison)
                copies.append(comparison)
            worst = [max(c["periods_fs"][i] for c in copies) for i in range(2)]
            q = pair(forecasts, worst, ceiling)
            corner[view] = {
                **q,
                "common_words": scope["common"]["count"],
                "copies": copies,
                "change_in_loss_fs": {
                    k: (v - earlier[k] if earlier[k] is not None else None)
                    for k, v in q["loss_fs"].items()
                },
            }
            if view == "tt":
                locations.append(q["order"])
        records[layout] = corner
    signs = {x["order"] for x in decisions}
    gap = min(x["separation_fs"] for x in decisions)
    room = min(x["control_margin_fs"] for x in decisions)
    sign = next(iter(signs)) if len(signs) == 1 and "tie" not in signs else "unresolved"
    clear = sign != "unresolved" and min(gap, room) > 50_000
    require(len(decisions) == 12, "incomplete comparator panel")
    return {
        "task": job["task"],
        "methods": job["methods"],
        "forecast": forecasts,
        "isolated_loss_fs": earlier,
        "designs": records,
        "assignment_change": relation(*locations),
        "every_direction": sign,
        "least_separation_fs": gap,
        "least_control_margin_fs": room,
        "radius_25_ps": sign if clear else "withheld",
        "qualified_limiting_rows": sum(
            n > 0 for trial in decisions for n in trial["stable_word_counts"]
        ),
        "limiting_rows": 2 * len(decisions),
    }


def evaluate(doc, isolated, studies):
    require(set(studies) == set(panel.SIDES), "missing design")
    for side, data in studies.items():
        actual = {str(k): v for k, v in panel.assignments(doc["arms"], side).items()}
        require(data["assembly"] == actual, "changed lane positions")
    comparisons = {
        key: compare_arm(key, doc["arms"][key], isolated["questions"][key], studies)
        for key in panel.ARMS
    }
    total = {}
    for label in ("isolated", "route_ps", "mapped_fs", "ticks", "learned_log_ppm"):
        counts = Counter(
            d["tt"]["agreement"][label]
            for question in comparisons.values()
            if label in question["forecast"]
            for d in question["designs"].values()
        )
        total[label] = {
            **{k: counts[k] for k in ("same", "reversed", "tie", "withheld")},
            "number_of_pairs": sum(counts.values()),
        }
    return {
        "schema": "sv-integration-results-1",
        "physical": False,
        "approved": False,
        "evidence": "integrated_setup_estimates",
        "comparisons": comparisons,
        "primary_per_assignment": total,
        "strict_assignment_reversals": sum(
            v["assignment_change"] == "reversed" for v in comparisons.values()
        ),
    }
