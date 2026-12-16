"""Supplementary clock attribution for the earlier 124-bit coupled simulations.

The original verifiers bind each measurement to its individual receipt.
Here the three series use a common retained-record test of edge ownership.
"""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import eligibility as e

HERE = Path(__file__).resolve().parent
OUT = HERE / "historical.json"


def recover(filename, observation):
    q = observation["checkpoints"]
    end = 1000 * (q["window_ps"][1] + 200)
    e.aligned(q["terminal"])
    record = e.ownership(q["nets"], end)
    peak = max(q["idle"].values())
    require(
        set(q["idle"]) == set(e.CHANNELS)
        and all(type(v) is int and v >= 0 for v in q["idle"].values()),
        "idle summaries",
    )
    # The upper end of the rounding bin must also meet the criterion.
    require(2 * peak + 1 <= 400, "cannot qualify an idle level from this rounding bin")
    require(not record["errors"], "missing or late local pulse in " + str(filename))
    return {
        "trace_file": str(filename.relative_to(HERE.parent)),
        "source_sha256": digest(filename.read_bytes()),
        "idle_upper_ppm": 1000 * peak + 500,
        **record,
    }


def replay(record=False):
    data = {}
    for label, pattern, n in (
        ("prior", "carrier/records/gmin/*/bank/*/*-score.json", 9),
        ("grid", "words/records/*/*/word-summary.json", 42),
        ("width", "width/records/*/*/width-summary.json", 22),
    ):
        items = []
        for file in sorted(HERE.parent.glob(pattern)):
            body = json.loads(file.read_bytes())
            readings = {"original": body} if label == "prior" else body["outcomes"]
            for k, obs in sorted(readings.items()):
                items.append({"setting": k, **recover(file, obs)})
        require(
            len(items) == n
            and len({(r["trace_file"], r["setting"]) for r in items}) == n,
            "series denominator",
        )
        data[label] = items
        print(
            label,
            n,
            "traces, min clearance",
            min(z["min_clearance_fs"] for z in items),
            "fs, idle upper bound",
            max(z["idle_upper_ppm"] for z in items),
            "ppm",
        )
    points = [r for group in data.values() for r in group]
    result = formatted(
        {
            "evidence": "historical_clock_recheck",
            "physical": False,
            "approved": False,
            "local_pulses": sum(r["local_pulses"] for r in points),
            "disclosure": digest(e.DISCLOSURE.read_bytes()),
            "checks": data,
        }
    )
    if record:
        with OUT.open("xb") as f:
            f.write(result)
    require(OUT.read_bytes() == result, "historical eligibility drift")
    print(digest(result))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    replay(p.parse_args().record)
