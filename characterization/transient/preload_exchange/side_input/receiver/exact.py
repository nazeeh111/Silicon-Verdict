"""Interpolate crossings from printed samples before taking differences.

An exact rational here means only an exact computation on a piecewise linear
interpolant. It provides no lower bound on simulator or measurement error.
"""

import json
from decimal import Decimal
from fractions import Fraction as F

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from .... import integrity, simulator
from ... import followup
from .. import forecast


def crossing(raw, position, voltage, direction, bracket):
    half = Decimal(voltage) / 2
    previous = last = None
    events = []
    for line in raw.splitlines():
        fields = line.split()
        now = Decimal(fields[position]) - half
        if previous is not None and (previous < 0 <= now or previous > 0 >= now):
            t, u = F(last) * 10**15, F(fields[0]) * 10**15
            require(u > t and (now > previous) == direction, "unrecognized edge")
            require(bracket[0] <= t < u <= bracket[1], "missed sample bracket")
            events.append(t + (u - t) * F(previous) / (F(previous) - F(now)))
        previous = now
        last = fields[0]
    require(len(events) == 1, "ambiguous or missing crossing")
    return events[0]


def read(raw, voltage, x, y, mid, end):
    t = crossing(raw, x, voltage, False, mid)
    u = crossing(raw, y, voltage, True, end)
    require(t < u, "implausible interval")
    return {"launch_fs": str(t), "response_fs": str(u), "interval_fs": str(u - t)}


def targets(fetch=False):
    result = {}
    for group in forecast.JOBS:
        doc = followup.read(group)
        files = archives.raw(doc["receipt"], followup.stage(group), fetch)
        known = forecast.entries(group)
        for tag, case in known.items():
            if case["grid"] != "fine":
                continue
            key = group + "-" + case["class"]
            prefix = integrity.PREFIX + tag
            cfg = json.loads(files[prefix + ".json"])["settings"]
            require(cfg["case"] == case, "donor")
            text = simulator.unpack(json.loads(files[prefix + "-solver.json"])["taps"])
            before = doc["observations"][tag]["internal"]
            require(digest(text.encode()) == before["probe_sha256"], "different taps")
            mid, end = [before["edges"][n] for n in ("nor_B", "nor_Y")]
            require(len(mid) == len(end) == 1, "ambiguous target")
            b, y = [cfg["taps"].index(n) + 1 for n in ("nor_B", "nor_Y")]
            arm = read(
                text, simulator.VIEWS[case["corner"]][0], b, y, mid[0][-2:], end[0][-2:]
            )
            check(arm, mid[0][0], end[0][0])
            result.setdefault(key, {})[str(case["level"])] = arm
    for row in result.values():
        require(set(row) == {"0", "1"}, "single arm")
        row["delta_fs"] = str(F(row["0"]["interval_fs"]) - F(row["1"]["interval_fs"]))
    return result


def check(arm, launch, response):
    t, u = (F(arm[k]) for k in ("launch_fs", "response_fs"))
    require(
        round(t) == launch
        and round(u) == response
        and str(u - t) == arm["interval_fs"]
        and t < u,
        "independent crossing mismatch",
    )


def validate(actual, params):
    require(
        set(params["cases"]) == set(actual) and len(actual) == 10, "target coverage"
    )
    source = {key: followup.read(key) for key in forecast.JOBS}
    for name, cfg in params["cases"].items():
        row = actual[name]
        key = cfg["group"]
        ledger = source[key]
        require(digest(formatted(ledger)) == cfg["source"], "source hash")
        for level in ("0", "1"):
            t = ledger["observations"][f"side-{name}-{level}-fine"]["internal"]
            require(t["probe_sha256"] == cfg["printed"][int(level)], "changed donor")
            mid, end = [t["edges"][k] for k in ("nor_B", "nor_Y")]
            require(len(mid) == len(end) == 1, "target transitions")
            check(row[level], mid[0][0], end[0][0])
        require(
            str(F(row["0"]["interval_fs"]) - F(row["1"]["interval_fs"]))
            == row["delta_fs"],
            "target subtraction",
        )
