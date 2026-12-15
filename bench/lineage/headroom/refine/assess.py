"""Separate time-step and tolerance contrasts without resolving the old ambiguity."""

import argparse
import math
from itertools import pairwise

from manufacturing.records import digest, formatted, require

from . import protocol as p
from . import records

LANES = (2, 7, 3, 6)
TARGET = p.HERE / "results.json"


def outcome(code, key, item):
    good = (
        item["state"] == "qualified"
        and not item["faults"]
        and item["strict"]["passes"] is True
        and item["strict"]["input"]["valid"] is True
    )
    bits = item["bits"]
    signals = item["arrival_relative_ps"]
    require(
        len(bits) == len(signals) == 4 and all(x in (0, 1, None) for x in bits),
        "incomplete observed vector",
    )
    if good:
        require(
            all(type(x) is int and x in (0, 1) for x in bits)
            and all(type(x) in (float, int) and math.isfinite(x) for x in signals),
            "inadmissible crossing",
        )
    return {
        "bits": bits,
        "qualified": good,
        "step_ps": p.ALL[key][0],
        "tolerance": p.ALL[key][1],
        "period_ps": p.PERIODS[code],
        "new": key in p.NEW,
        "forecast": p.forecast(code, key),
        "d_minus_local_clock_ps": signals,
        "faults": item["faults"],
        "issues": item["strict"]["issues"],
        "hit": good and p.forecast(code, key) == bits if key in p.NEW else None,
    }


def change(rows, a, b):
    left, right = rows[a], rows[b]
    valid = left["qualified"] and right["qualified"]
    return {
        "from": a,
        "to": b,
        "usable": valid,
        "changed_lanes": [
            lane
            for lane, i, j in zip(LANES, left["bits"], right["bits"], strict=True)
            if i != j
        ]
        if valid
        else None,
        "right_minus_left_ps": [
            v - u
            for u, v in zip(
                left["d_minus_local_clock_ps"],
                right["d_minus_local_clock_ps"],
                strict=True,
            )
        ]
        if valid
        else None,
    }


def contrast(records):
    return {
        "pairs": records,
        "different": sum(bool(z["changed_lanes"]) for z in records),
        "withheld": sum(not z["usable"] for z in records),
    }


def summarize(observations):
    require(
        set(observations) == set(p.ALL)
        and all(set(v) == set(p.PERIODS) for v in observations.values()),
        "missing or extra condition",
    )
    results = {}
    for c in p.PERIODS:
        rows = {key: outcome(c, key, observations[key][c]) for key in p.ALL}
        steps = [
            change(rows, f"step{i}{tol}", f"step{j}{tol}")
            for i, j in pairwise(p.STEPS)
            for tol in p.TOL
        ]
        relative = [change(rows, f"step{i}loose", f"step{i}tight") for i in p.STEPS]
        require(len(steps) == 4 and len(relative) == 3, "wrong comparison grid")
        results[c] = {
            "observations": rows,
            "hits_of_four": sum(rows[k]["hit"] for k in p.NEW),
            "refuted": any(rows[k]["qualified"] and not rows[k]["hit"] for k in p.NEW),
            "unqualified_new": [k for k in p.NEW if not rows[k]["qualified"]],
            "step": contrast(steps),
            "tolerance": contrast(relative),
        }
    return results


def assess(raw=False, fetch=False):
    results = summarize(records.replay(raw, fetch))
    for rows in results.values():
        for key in p.HISTORICAL:
            o = rows["observations"][key]
            require(
                o["qualified"] and o["forecast"] == o["bits"] and o["hit"] is None,
                "historical controls changed",
            )
    require(
        results["executed"]["observations"]["step8loose"]["bits"]
        != results["executed"]["observations"]["step4tight"]["bits"],
        "resolved old ambiguity",
    )
    return {
        "stage": p.STAGE,
        "scope": "solver_sensitivity",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "original_eligible": False,
        "plan": p.PLAN,
        "forecast": p.LOCK,
        "assignments": records.JOBS,
        "record_index": records.INDEX,
        "original_index": records.old.INDEX,
        "lane_order": list(LANES),
        "outcomes": results,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for flag in ("raw", "fetch", "write"):
        cli.add_argument("--" + flag, action="store_true")
    opts = cli.parse_args()
    require(not opts.write or opts.raw or opts.fetch, "raw observations required")
    table = assess(opts.raw, opts.fetch)
    blob = formatted(table)
    if opts.write:
        with TARGET.open("xb") as sink:
            sink.write(blob)
    require(TARGET.read_bytes() == blob, "stale result")
    print(digest(blob), "HOLD")
    for key, v in table["outcomes"].items():
        print(
            key,
            v["hits_of_four"],
            "of four",
            v["step"]["different"],
            "step changes",
            v["tolerance"]["different"],
            "tolerance changes",
            v["unqualified_new"],
        )
