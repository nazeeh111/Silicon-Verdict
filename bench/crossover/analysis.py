"""Condition on command and die. Separate forecasts, captured signs and rail energy."""

from collections import Counter, defaultdict
from itertools import combinations

from ..model import require
from ..panels.estimates import STRICT, interval, sensitivity
from .roster import ORDER, rail_protocol


def subtract(a, b):
    if a is None or b is None:
        return None
    return [a[0] - b[1], a[1] - b[0]]


def energy(run, tag):
    """Cancel the same idle integral algebraically before bounding a contrast."""
    item = run["summary"][tag]
    rows = item["two_copies_minus_clocked_idle_pj"]
    if rows is None:
        return None
    active = defaultdict(dict)
    for x in run["events"]:
        kind, label, repetition, _ = x["event"]
        if label == tag and kind in ("first", "second", "idle"):
            active[repetition][kind] = x["rail_pj"]
    require(set(active) == set(range(len(rows))), "unpaired repetitions")
    differences = []
    for repeat, values in active.items():
        require(set(values) == {"first", "second", "idle"}, "unmatched baseline")
        for state, method in zip(("first", "second"), item["methods"], strict=True):
            require(
                subtract(values[state], values["idle"]) == rows[repeat][method],
                "energy reconstruction",
            )
        differences.append(subtract(values["first"], values["second"]))
    return {
        "active_minus_idle_pj": {
            method: interval([r[method] for r in rows]) for method in item["methods"]
        },
        "first_minus_second_pj": interval(differences),
        "triplets": len(differences),
    }


def response(plan, tag, record):
    arm = plan["profile"]["arms"][tag]
    forecast = (
        plan["exposure"]["screens"][tag]
        if plan["exposure"]
        else {"winner": 0, "passed": True}
    )
    choice = arm["methods"][forecast["winner"]]
    row = {
        "run": plan["run_id"],
        "layout": plan["layout"],
        "eligible": forecast["passed"],
        "forecast": choice,
        "observed": None,
        "observed_gap_ps": None,
        "worst_copy_regret_ps": None,
        "rail": None,
        "rail_protocol": rail_protocol(plan),
        "status": record["kind"],
    }
    if record["kind"] != "complete":
        return row
    data = record["data"]
    out = data["summary"][tag]
    require(
        out["forecast"] == choice
        and out["screen"]["passed"] is row["eligible"]
        and out["methods"] == arm["methods"],
        "source changed",
    )
    row.update(
        status=out["status"],
        rail=energy(data, tag),
        collateral=out["samples_with_collateral"],
        lane_intervals_ps=out["thresholds_ps"],
        word_intervals_ps=out["word_diagnostic"]["thresholds_ps"],
    )
    if row["eligible"]:
        if row["status"] in STRICT:
            row["observed"] = arm["methods"][
                forecast["winner"] ^ int(out["status"] == "reverses")
            ]
        d = out["worst_copy"]
        row["worst_copy_regret_ps"] = d["regret_ps"]
        if d["thresholds_ps"] is not None:
            row["observed_gap_ps"] = subtract(*d["thresholds_ps"])
    return row


def matched(a, b):
    """Status is defined relative to a *fixed* label across the two layouts."""
    forecast = a["forecast"] != b["forecast"]
    both = a["eligible"] and b["eligible"]
    left, right = a["observed"], b["observed"]
    actual = left != right if both and left and right else None
    return {
        "eligible": both,
        "predicted_switch": forecast,
        "observed_switch": actual,
        "transition": (
            "screened"
            if not both
            else "unresolved"
            if actual is None
            else "switch"
            if actual
            else "same"
        ),
        "prediction": None
        if actual is None
        else "agrees"
        if actual == forecast
        else "reverses",
        "change_in_worst_copy_gap_ps": subtract(
            b["observed_gap_ps"], a["observed_gap_ps"]
        ),
    }


def compare(block, plans, records):
    a, b = (block["runs"][k] for k in ORDER)
    for tag in plans[a]["selected"]:
        responses = [response(plans[key], tag, records[key]) for key in (a, b)]
        outcome = matched(*responses)
        arm = plans[a]["profile"]["arms"][tag]
        cohort = (
            arm["group"]
            if arm["group"] != "transfer"
            else ("target" if tag.endswith("-target") else "reference")
        )
        yield {
            **{key: block[key] for key in ("lab", "lot", "die", "condition", "family")},
            "tag": tag,
            "arm": cohort,
            "methods": arm["methods"],
            "first_layout": plans[block["sequence"][0]]["layout"],
            **dict(zip(ORDER, responses, strict=True)),
            **outcome,
        }


def rate(rows, value):
    """Reuse the die-stratified estimator, giving it a binary counted outcome."""
    events = []
    for entry in rows:
        eligible, flag = value(entry)
        events.append(
            {
                **{k: entry[k] for k in ("lot", "lab", "die")},
                "eligible": eligible,
                "status": "unresolved"
                if flag is None
                else "reverses"
                if flag
                else "agrees",
            }
        )
    answer = sensitivity(events)
    # Do not present every counted event as a forecast reversal.
    for summary in [answer, *answer["leave_one_out"]]:
        summary["count"] = summary.pop("reversals")
    return answer


