"""Calculate limits on a maximum across probes before comparing programs."""

from collections import defaultdict

from firmware.fourway import POSITIONS

from ..feedback.protocol import bracket
from ..fourway import catalog
from ..model import require
from . import plan


def maximum(records):
    """An all-pass input can still bound the upper endpoint of a maximum."""
    if any(v[0] not in ("left_censored", "bracketed") for v in records):
        return ["unresolved", None, None]
    high = max(v[2] for v in records)
    failures = [v[1] for v in records if v[0] == "bracketed"]
    if not failures:
        return ["left_censored", None, high]
    return ["bracketed", max(failures), high]


def forecasts(f, endpoint):
    if f["source"] == plan.EXAMPLE:
        first = (
            ["signed", "direct", "skew", "binary"]
            if f["layout"] == "four"
            else ["binary", "signed", "direct", "skew"]
        )
        return {"basis": "artificial", "order": first, "pick": first[0], "passed": True}
    return f["exposure"]["screens"][endpoint]


def endpoint(f, series, kind):
    sites = {}
    for key in f["selected"]:
        levels = [series[key, level] for level in f["sweep_ps"]]
        require(all(len(b) == f["repeats"] for b in levels), "missing sweep")
        groups = [
            [(lo, hi, errors[kind]) for lo, hi, errors in block] for block in levels
        ]
        sites[key] = {str(lane): bracket(groups, lane) for lane in range(6, 14)}
    lanes = {
        str(j): maximum([row[str(j)] for row in sites.values()]) for j in range(6, 14)
    }
    methods = {}
    for i, name in enumerate(catalog.NAMES):
        copies = [
            lanes[str(j)] for j, t in enumerate(POSITIONS[f["layout"]], 6) if t == i
        ]
        methods[name] = (
            [max(c[z] for c in copies) for z in (1, 2)]
            if all(c[0] == "bracketed" for c in copies)
            else None
        )
    forecast = forecasts(f, kind)
    status = "unresolved"
    if not forecast["passed"]:
        status = "screened"
    elif all(v is not None for v in methods.values()):
        order = forecast["order"]
        comparisons = [
            (methods[x], methods[y])
            for i, x in enumerate(order)
            for y in order[i + 1 :]
        ]
        if any(a[0] > b[1] for a, b in comparisons):
            status = "contradiction"
        elif all(a[1] < b[0] for a, b in comparisons):
            status = "agreement"
        else:
            status = "overlap"
    return {
        "status": status,
        "by_probe": sites,
        "lanes": lanes,
        "method_ps": methods,
        "forecast": forecast,
    }


def summarize(f, events):
    series = defaultdict(list)
    energies = defaultdict(dict)
    for record in events:
        kind, key, rep, period = record["event"]
        observed = record.pop("target_misses")
        record["observation"] = observed
        record.pop("rail_minus_zero_pj")
        if kind == "sample":
            series[key, period].append((*record["interval_ps"], observed))
        if kind in ("idle", *catalog.NAMES):
            require(
                record["rail_pj"] is not None
                and not observed["byte"]
                and kind not in energies[key, rep],
                "invalid rail event",
            )
            energies[key, rep][kind] = record["rail_pj"]
    rail = []
    if f["calibration"]["energy"] is not None:
        for name in f["selected"]:
            for rep in range(f["repeats"]):
                data = energies[name, rep]
                require(set(data) == {"idle", *catalog.NAMES}, "missing energy batch")
                a, b = data["idle"]
                rail.append(
                    {
                        "key": name,
                        "rep": rep,
                        "two_copies_minus_idle_pj": {
                            m: [data[m][0] - b, data[m][1] - a] for m in catalog.NAMES
                        },
                    }
                )
    return {
        "rail": rail or None,
        **{kind: endpoint(f, series, kind) for kind in plan.ENDPOINTS},
    }
