"""Reconcile both original layouts, static margins and per-endpoint evidence."""

import argparse
import json
from manufacturing import calibration, contest
from manufacturing.records import digest, formatted, require
from . import endpoints
from .audit import REPORTS
from .screen import outline

LOCKS = {
    "calibration": (
        "25647c4536ba9de31e003222b268547bdb3793c3",
        "3b835aa8eae8277781a2e6b7fd63cacacd1b15fb4655a065acdc13643c076a62",
        "practice_calibration",
        "paired-calibration",
    ),
    "later": (
        "c2bfa787b115b76d8c96681c72cb033ba099a117",
        "32a0b603965d4bfec90f6025f601d6494ef1028721021bebf9011d8d7af4c6b5",
        "contest",
        "contest",
    ),
}
TRIALS = {"calibration": calibration, "later": contest}
RESULT = REPORTS / "screen.json"


def original(name, raw=False, fetch=False):
    project = TRIALS[name]
    vehicle = project.verify_sources()
    sha, receipt, experiment, subfolder = LOCKS[name]
    record = project.PUBLIC.parent / "analysis-receipt.json"
    require(digest(record.read_bytes()) == receipt, "analysis receipt")
    manifest = json.loads(record.read_bytes())
    payload = project.PUBLIC.read_bytes()
    dest = f"audit/{subfolder}/reports/implementation.json"
    require(
        len(manifest["files"]) == 28 and manifest["files"][dest] == digest(payload),
        "different original analysis",
    )
    data = json.loads(payload)
    require(
        data["vehicle_sha256"] == project.VEHICLE
        and data["roster_sha256"] == project.COMMITMENT
        and data["tasks"] == [item["task"] for item in vehicle["chosen"]]
        and data["transition"]["registers"] == 392
        and data["timing"]["tt"]["library_sha256"] == data["transition"]["liberty"],
        "wrong vehicle or views",
    )
    if raw or fetch:
        info, files, _ = project.inspect(fetch)
        require(
            all(data[k] == v for k, v in info.items()), "product does not match report"
        )
        reports = endpoints.load(sha, receipt, fetch)
        require(reports[dest] == payload, "changed timing evidence")
        return endpoints.recount(
            data, files, reports, f"audit/experiments/{experiment}/"
        )
    return outline(data)


def baseline(raw=False, fetch=False):
    result = {k: original(k, raw, fetch) for k in LOCKS}
    require(
        result["calibration"]["gds_sha256"] != result["later"]["gds_sha256"],
        "same layout",
    )
    for label, row in result.items():
        for bank in row["diagnostics"]["held"]["banks"]:
            (main,) = [v for v in bank["screens"] if v["radius_ps"] == 25]
            print(
                label,
                bank["task"],
                "minimum gap",
                bank["worst_gap_fs"],
                "fs, blocked",
                main["blocked"],
            )
    return result


def audit(raw=False, fetch=False):
    data = baseline(raw, fetch)
    require(formatted(data) == RESULT.read_bytes(), "different static decisions")
    print("Practice designs only. No admissible measurement records.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--raw", action="store_true", help="verify the public objects already present"
    )
    p.add_argument(
        "--fetch",
        action="store_true",
        help="fetch the pinned public objects and verify",
    )
    a = p.parse_args()
    audit(raw=a.raw, fetch=a.fetch)
