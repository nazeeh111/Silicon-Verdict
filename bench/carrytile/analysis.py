"""Compute paired single-device timing brackets without converting a tap bitmap to time."""

from collections import Counter, defaultdict
from itertools import pairwise
from statistics import fmean

from bench.model import digest, require

from .protocol import BRANCHES, COMPLEMENT, canonical


def interval(rows, lane, endpoint):
    """Fail at measured period p suggests a threshold above p, success at or below p.

    The model assumes a single deterministic transition. Preserve the series
    and abstain if a level mixes outcomes or the sweep contradicts monotonicity.
    """
    require(rows and endpoint in ("word", "selected") and lane in (0, 1), "endpoint")
    groups = defaultdict(list)
    for row in rows:
        error = (
            bool(row["word_xor"][lane])
            if endpoint == "word"
            else row["target_failed"][lane]
        )
        groups[row["event"][4]].append((row["clock_ps"], error))
    levels = []
    failed = []
    passed = []
    missing = 0
    for nominal, observations in sorted(groups.items()):
        failures = sum(value is True for span, value in observations)
        successes = sum(value is False for span, value in observations)
        missing += sum(value is None for span, value in observations)
        levels.append(
            {
                "request_ps": nominal,
                "clock_ps": [
                    min(a for (a, _), _ in observations),
                    max(b for (_, b), _ in observations),
                ],
                "trials": len(observations),
                "passed": successes,
                "failed": failures,
            }
        )
        failed.extend(a for (a, _), value in observations if value is True)
        passed.extend(b for (_, b), value in observations if value is False)
    low = max(failed, default=None)
    high = min(passed, default=None)
    if missing:
        require(missing == len(rows) and endpoint == "selected", "partial endpoint")
        status = "no_selected_path"
    elif any(a["clock_ps"][1] >= b["clock_ps"][0] for a, b in pairwise(levels)):
        status = "overlapping_periods"
    elif low is not None and high is not None and low >= high:
        status = "nonmonotone"
    elif any(g["passed"] and g["failed"] for g in levels):
        status = "mixed_repeats"
    elif low is None:
        status = "left_censored"
    elif high is None:
        status = "right_censored"
    else:
        status = "bracketed"
    return {
        "status": status,
        "bracket_ps": [low, high]
        if status in ("bracketed", "left_censored", "right_censored")
        else None,
        "levels": levels,
    }


def ordering(methods, estimates, choice):
    """Difference is first minus second. Missing bounds stay unbounded."""
    require(
        len(methods) == len(estimates) == 2 and set(methods) == set(estimates),
        "lane map",
    )
    first, second = (estimates[m]["bracket_ps"] for m in methods)
    result = {
        "observed_order": None,
        "first_minus_second_ps": None,
        "penalty_ps": None,
        "decision": "unresolved",
    }
    if first is None or second is None:
        return result
    lo = None if first[0] is None or second[1] is None else first[0] - second[1]
    hi = None if first[1] is None or second[0] is None else first[1] - second[0]
    signed = (
        1 if lo is not None and lo > 0 else -1 if hi is not None and hi < 0 else None
    )
    result["first_minus_second_ps"] = [lo, hi]
    result["observed_order"] = signed
    if choice not in (-1, 1):
        result["decision"] = "no_choice"
        return result
    if choice > 0:
        lo, hi = (-hi if hi is not None else None), (-lo if lo is not None else None)
    result["penalty_ps"] = [max(0, lo or 0), None if hi is None else max(0, hi)]
    if signed is not None:
        result["decision"] = "agreement" if signed == choice else "reversal"
    return result


