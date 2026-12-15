"""Verify a clock-expanded signed path without using the reported endpoint order as a label."""

import json
import re
from decimal import ROUND_CEILING, ROUND_FLOOR
from decimal import Decimal as D

from manufacturing.records import require

from ..precision import cell
from .audit import HEADER

# Displayed text is in ns, JSON in seconds. Work in decimal femtoseconds.
NS = 10**6
SECOND = 10**15
PERIOD = 20 * NS
UNCERTAINTY = 250000
TOL = 10
ALLOWANCE = 1000
NUM = r"-?[0-9]+\.[0-9]{9}"
ARC = re.compile(
    rf"^\s*({NUM})\s+({NUM})\s+([\^v])\s+(\S+)\s+\([^)]*\)\s*$", re.MULTILINE
)


def number(text, label, *, total=False):
    match = re.findall(
        rf"(?m)^[ \t]*({NUM})[ \t]+({NUM})[ \t]+{re.escape(label)}[ \t]*$", text
    )
    require(len(match) == 1, "missing or repeated " + label)
    return D(match[0][int(total)]) * NS


def one(text, label):
    match = re.findall(rf"(?m)^[ \t]*({NUM})[ \t]+{re.escape(label)}[ \t]*$", text)
    require(len(match) == 1, "missing or repeated " + label)
    return D(match[0]) * NS


def compatible(actual, encoded, digits):
    require(type(encoded) in (D, int) and D(encoded).is_finite(), "invalid JSON value")
    if encoded == 0:
        return abs(actual) <= TOL
    lo, hi = cell(abs(D(encoded)), digits)
    signed = actual if encoded > 0 else -actual
    return lo * SECOND - TOL <= signed <= hi * SECOND + TOL