def per_layout(rows, name):
    sample = [r[name] for r in rows]
    costs = [
        v["worst_copy_regret_ps"]
        for v in sample
        if v["worst_copy_regret_ps"] is not None
    ]
    reference = sample[0]["rail_protocol"]
    require(
        all(v["rail_protocol"] == reference for v in sample),
        "incompatible rail records",
    )
    paired = [v["rail"]["first_minus_second_pj"] for v in sample if v["rail"]]

    def error(row):
        v = row[name]
        return v["eligible"], v["status"] == "reverses" if v["observed"] else None

    return {
        "status": dict(Counter(v["status"] for v in sample)),
        "forecast_error": rate(rows, error),
        "regret_count": len(costs),
        "mean_worst_copy_regret_ps": interval(costs),
        "rail_protocol": reference,
        "rail_count": len(paired),
        "mean_enabled_difference_pj": interval(paired),
    }


def aggregate(rows):
    grouped = defaultdict(list)
    pairs = defaultdict(dict)
    for row in rows:
        group = (row["family"], row["arm"])
        grouped[group + (row["condition"],)].append(row)
        key = group + tuple(row[k] for k in ("lot", "lab", "die", "tag"))
        cells = pairs[key]
        require(row["condition"] not in cells, "duplicate sample")
        cells[row["condition"]] = row
    summaries = []
    for (family, arm, condition), batch in sorted(grouped.items()):
        gaps = [
            x["change_in_worst_copy_gap_ps"]
            for x in batch
            if x["change_in_worst_copy_gap_ps"] is not None
        ]
        summaries.append(
            {
                "family": family,
                "arm": arm,
                "condition": condition,
                "commands": len({x["tag"] for x in batch}),
                "planned": len(batch),
                "transition": dict(Counter(x["transition"] for x in batch)),
                "by_first_layout": {
                    mode: dict(
                        Counter(
                            x["transition"] for x in batch if x["first_layout"] == mode
                        )
                    )
                    for mode in ORDER
                },
                "assignment_switch": rate(
                    batch, lambda r: (r["eligible"], r["observed_switch"])
                ),
                "switch_prediction_error": rate(
                    batch,
                    lambda r: (
                        r["eligible"],
                        None
                        if r["prediction"] is None
                        else r["prediction"] == "reverses",
                    ),
                ),
                "estimable_gap_changes": len(gaps),
                "mean_change_in_worst_copy_gap_ps": interval(gaps),
                **{mode: per_layout(batch, mode) for mode in ORDER},
            }
        )
    env = defaultdict(list)
    for (family, arm, *_), cells in pairs.items():
        for a, b in combinations(sorted(cells), 2):
            for layout in ORDER:
                first, second = (cells[k][layout] for k in (a, b))
                result = matched(first, second)
                ids = {k: cells[a][k] for k in ("lab", "lot", "die")}
                env[family, arm, a, b, layout].append({**ids, **result})
    contrasts = []
    for (family, arm, a, b, layout), batch in sorted(env.items()):
        gaps = [
            x["change_in_worst_copy_gap_ps"]
            for x in batch
            if x["change_in_worst_copy_gap_ps"] is not None
        ]
        contrasts.append(
            {
                "family": family,
                "arm": arm,
                "a": a,
                "b": b,
                "layout": layout,
                "transition": dict(Counter(x["transition"] for x in batch)),
                "condition_switch": rate(
                    batch, lambda x: (x["eligible"], x["observed_switch"])
                ),
                "estimable_gap_changes": len(gaps),
                "mean_change_in_worst_copy_gap_ps": interval(gaps),
            }
        )
    return summaries, contrasts


def interaction(rows):
    """Pair the binary assignment response across conditions on the same die and command."""
    groups = defaultdict(dict)
    for row in rows:
        key = tuple(row[x] for x in ("family", "arm", "lab", "lot", "die", "tag"))
        require(row["condition"] not in groups[key], "duplicate paired condition")
        groups[key][row["condition"]] = row
    pairs = defaultdict(list)
    for (family, arm, lab, lot, die, _), cells in sorted(groups.items()):
        for a, b in combinations(sorted(cells), 2):
            x, y = cells[a], cells[b]
            pairs[family, arm, a, b].append(
                {
                    "lab": lab,
                    "lot": lot,
                    "die": die,
                    "eligible": x["eligible"] and y["eligible"],
                    "a": x["observed_switch"],
                    "b": y["observed_switch"],
                }
            )
    out = []
    for (family, arm, a, b), batch in sorted(pairs.items()):
        eligible = [x for x in batch if x["eligible"]]
        common = [x for x in eligible if None not in (x["a"], x["b"])]
        tally = Counter((x["a"], x["b"]) for x in common)

        def change(item):
            known = None not in (item["a"], item["b"])
            return item["eligible"], item["a"] != item["b"] if known else None

        def bounds(v):
            return [0, 1] if v is None else [int(v), int(v)]

        out.append(
            {
                "family": family,
                "arm": arm,
                "a": a,
                "b": b,
                "planned": len(batch),
                "status_change": rate(batch, change),
                "both_switch": tally[True, True],
                "neither_switch": tally[False, False],
                "a_only": tally[True, False],
                "b_only": tally[False, True],
                "paired_difference": (tally[False, True] - tally[True, False])
                / len(common)
                if common
                else None,
                "all_eligible_difference_bounds": interval(
                    [subtract(bounds(x["b"]), bounds(x["a"])) for x in eligible]
                ),
            }
        )
    return out
