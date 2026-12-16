"""Prespecified decision on the two numerical settings of each physical model."""

from manufacturing.records import require

from . import decks as d

TESTS = "abc"


def order(first, second):
    """Compare error envelopes strictly. Equal endpoints remain indeterminate."""
    gap = second[0] - first[1]
    return {
        "status": "better"
        if gap > 0
        else "worse"
        if first[0] > second[1]
        else "overlap",
        "gap_fs": gap,
        "opposing_radius_fs": max(0, gap) / 2,
    }


def result(status):
    if "missing" in status:
        return "withheld"
    if "worse" in status:
        return "contradicted"
    if "overlap" in status:
        return "unresolved"
    require(status and set(status) == {"better"}, "no comparison")
    return "supported"


def score(points, layout, trial, forecast):
    require(set(points) == set(d.POINTS), "condition inventory")
    rejects = [
        k
        for k, r in points.items()
        if not r["valid"] or (k == "d" and not r["all_correct"])
    ]
    if rejects:
        return {"decision": "missing", "exclusions": sorted(rejects)}
    tables = {}
    for key in TESTS:
        sample = points[key]
        pin = sample["periods_fs"]
        errors = [abs(t - d.TARGET) for t in pin]
        flags = sample["pass"]
        item = {
            "requested_ps": forecast["commands_ps"][key],
            "delivered_fs": pin,
            "errors_fs": errors,
            "error_fs": errors[1],
            "envelope_fs": [min(errors), max(errors)],
            "bit": flags["bit"],
            "byte": flags["bytes"],
            "readback": sample["readback"]["bytes"],
            "unknown": sample["unknown"],
        }
        if trial == "original":
            for col, label in (("bit", "bit"), ("readback", "direct")):
                item["matches_" + label] = [
                    None if actual is None else actual == target
                    for actual, target in zip(
                        item[col], forecast[label][layout], strict=True
                    )
                ]
        tables[key] = item
    for x in tables.values():
        x["loss_fs"] = x["error_fs"] - min(y["error_fs"] for y in tables.values())
    orders = {
        k: order(tables["c"]["envelope_fs"], tables[k]["envelope_fs"]) for k in "ab"
    }
    status = {x["status"] for x in orders.values()}
    shifts = [
        lane + 6
        for lane, q in enumerate(
            zip(*(x["byte"] for x in tables.values()), strict=True)
        )
        if True in q and False in q
    ]
    return {
        "decision": "worse"
        if "worse" in status
        else "overlap"
        if "overlap" in status
        else "better",
        "exclusions": [],
        "cases": tables,
        "comparisons": orders,
        "pass_changes": shifts,
    }


def assessment(panel, forecast):
    result_rows = {}
    for trial in d.TRIALS:
        layouts = {m: score(panel[m][trial], m, trial, forecast) for m in d.PROGRAMS}
        status = result([r["decision"] for r in layouts.values()])
        summary = {
            "primary": trial == "original",
            "clock": status,
            "layouts": layouts,
            "bit_forecast": "unassigned",
        }
        if trial == "original":
            summary["bit_forecast"] = "withheld"
            if status != "withheld":
                checks = [
                    value
                    for data in layouts.values()
                    for value in data["cases"]["c"]["matches_bit"]
                ]
                require(len(checks) == 16, "bit count")
                summary["bit_matches"] = checks.count(True)
                summary["bit_forecast"] = (
                    "unresolved"
                    if None in checks
                    else "supported"
                    if all(checks)
                    else "contradicted"
                )
        result_rows[trial] = summary
    return result_rows
