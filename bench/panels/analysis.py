"""Estimate target-bit failure intervals. This module never certifies provenance."""

from collections import defaultdict

from ..feedback import protocol
from ..model import require


def forecast(f, tag):
    case = f["profile"]["arms"][tag]
    if f["source"] == "offline_fixture":
        # A predetermined orientation for the injected outcome test only.
        return 0, True, "synthetic_first_method"
    row = f["exposure"]["comparisons"][tag]
    clear = min(row["lower_separation_fs"], row["lower_control_fs"]) > 50_000
    return case["methods"].index(row["winner"]), clear, "declared_integration"


def worst_copy(thresholds, lanes, winner):
    values = [thresholds[str(j)] for j in lanes]
    if any(v[0] != "bracketed" for v in values):
        return {"order": "unresolved", "thresholds_ps": None, "regret_ps": None}
    bounds = [[max(a[1], b[1]), max(a[2], b[2])] for a, b in (values[:2], values[2:])]
    picked, alternative = bounds[winner], bounds[1 - winner]
    lower = picked[0] - alternative[1]
    upper = picked[1] - alternative[0]
    return {
        "order": "agrees" if upper < 0 else "reverses" if lower > 0 else "overlap",
        "thresholds_ps": bounds,
        "regret_ps": [max(0, lower), max(0, upper)],
    }


def summarize(f, events):
    points = defaultdict(lambda: defaultdict(list))
    quiet = {}
    power = f["calibration"]["energy"]
    for row in events:
        kind, tag, rep, period = row["event"]
        if kind == "sample":
            misses = row["target_misses"]
            if "suite" in f:
                targets = f["profile"]["groups"][tag]
                require(
                    type(misses) is dict and sorted(misses) == targets,
                    "target coverage",
                )
            else:
                misses = {tag: misses}
            for key, lanes in misses.items():
                points[key][period].append((*row["interval_ps"], lanes))
        if kind == "null":
            quiet[rep, period] = row["rail_pj"]
    if power is not None:
        for row in events:
            kind, tag, rep, period = row["event"]
            if kind == "sample":
                baseline = quiet[rep, period]
                observed = row["rail_pj"]
                row["rail_minus_zero_pj"] = [
                    observed[0] - baseline[1],
                    observed[1] - baseline[0],
                ]
    results = {}
    for name, case in f["profile"]["arms"].items():
        groups = [points[name][p] for p in f["sweep_ps"]]
        require(all(len(g) == f["repeats"] for g in groups), "sample imbalance")
        winner, clear, basis = forecast(f, name)
        measured = protocol.compare(groups, dict(case, winner=winner))
        measured["worst_copy"] = worst_copy(
            measured["thresholds_ps"], case["lanes"], winner
        )
        if not clear:
            # Preserve every interval and all lane counts. Do not publish a
            # reversal, agreement or regret for an ineligible forecast.
            for match in [*measured["copies"], measured["worst_copy"]]:
                match.update(order="screened", regret_ps=None)
            measured["status"] = "screened"
        results[name] = dict(
            measured,
            forecast=case["methods"][winner],
            basis=basis,
            screening_passed=clear,
            methods=case["methods"],
            witness=case["witness"],
        )
    return results
