"""Authenticate all nine wide-pulse panels and compare the same timing endpoint."""

import argparse
import json

from manufacturing.records import digest, formatted, require

from . import integrity as i
from . import propagation as p
from . import signals as w

TARGET = i.HOME / "wide.json"
VIEWS = tuple(p.simulator.VIEWS)
SAMPLES = "f78ff58bf98c2f0cf62b8d28e90cf44efc32f1b228aaedc9328a349a3914efcc"


def audit(replay):
    pilot = replay.controls()
    cases = {}
    charts = {}
    watch = w.observer(charts)
    for v in VIEWS:
        group = p.read_panel(replay, v, observe=watch)
        group.update(p.read_panel(replay, v, patient=True, observe=watch))
        cases[v] = group
        if replay.raw:
            print(v, "verified all 21 waveforms", flush=True)
    again = replay.partial()
    raw = w.OUT.read_bytes()
    require(digest(raw) == SAMPLES, "changed chart")
    endpoints = w.check(json.loads(raw))
    if replay.raw:
        require(raw == w.encoded(w.build(charts)), "preload trace differs")
    assessment = {
        v: json.loads((i.HOME / (v + "-load") / "assessment.json").read_bytes())
        for v in VIEWS
    }
    delays = p.compare_sdf(assessment, p.static_delays())
    baseline = {}
    for v in VIEWS:
        group = assessment[v]["conditions"]
        r = group[f"patient-{v}-base"].get("report")
        require(
            cases[v]["patient"]["qualified"] and r and delays[v], "preflight failure"
        )
        baseline[v] = {
            "rail_aj": r["rail_aj"],
            "window_ps": r["rail_window_ps"],
            "paths": r["paths"],
            "min_local_high_fs": min(t["high_fs"] for t in r["clock"].values()),
            "min_local_low_fs": min(t["low_fs"] for t in r["clock"].values()),
        }
    total = sum(len(x["reasons"]) for g in cases.values() for x in g.values())
    total_checks = sum(len(p.MODES) for g in cases.values() for _ in g)
    return {
        "schema": "sv5-wide-replay-1",
        "evidence": "reduced_circuit_simulation",
        "physical": False,
        "approved": False,
        "route": "two",
        "words": [205, 2],
        "launch_bit": 0,
        "target_bit": 1,
        "preload_sha256": SAMPLES,
        "stored": endpoints,
        "controls": pilot,
        "incomplete": again,
        "groups": cases,
        "conditions": total_checks,
        "qualified": total_checks - total,
        "unqualified": total,
        "matched_ramp": delays,
        "baseline": baseline,
        "runs": dict(replay.runs),
    }


def replay_all(r, write=False):
    result = audit(r)
    if write:
        require(r.raw, "rebuild from fully verified inputs")
        with TARGET.open("xb") as f:
            f.write(formatted(result))
    require(TARGET.read_bytes() == formatted(result), "changed wide-pulse record")
    print(
        result["qualified"],
        "qualified of",
        result["conditions"],
        "including independent counter cases.",
    )
    for v in VIEWS:
        x = result["groups"][v]["patient"]
        print(
            v,
            x["max_shift_fs"],
            "fs convergence, smallest Binary minus Skew",
            x["min_advantage_fs"],
            "fs. Transistor model only.",
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--write", action="store_true")
    opt = parser.parse_args()
    reader = i.Replay(opt.raw or opt.fetch, opt.fetch)
    replay_all(reader, opt.write)
    if reader.raw:
        print(
            reader.waveforms,
            "traces in addition to RC controls.",
            reader.rows,
            "rows.",
            len(reader.fallback),
            "logged solver fallbacks.",
        )
