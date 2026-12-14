"""Freeze three readout predictions at the two guarded subtraction openings."""

import argparse
import json
from decimal import Decimal
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ..pulses import check, replay

HERE = Path(__file__).resolve().parent
PLAN = "a249a7e422526988d9eddf2e21142d6ccc29a20c7218aae4d9dedd77b3228c65"
PREDICTION = "5bce89fa98e8567c678e70c5a9ca137fd2b18e15e485e9aac6b2ed477093e043"
PERIODS = {
    "conventional": (2809875, 3982174, 6064867),
    "graph": (2604034, 3672700, 5539395),
}
VIEWS = ("ff", "tt", "ss")
PROTOCOL = ("wide", "center", "fine", "shift")
BASE = HERE / "frozen.json"


def run():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "changed plan")
    locked = (check.ROOT / "result.json").read_bytes()
    require(digest(locked) == PREDICTION, "wrong digital test")
    plan = replay.plans()[0]["later"]
    results = json.loads(locked)["probes"]
    index = check.receipts.sources("pulses")
    baseline = check.baseline.lock()[0]["later"]
    data = check.read("later", plan, index, baseline["netlist_sha256"])
    trials = {}
    for arm, periods in PERIODS.items():
        name = "sub_" + arm
        row = plan["comparisons"][name]
        v = row["chosen"]["executed"]
        a, b, x, y = v["stimulus"]
        require(
            (a, x, v["output"]) == (0, 0, 7)
            and (b, y) == ((0, 2) if arm == "conventional" else (8, 0)),
            "wrong word",
        )
        old, new = [((-q) & 255) >> 7 for q in (b, y)]
        d = results[name]["executed"]
        require(d["order"] == "alternative" and old != new, "no contrast")
        openings = d["joint"]["sensitivity"]["25"]
        cases = {}
        for c, p in zip(VIEWS, periods, strict=True):
            require(
                openings["qualifies"]
                and openings["intervals"][c]["midpoint_twice_fs"] == p,
                "wrong clock",
            )
            times = [
                data[f"{name}/executed/{c}/{lane}"]["arrival_fs"]
                for lane in row["lanes"]
            ]
            cases[c] = {
                "period_ps": str(Decimal(p) / 2000),
                "arrival_fs": times,
                "bits": {
                    "guarded": [old, old, new, new],
                    "arrival": [old if t * 2 > p else new for t in times],
                    "all_new": [new] * 4,
                },
            }
        trials[arm] = {
            "corner": cases,
            "lanes": row["lanes"],
            "stimulus": v["stimulus"],
            "old": old,
            "new": new,
        }
    return {
        "plan": PLAN,
        "digital_sha256": PREDICTION,
        "physical": False,
        "gds_sha256": plan["layout"],
        "trials": trials,
    }


def freeze(write=False):
    d = formatted(run())
    if write:
        with BASE.open("xb") as f:
            f.write(d)
    require(BASE.read_bytes() == d, "changed predictions")
    return json.loads(d)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    out = freeze(cli.parse_args().write)
    for k, t in out["trials"].items():
        for c, record in t["corner"].items():
            print(k, c, record["period_ps"], record["bits"])
