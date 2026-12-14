"""Rebuild and time the locked first vehicle of the transfer rehearsal. No device access."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

from characterization.library import verify
from . import contest
from .records import HERE, compare, digest, formatted, require

ROOT = HERE.parent
BASE = ROOT / "bench/lineage"
REPORTS = BASE / "implementation"
PUBLIC = REPORTS / "implementation.json"
WORK = ROOT / "build/paired-calibration"
VEHICLE = "99ca23e9d3989f0e2ea76a659bdef68320d1afde299765a67a4c13eb2815fed5"
COMMITMENT = "6f4cc37a0f1b2f01c173221789015e1a0cc78ebfec861e868442b8a79c035b70"
WORKFLOW = ".github/workflows/calibration-layout.yml"
PAIR = ((1, 1), (3, 5))
RUNS = {"first": "49249651693", "second": "49249656955"}


def verify_sources():
    body = (BASE / "calibration-vehicle.json").read_bytes()
    require(
        digest(body) == VEHICLE
        and digest((BASE / "roster/roster.json").read_bytes()) == COMMITMENT,
        "wrong calibration roster",
    )
    v = json.loads(body)
    require(
        v["role"] == "practice"
        and v["physical"] is False
        and v["approved_for_submission"] is False
        and v["roster_sha256"] == COMMITMENT
        and v["beacon"] == "27".zfill(64)
        and [r["task"] for r in v["chosen"]] == ["add", "fir35"],
        "only the two locked examples",
    )
    for j, pair in enumerate(PAIR):
        for i in range(3):
            require(
                v["implementations"][f"set{j}_design{i}"]["coefficients"] == list(pair),
                "inconsistent arithmetic",
            )
    return v


def materialize(dest):
    v = verify_sources()
    project = dest / "chip"
    subprocess.run(
        [
            sys.executable,
            "benchmark/vehicle.py",
            "build",
            "--roster",
            BASE / "roster",
            "--commitment",
            COMMITMENT,
            "--beacon",
            "27".zfill(64),
            "--out",
            project,
        ],
        cwd=ROOT,
        check=True,
        timeout=300,
    )
    require(
        digest((project / "vehicle.json").read_bytes()) == VEHICLE, "different vehicle"
    )
    for name, key in v["checks"].items():
        require(digest((project / name).read_bytes()) == key, "changed member " + name)
    subprocess.run(
        [sys.executable, "chip_score.py", "self-test"],
        cwd=project,
        check=True,
        timeout=300,
    )
    return project


def inspect(fetch=False, name="first"):
    pin = json.loads((REPORTS / (name + ".json")).read_bytes())
    require(pin["run"] == RUNS[name], "unregistered calibration build")
    return contest.inspect_vehicle(pin, verify_sources(), VEHICLE, WORKFLOW, fetch)


def compare_runs(fetch=False):
    records = []
    for name in RUNS:
        _, files, _ = inspect(fetch, name)
        meta = json.loads(files["manifest.json"])
        records.append((meta, {k: files[k] for k in meta["files"]}))
    require(
        records[0][0]["head_sha"] == records[1][0]["head_sha"], "different revisions"
    )
    result = compare(records)
    reference = REPORTS / "reproduction.json"
    if reference.exists():
        require(reference.read_bytes() == formatted(result), "reproduction drift")
    return result


def regenerate(sta, fetch=False):
    verify()
    info, files, _ = inspect(fetch)
    WORK.mkdir(exist_ok=True, parents=True)
    contest.analyze_vehicle(
        sta, info, files, PAIR, WORK, "practice_calibration", materialize, PUBLIC
    )


def main():
    opts = argparse.ArgumentParser(description=__doc__)
    opts.add_argument("--fetch", action="store_true")
    mode = opts.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inspect", action="store_true")
    mode.add_argument("--out", type=Path)
    mode.add_argument("--sta", type=Path)
    mode.add_argument("--repeat", action="store_true")
    a = opts.parse_args()
    if a.out:
        from .calibration_package import make_kit

        make_kit(a.out, a.fetch)
    elif a.sta:
        regenerate(a.sta, a.fetch)
    elif a.repeat:
        result = compare_runs(a.fetch)
        WORK.mkdir(exist_ok=True, parents=True)
        (WORK / "reproduction.json").write_bytes(formatted(result))
        print(result["exact_files"], "exact files of", result["total_files"])
        print("Geometry excluding timestamps", result["gds_normalized_sha256"])
    else:
        print(formatted(inspect(a.fetch)[0]).decode())


if __name__ == "__main__":
    main()
