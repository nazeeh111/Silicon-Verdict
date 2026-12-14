"""Cross-check the independent clean Linux run against the first SV5 analysis."""

import argparse
import json

from asic.recurrence import archives
from manufacturing.records import digest, require

from .history import FOLDER

PIN = "9f0cc622d36160ff862cbb0607e92c6a4619c0cd14ad3dad9ca1846cd280d4b0"
PREFIX = "audit/deployment/results/"


def check(raw=False, fetch=False):
    f = FOLDER / "path-check.json"
    require(digest(f.read_bytes()) == PIN, "reference CI proof receipt")
    receipt = json.loads(f.read_bytes())
    record = archives.check(receipt, "path-check")
    h = record["files"]
    body = (FOLDER / "replay.json").read_bytes()
    data = json.loads(body)
    trial = data["uncut"]
    faults = trial["mutations"]
    names = {"replay.json", "solver.rpt", "reference.rpt"} | {
        k + ".rpt" for k in faults
    }
    require(
        set(h) == {PREFIX + k for k in names}
        and len(names) == 5
        and record["artifacts"][0]["selected"] == 5
        and h[PREFIX + "replay.json"] == digest(body),
        "live replay differs",
    )
    if raw or fetch:
        original = archives.raw(receipt, "path-check", fetch)

        def report(name):
            return original[PREFIX + name + ".rpt"].decode()

        require(
            original[PREFIX + "replay.json"] == body
            and [
                s.strip()
                for s in report("solver").splitlines()
                if "SAT proof finished" in s
            ]
            == data["sat"]["proof"]
            and f"PASS trials={trial['trials']} checks={trial['bus_reads']}"
            in report("reference").splitlines()
            and all(
                v in report(k)
                and "FATAL:" in report(k)
                and "PASS trials" not in report(k)
                for k, v in faults.items()
            ),
            "CI evidence",
        )
    return {
        "run": receipt["pin"]["run"],
        "case": digest(body),
        "negative_controls": sorted(faults),
        "raw": raw or fetch,
        "physical": False,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    print(check(args.raw, args.fetch))