def energy(rows, control, cfg):
    """Matched active-minus-inhibited on the shared rail. Keep failures visible."""

    def by_index(block):
        keyed = {(r["event"][3], r["event"][4]): r for r in block}
        require(len(keyed) == len(block), "duplicate rail sample")
        return keyed

    a, b = by_index(rows), by_index(control)
    e = cfg["calibration"]["energy"]
    require(set(a) == set(b), "unpaired energy")
    if e is None:
        require(all(r["rail_pj"] is None for r in rows + control), "unexpected rail")
        return None
    by_period = defaultdict(list)
    for key, active in a.items():
        other = b[key]
        require(
            active["rail_pj"] is not None and other["rail_pj"] is not None,
            "missing rail",
        )
        delta = active["rail_pj"] - other["rail_pj"]
        by_period[key[1]].append((delta, not any(active["word_xor"])))
    # Calibration error may be common to every repetition. Do not narrow by sqrt(n).
    radius = 2 * e["u_pj"]
    result = []
    for period, values in sorted(by_period.items()):
        mean = fmean(x for x, _ in values)
        result.append(
            {
                "request_ps": period,
                "pairs": len(values),
                "both_words_correct": sum(ok for _, ok in values),
                "mean_active_minus_held_pj": mean,
                "instrument_interval_pj": [mean - radius, mean + radius],
            }
        )
    return {
        "rail": e["rail"],
        "scope": "whole_instrument",
        "lane_attribution": False,
        "levels": result,
    }


def groups_report(cfg, forecast, groups):
    outcomes = {}
    counts = defaultdict(Counter)
    for key, item in forecast["cases"].items():
        methods = item["methods"]
        i = int(key)
        blocks = [groups[i, b] for b in BRANCHES]
        require(
            all(len(x) == len(cfg["sweep_ps"]) * cfg["repeats"] for x in blocks),
            "missing condition",
        )
        add, held, bypass, quiet = blocks
        result = {
            "arm": item["arm"],
            "methods": methods,
            "static_gap_fs": item["gap_fs"],
            "predicted_order": item["ordinal"],
            "endpoints": {},
            "rail": {
                "addition": energy(add, held, cfg),
                "bypass": energy(bypass, quiet, cfg),
            },
        }
        for endpoint, block in (("selected", add), ("word", add), ("bypass", bypass)):
            estimates = {
                lane["method"]: interval(
                    block,
                    lane["lane"],
                    "selected" if endpoint == "selected" else "word",
                )
                for lane in item["lanes"]
            }
            choice = item["ordinal"] if endpoint == "selected" else None
            test = ordering(methods, estimates, choice)
            result["endpoints"][endpoint] = {"methods": estimates, **test}
            if endpoint == "selected":
                counts[item["arm"]][test["decision"]] += 1
        outcomes[key] = result
    return outcomes, {k: dict(v) for k, v in counts.items()}


def summarize(plan, rows):
    """One declaration at one condition. The unit of replication is still one device."""
    cfg = plan["config"]
    forecast = plan["predictions"]
    require(
        len(rows) == len(plan["events"])
        and all(
            row["index"] == i and row["event"] == event
            for i, (row, event) in enumerate(zip(rows, plan["events"], strict=True))
        ),
        "schedule coverage",
    )
    from .protocol import SELECTOR

    if plan.get("schema") == SELECTOR:
        from .selector import summarize as selector_summary

        return selector_summary(plan, rows)
    if cfg.get("preload_comparison") == COMPLEMENT:
        from .complement.capture import summarize as complementary

        return complementary(plan, rows)
    if "preload_comparison" in cfg:
        from .paired import summarize as summarize_paired

        return summarize_paired(plan, rows)
    groups = defaultdict(list)
    refs = Counter()
    for r in rows:
        kind, index, branch, _, _ = r["event"]
        if kind == "sample":
            refs[f"{r['reference']:04X}"] += 1
            groups[index, branch].append(r)
    outcomes, counts = groups_report(cfg, forecast, groups)
    return {
        "schema": "sv-stopped-analysis-1",
        "decision": "HOLD",
        "approved": False,
        "source": cfg["source"],
        "device_verified": False,
        "physical_claim": False,
        "layout": cfg["layout"],
        "chip": cfg["device_id"],
        "condition": cfg["condition_id"],
        "pretest": digest(canonical(plan)),
        "events": len(rows),
        "counts": counts,
        "cases": outcomes,
        "sample_reference_bitmaps": dict(refs),
        "notes": [
            "The selected-bit comparison uses the recorded library corner as a predictor.",
            "Clock bounds are measurement enclosures conditional on one monotone threshold.",
            "Each declared run covers one device and condition. Repetitions are not independent dies.",
            "Rail contrasts include shared logic. A tap count is not a clock measurement.",
        ],
    }
