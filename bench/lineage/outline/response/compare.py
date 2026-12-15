"""Compare all 400 register endpoints and retain electrical and annotation failures."""

import json
from decimal import Decimal
from itertools import product

from manufacturing.records import digest, require

from ... import endpoints
from . import inputs as p
from . import network

PATHS = tuple(
    k + "_" + d + ".json" for k, d in product(("reg", "held"), ("max", "min"))
)
TEXT = ("annotation.rpt", "setup.rpt", "fanout.rpt", "limits.rpt", "pulse.rpt")


def read_paths(raw, regs, direction):
    rows = json.loads(raw, parse_float=Decimal)["checks"]
    seen = {}
    for z in rows:
        src = z["startpoint"].removesuffix("/Q")
        end = z["endpoint"].removesuffix("/D")
        needed = z["source_path"]
        require(
            src in regs
            and end in regs
            and end not in seen
            and z["path_type"] == direction
            and z["type"] == "check"
            and z["startpoint"] == src + "/Q"
            and z["endpoint"] == end + "/D"
            and z["source_clock"] == z["target_clock"] == z["path_group"] == "clk"
            and z["source_clock_edge"] == z["target_clock_edge"] == "rise"
            and z["source_clock_path"][-1]["pin"] == src + "/CLK"
            and z["target_clock_path"][-1]["pin"] == end + "/CLK"
            and len(needed) % 2 == 0
            and needed[0]["pin"] == z["startpoint"]
            and needed[-1]["pin"] == z["endpoint"]
            and all(
                x["net"] == y["net"]
                for x, y in zip(needed[::2], needed[1::2], strict=True)
            ),
            "unknown endpoint or partial path",
        )
        if regs[end].startswith("capture_"):
            require(regs[src] == "launch_" + regs[end][-2:], "wrong launch lane")
        fs = Decimal(z["slack"]) * 10**15
        require(fs.is_finite(), "unbounded timing")
        seen[end] = (fs, tuple(t["pin"] for t in needed))
    require(
        seen.keys() == regs.keys() and len(seen) == 400,
        "incomplete register population",
    )
    return seen


def conditions(data, dummy):
    lines = data["annotation.rpt"].decode().strip().splitlines()
    unused = [s.strip() for s in lines[1:-1]]
    flagged = [
        key for key in ("setup.rpt", "limits.rpt", "fanout.rpt") if data[key].strip()
    ]
    if (
        not lines
        or lines[-1] != "Found 0 partially unannotated drivers."
        or lines[0] != f"Found {len(dummy)} unannotated drivers."
        or sorted(unused) != sorted(dummy)
    ):
        flagged.append("annotation.rpt")
    if b"slack (MET)" not in data["pulse.rpt"] or b"VIOLATED" in data["pulse.rpt"]:
        flagged.append("pulse.rpt")
    return {
        "unused_drivers": unused,
        "flagged": flagged,
        "diagnostic_sha256": {k: digest(data[k]) for k in TEXT},
    }


def delta(now, base):
    require(now.keys() == base.keys(), "different endpoints")
    movement = {k: now[k][0] - base[k][0] for k in base}
    return {
        "changed_slacks": sum(v != 0 for v in movement.values()),
        "changed_paths": sum(now[k][1] != base[k][1] for k in base),
        "changed_pass": sum((now[k][0] >= 0) != (base[k][0] >= 0) for k in base),
        "maximum_abs_fs": str(max(map(abs, movement.values()))),
        "minimum_delta_fs": str(min(movement.values())),
        "maximum_delta_fs": str(max(movement.values())),
    }


def process(net, defs, spefs, timings, report_id):
    geometry = p.compare(defs, p.boxes())
    spectra = network.compare(spefs)
    regs, dummy = endpoints.state(net, 400)
    expected = {k + "/" + view for k, view in product(p.NAMES, p.VIEWS)}
    require(timings.keys() == expected, "missing process view")
    summary = {}
    for view in p.VIEWS:
        reference = {}
        for label in ("bare", "repeat", "filler", "archive", "scaled"):
            key = label + "/" + view
            data = timings[key]
            require(set(data) == set(TEXT + PATHS), "missing timing report")
            entry = conditions(data, dummy)
            detail = {}
            for file in PATHS:
                result = read_paths(data[file], regs, file.split("_")[1][:3])
                anchor = reference.setdefault(file, (result, digest(data[file])))
                worst = min(v[0] for v in result.values())
                if worst < 0:
                    entry["flagged"].append(file)
                detail[file] = {
                    "slack_fs_min": str(worst),
                    "at_min": sorted(q for q, v in result.items() if v[0] == worst),
                    "path_sha256": digest(data[file]),
                    "matches_bare": anchor[1] == digest(data[file]),
                    **delta(result, anchor[0]),
                }
            entry["endpoints"] = detail
            summary[key] = entry
    check = {}
    for label in p.NAMES:
        reports = [summary[label + "/" + c] for c in p.VIEWS]
        entries = [q for report in reports for q in report["endpoints"].values()]
        check[label] = {
            "timed_checks": 400 * len(entries),
            "exact_path_files": sum(z["matches_bare"] for z in entries),
            "flagged": {
                c: o["flagged"]
                for c, o in zip(p.VIEWS, reports, strict=True)
                if o["flagged"]
            },
            "different_slacks": sum(z["changed_slacks"] for z in entries),
            "different_pin_sequences": sum(z["changed_paths"] for z in entries),
            "different_pass": sum(z["changed_pass"] for z in entries),
            "worst_abs_fs": str(max(Decimal(z["maximum_abs_fs"]) for z in entries)),
        }
    require(
        check["scaled"]["different_slacks"] > 0, "no timing response in scaling control"
    )
    repeat = (
        spectra["same_as_bare_except_date"]["repeat"]
        and check["repeat"]["exact_path_files"] == 12
    )
    valid = repeat and all(
        not check[k]["flagged"] for k in ("bare", "filler", "repeat")
    )
    return {
        "decision": "HOLD",
        "evidence": "routed_database_model_sensitivity",
        "physical": False,
        "approved": False,
        "plan": p.PLAN,
        "pin_sha256": report_id,
        "geometry": geometry,
        "electrical": spectra,
        "comparisons": check,
        "qualified_fresh_comparison": valid,
        "timestamp_only_repeat": repeat,
        "postfill_signoff": False,
        "reports": summary,
    }