def measured(text, coded, description, mode, digits):
    """Validate all polarities and independently take the conservative setup or hold bound."""
    require(mode in ("min", "max") and digits in (4, 9), "unrecognized timing build")
    start = description["launch_q"]
    end = description["capture_d"]
    h = HEADER.match(text)
    require(
        h is not None
        and h[1] + "/Q" == start
        and h[2] + "/D" == end
        and h[3] == mode
        and text.count("Startpoint:") == 1
        and text.strip().endswith("slack (MET)"),
        "invalid path header, sign or count",
    )
    rows = json.loads(coded, parse_float=D)
    require(
        set(rows) == {"checks"} and len(rows["checks"]) == 1,
        "unavailable JSON comparison",
    )
    entry = rows["checks"][0]
    require(
        entry["type"] == "check"
        and entry["path_type"] == mode
        and entry["startpoint"] == start
        and entry["endpoint"] == end
        and entry["source_clock"]
        == entry["target_clock"]
        == entry["path_group"]
        == "clk"
        and entry["source_clock_edge"] == entry["target_clock_edge"] == "rise"
        and not set(entry).intersection(
            {"multi_cycle_path", "path_margin", "path_delay"}
        ),
        "different query",
    )
    expected = [
        (pin, "v" if sense else "^")
        for _, sense, k, v in description["path"]
        for pin in (k, v)
    ]
    parts = entry["source_path"]
    require(
        len(parts) % 2 == 0
        and all(
            x["net"] == y["net"] for x, y in zip(parts[::2], parts[1::2], strict=True)
        )
        and [x["pin"] for x in parts] == [x[0] for x in expected],
        "JSON data pins",
    )
    for part, (_, sense) in zip(parts, expected, strict=True):
        if digits == 9 or "sv_transition" in part:
            require(part["sv_transition"] == sense, "JSON polarity")
    require(
        text.count("data arrival time") == 2 and text.count("data required time") == 2,
        "missing final slack arithmetic",
    )
    source, tail = text.split("data arrival time", 1)
    target = tail.split("data required time", 1)[0]
    origin = ARC.findall(source)
    result = ARC.findall(target)
    pos = [i for i, row in enumerate(origin) if row[3] == start]
    require(len(pos) == 1 and pos[0] >= 2 and len(result) >= 2, "clock or launch pin")
    i = pos[0]
    require(
        [(v[3], v[2]) for v in origin[i:]] == expected, "data pin order or polarity"
    )
    for part, wire, chain in (("source", start, origin[:i]), ("target", end, result)):
        clock = entry[part + "_clock_path"]
        require(
            chain[0][3] == "clk"
            and chain[-1][3] == wire.split("/")[0] + "/CLK"
            and all(t[2] == "^" for t in chain)
            and [t[3] for t in chain] == [t["pin"] for t in clock]
            and all(t.get("sv_transition", "^") == "^" for t in clock),
            "clock pins",
        )
    is_max = mode == "max"
    ideal = PERIOD if is_max else 0
    sign = -1 if is_max else 1
    require(
        text.count("clock clk (rise edge)") == 2
        and number(source, "clock clk (rise edge)", total=True) == 0
        and number(target, "clock clk (rise edge)", total=True) == ideal,
        "unexpected clock edges",
    )
    require(
        number(target, "clock uncertainty") == sign * UNCERTAINTY, "changed uncertainty"
    )
    for block, path, offset, points in (
        (source, origin, 0, entry["source_clock_path"] + parts),
        (target, result, ideal, entry["target_clock_path"]),
    ):
        require(
            number(block, "clock clk (rise edge)") == offset
            and number(block, "clock source latency") == 0
            and number(block, "clock source latency", total=True) == offset
            and points[0]["arrival"] == 0,
            "clock origin",
        )
        # The clock port in JSON is the ideal arrival. Its displayed
        # delay already includes the transition to the first buffer.
        last = D(offset)
        for j, (arc, element) in enumerate(zip(path, points, strict=True)):
            delay, instant = (D(x) * NS for x in arc[:2])
            require(abs(last + delay - instant) <= TOL, "path increments")
            require(
                j == 0 or compatible(instant - offset, element["arrival"], digits),
                "pin arrival mismatch",
            )
            last = instant
    crossing = D(result[-1][1]) * NS - ideal
    arrival = D(origin[-1][1]) * NS
    margin = sign * number(
        target, "library " + ("setup" if is_max else "hold") + " time"
    )
    crpr = number(target, "clock reconvergence pessimism")
    need = one(
        text.split("data required time", 1)[0] + "data required time",
        "data required time",
    )
    final = text.split("data required time", 1)[1]
    require(
        one(final, "data required time") == need
        and one(final, "data arrival time") == -arrival,
        "inconsistent final arithmetic",
    )
    slack = one(text, "slack (MET)")
    require(
        slack > 0
        and abs(one(source + "data arrival time", "data arrival time") - arrival) <= TOL
        and abs(crossing + ideal + sign * UNCERTAINTY + crpr + sign * margin - need)
        <= TOL
        and abs(sign * (arrival - need) - slack) <= TOL,
        "timing arithmetic",
    )
    values = [
        (arrival, entry["data_arrival_time"]),
        (arrival, parts[-1]["arrival"]),
        (crossing, entry["target_clock_path"][-1]["arrival"]),
        (margin, entry["margin"]),
        (crpr, entry["crpr"]),
        (slack, entry["slack"]),
        (need, entry["required_time"]),
    ]
    require(
        all(compatible(v, enc, digits) for v, enc in values),
        "text outside JSON rounding cell",
    )
    if is_max:
        x = max(PERIOD - slack - UNCERTAINTY, arrival - crossing + margin)
        limit = int(x.to_integral_value(rounding=ROUND_CEILING)) + ALLOWANCE
    else:
        x = min(slack + UNCERTAINTY, arrival - crossing - max(0, margin))
        limit = int(x.to_integral_value(rounding=ROUND_FLOOR)) - ALLOWANCE
    require(0 < limit < PERIOD, "invalid bound")
    return limit
