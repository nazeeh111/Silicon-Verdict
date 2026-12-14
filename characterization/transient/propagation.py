"""Separate preload qualification from the propagation endpoint."""

import json

from asic.recurrence import audit, followup, mass, stage
from manufacturing.comparison import fs
from manufacturing.records import digest, require

from . import cone, settle, simulator
from .integrity import protocol

PREPARATIONS = {
    "original": cone.FIRST,
    "extended": cone.FIRST + 4500,
    "patient": cone.PATIENT,
}
LANES = [str(i) for i in cone.LANES]
MODES = ("base", "fine", "light", "heavy", "slowedge", "initial", "monitor")


def static_delays():
    _, plan, _ = followup.frozen()
    choice = plan["arms"]["model"]["choices"]["single_active"]
    require(
        choice["ab"] == [205, 2]
        and choice["launch"] == 0
        and choice["target"] == 1
        and choice["states"] == [2, 3, 28]
        and [p["lane"] for p in choice["paths"]] == cone.LANES,
        "not the same transition",
    )
    replay, _ = mass.returned()
    study = replay["results"]["model"]["single_active"]
    require(
        study["cleared"] and study["declared_winner"] == 1,
        "disclosed static comparison",
    )
    result = {}
    for view in simulator.VIEWS:
        records = {}
        for path in choice["paths"]:
            t = path["timing"][view]
            period = audit.period(path, view)
            lo, hi = [
                p - 250000 - fs(q) for p, q in zip(period, t["setup_ps"], strict=True)
            ]
            # Cross-check without the period. Capture skew is signed.
            calculated = [
                fs(t["cell_ps"][k])
                + fs(t["wire_ps"][k])
                - fs(t["capture_minus_launch_ps"][1 - k])
                for k in (0, 1)
            ]
            require([lo, hi] == calculated and lo <= hi, "SDF propagation interval")
            key = f"model-{view}-{path['lane']:02}"
            records[str(path["lane"])] = {
                "sdf_d_fs": [lo, hi],
                "sdf_period_fs": period,
                "directed_period_fs": study["paths"][key]["required_fs"],
            }
        result[view] = records
    return result


def validate_report(row, monitor):
    if row["status"] == "unqualified":
        require("report" not in row and row.get("reason"), "scored a rejected stimulus")
        return
    require(
        row["status"] == "qualified" and "reason" not in row, "incomplete preflight"
    )
    data = row["report"]
    indices = (
        cone.MONITOR if monitor else sorted(cone.TARGET + [i - 1 for i in cone.TARGET])
    )
    expected = {
        str(i): [
            stage.words(205, 2, n)[i // 8] >> (i % 8) & 1
            for n in range(4 if monitor else 3)
        ]
        for i in indices
    }
    require(
        data["states"] == expected
        and set(data["clock"]) == set(expected)
        and all(min(e["high_fs"], e["low_fs"]) > 0 for e in data["clock"].values()),
        "wrong wide-edge state or clock",
    )
    require(set(data["paths"]) == (set() if monitor else set(LANES)), "lane coverage")
    delays = []
    for lane, p in data["paths"].items():
        clocks = data["clock"]
        k = 8 * int(lane)
        require(
            p["skew_fs"]
            == clocks[str(k + 1)]["launch_fs"] - clocks[str(k)]["launch_fs"]
            and p["effective_fs"] == p["data_fs"] + p["clock_q_fs"] - p["skew_fs"]
            and min(p["effective_fs"], p["clock_q_fs"], p["data_fs"]) > 0,
            "pin times",
        )
    if not monitor:
        delays = [data["paths"][k]["effective_fs"] for k in LANES]
    require(
        data["skew_minus_binary_fs"]
        == [b - a for a, b in zip(delays[:2], delays[2:], strict=True)],
        "wrong signed gap",
    )


def compare(items):
    """Require the 5 ps test on the four absolute times as well as both signs."""
    require(set(items) == set(MODES), "incomplete condition panel")
    for k, v in items.items():
        validate_report(v, k == "monitor")
    reasons = {k: v["reason"] for k, v in items.items() if v["status"] == "unqualified"}
    conditions = {
        k: v["report"] for k, v in items.items() if v["status"] == "qualified"
    }
    deltas = {
        k: conditions[k]["skew_minus_binary_fs"] for k in conditions if k != "monitor"
    }
    out = {
        "qualified": False,
        "reasons": reasons,
        "wide_monitor": "monitor" in conditions,
        "skew_minus_binary_fs": deltas,
    }
    if reasons:
        return out
    changes = {}
    for mode in ["fine", "initial"]:
        changes[mode] = max(
            abs(
                conditions[mode]["paths"][k]["effective_fs"]
                - conditions["base"]["paths"][k]["effective_fs"]
            )
            for k in LANES
        )

    def signs(d):
        return [(x > 0) - (x < 0) for x in d]

    stable = all(signs(deltas[k]) == signs(deltas["base"]) for k in changes)
    out.update(
        qualified=stable and max(changes.values()) <= 5000,
        stable_signs=stable,
        max_shift_fs=changes,
        min_advantage_fs=min(-x for d in deltas.values() for x in d),
    )
    return out


def read_panel(r, view, patient=False, observe=None):
    kind = "transient-load" if patient else "transient-settle"
    folder = view + ("-load" if patient else "")
    study, expected, blobs = r.files(kind, folder, "assessment.json")
    require(
        study["corner"] == view
        and study["device_tested"] is study["approved"] is False
        and study["protocol"] == protocol("settling")
        and study.get("preparation") == (protocol("preflight") if patient else None),
        "wrong propagation plan",
    )
    conditions = study["conditions"]
    expected_files = {"pilot.json", "assessment.json"}
    result = {}
    for name, launch in PREPARATIONS.items():
        if (name == "patient") != patient:
            continue
        group = {}
        for corner, q, scale, clock, label, monitor in cone.schedule():
            if corner != view:
                continue
            tag = name + "-" + label
            key = tag + ".json"
            mode = label.split("-")[-1]
            observed = conditions[tag]
            require(observed["raw_sha256"] == expected[key], "unbound raw trace")
            expected_files.add(key)
            if r.raw:
                case = json.loads(blobs[key])
                data = r.recover(
                    case,
                    tag,
                    "monitor" if monitor else "path",
                    view,
                    q,
                    scale,
                    clock,
                    monitor=monitor,
                    high_guess=mode == "initial",
                    launch=launch,
                )
                require(
                    observed
                    == dict(settle.sample(*data), raw_sha256=digest(blobs[key])),
                    "changed propagation result " + tag,
                )
                if observe:
                    observe(tag, case, *data)
            group[mode] = observed
        result[name] = compare(group)
    require(
        set(expected) == expected_files
        and set(conditions)
        == {
            k.removesuffix(".json")
            for k in expected_files - {"pilot.json", "assessment.json"}
        },
        "unexpected propagation cases",
    )
    return result


def compare_sdf(assessment, static):
    """Compare with the slow clock ramp, matching the assumed macro input slew."""
    result = {}
    for view, refs in static.items():
        group = assessment[view]["conditions"]
        rows = group[f"patient-{view}-slowedge"]
        if rows["status"] != "qualified":
            result[view] = None
            continue
        records = {}
        for lane, ref in refs.items():
            measured = rows["report"]["paths"][lane]["effective_fs"]
            lo, hi = ref["sdf_d_fs"]
            residual = measured - max(lo, min(hi, measured))
            records[lane] = dict(
                **ref, transient_d_fs=measured, outside_interval_fs=residual
            )
        result[view] = records
    return result
