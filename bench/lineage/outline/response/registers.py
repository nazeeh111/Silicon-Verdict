"""Read every endpoint and polarity. Give repeated checks no interpretation as trials."""

import json
from decimal import ROUND_HALF_EVEN, Decimal

from manufacturing.records import digest, require

from ... import endpoints, screen
from .. import check
from . import compare, probe


def ordered(raw, regs, mode):
    unsigned = compare.read_paths(raw, regs, mode)
    result = {}
    for row in json.loads(raw)["checks"]:
        end = row["endpoint"].removesuffix("/D")
        direction = tuple(p["sv_transition"] for p in row["source_path"])
        fs, pins = unsigned[end]
        require(
            end not in result
            and set(direction) <= {"^", "v"}
            and direction[::2] == direction[1::2]
            and all(
                v["sv_transition"] == "^"
                for k in ("source_clock_path", "target_clock_path")
                for v in row[k]
            ),
            "missing or conflicting direction",
        )
        result[end] = (fs, tuple(zip(pins, direction, strict=True)))
    require(len(result) == 400, "endpoint coverage")
    return result


def read(net, views, calls):
    regs, dummy = endpoints.state(net, 400)
    require(set(views) == set(screen.CORNERS) == set(calls), "process roster")
    indexed, controls, hold = {}, {}, {}
    for c in screen.CORNERS:
        report, call = views[c], calls[c]
        require(
            set(report) == set(probe.REG_FILES)
            and call["finished"] is True
            and call["clock_count"] == "REGISTER_CENSUS 400"
            and call["version"] == "instrumented-opensta",
            "partial timing report",
        )
        control = compare.conditions(report, dummy)
        control["warnings"] = call["warnings"]
        if call["warnings"]:
            control["flagged"].append("tool warnings")
        control["paths"] = {}
        for filename in compare.PATHS:
            mode = filename.split("_")[1].removesuffix(".json")
            table = ordered(report[filename], regs, mode)
            minimum = min(t[0] for t in table.values())
            if minimum <= 0:
                control["flagged"].append(filename)
            control["paths"][filename] = {
                "minimum_fs": str(minimum),
                "at_min": sorted(k for k, t in table.items() if t[0] == minimum),
                "sha256": digest(report[filename]),
            }
            if filename == "held_min.json":
                # Use the same one-fs inward step after report quantization
                # as the original outline analysis.
                hold[c] = int(minimum.to_integral_value(rounding=ROUND_HALF_EVEN)) - 1
            for end, result in table.items():
                indexed[c, filename, end] = result
        controls[c] = control
    require(
        len(indexed) == 4800 and set(hold) == set(screen.CORNERS), "incomplete census"
    )
    return indexed, controls, hold


def movement(records, reference):
    require(
        records.keys() == reference.keys() and len(records) == 4800,
        "different endpoint population",
    )
    summary = compare.delta(records, reference)
    changes = {k: v[0] - reference[k][0] for k, v in records.items()}
    worst = max(abs(x) for x in changes.values())
    summary["above_1ps"] = sum(abs(x) > 1000 for x in changes.values())
    summary["above_2ps"] = sum(abs(x) > 2000 for x in changes.values())
    summary["above_4ps"] = sum(abs(x) > 4000 for x in changes.values())
    summary["at_maximum"] = [
        {"key": list(k), "signed_fs": str(x)}
        for k, x in sorted(changes.items())
        if abs(x) == worst and worst != 0
    ]
    require(
        Decimal(summary["maximum_abs_fs"]) == worst
        and summary["changed_slacks"] == sum(x != 0 for x in changes.values()),
        "movement discrepancy",
    )
    return summary


def nominal_fingerprint(views):
    """Require byte equality of all nominal high-resolution paths with the first study."""
    index, _ = check.inventory_for("outline-check")
    prefix = "audit/experiments/outline_" + check.SHAPE + "/"
    return {
        c + "/" + k: digest(views[c][k]) == index[prefix + c + "/" + k]
        for c in screen.CORNERS
        for k in probe.REG_FILES
    }
