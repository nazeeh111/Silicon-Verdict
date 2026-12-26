"""Extract actual placement settings from OpenROAD output on the GDS job."""

import argparse
import json
import re
import subprocess
from decimal import Decimal
from pathlib import Path

from manufacturing.records import formatted, require

from .. import delivery as original
from . import delivery, stage

HERE = stage.HERE / "records"
JOBS = {
    76: {"carrybase": 156301002415, "carryflipbase": 156301027813},
    78: {"carrybase": 160562997826, "carryflipbase": 160563264299},
}


def read(log):
    def one(expr):
        (value,) = re.findall(expr, log)
        return value

    wanted = one(r"\+ global_placement -density (\d+\.\d+) ")
    initial = one(r"GPL-0023\] Placement target density:\s+(\d+\.\d+)")
    limit = one(r"GPL-1004\] Minimum Feasible Density\s+(\d+\.\d+)")
    changes = re.findall(r"GPL-0063\] New Target Density:\s+(\d+\.\d+)", log)
    best = re.findall(
        r"GPL-0057\] Target density at minimum routing congestion:\s+(\d+\.\d+)", log
    )
    require(len(best) <= 1, "ambiguous adjustment")
    return {
        "requested": wanted,
        "initial": initial,
        "minimum": limit,
        "warning": "GPL-0302" in log,
        "adjustments": changes,
        "at_minimum_congestion": best[0] if best else None,
        "abc_combinational_diagnostic": log.count(
            "ABC: Error: The network is combinational."
        ),
    }


def check(row, target, mode, job, pair):
    require(
        row["run"] == pair.PINS[mode]["run"]
        and row["job"] == job
        and row["mode"] == mode
        and row["target"] == target,
        "wrong build log",
    )
    require(row["physical"] is row["approved"] is False, "classification")
    x = row["placement"]
    want, minimum, actual = [Decimal(x[k]) for k in ("requested", "minimum", "initial")]
    require(
        want * 100 == target
        and 0 < minimum <= actual <= 1
        and x["warning"] is (want < minimum)
        and all(0 < Decimal(v) <= 1 for v in x["adjustments"]),
        "inconsistent placement settings",
    )
    return x


def verify(logs=None, pairs=None, home=HERE):
    data = json.loads((home / "placement.json").read_bytes())
    if pairs is None:
        pairs = {76: (JOBS[76], original), 78: (JOBS[78], delivery)}
    require(len(data) == sum(len(jobs) for jobs, _ in pairs.values()), "wrong count")
    result = {}
    for target, (jobs, pair) in pairs.items():
        for mode, job in jobs.items():
            (doc,) = [record for record in data if record["job"] == job]
            row = check(doc, target, mode, job, pair)
            result[target, mode] = row
            if logs:
                text = (logs / (str(job) + ".txt")).read_text()
                require(row == read(text), "different OpenROAD log")
            print(
                target,
                mode,
                row["initial"],
                row["minimum"],
                len(row["adjustments"]),
                row["at_minimum_congestion"],
            )
    return result


def download(job):
    return subprocess.check_output(
        ["gh", "api", f"repos/nazeeh111/Silicon-Verdict/actions/jobs/{job}/logs"],
        text=True,
    )


def fresh(pairs):
    for target, (jobs, pair) in pairs.items():
        for mode, job in jobs.items():
            yield {
                "target": target,
                "mode": mode,
                "run": pair.PINS[mode]["run"],
                "job": job,
                "placement": read(download(job)),
                "physical": False,
                "approved": False,
            }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--logs",
        type=Path,
        help="read previously downloaded GDS job logs named JOB.txt",
    )
    p.add_argument(
        "--live",
        action="store_true",
        help="compare derived values with current public job logs while available",
    )
    args = p.parse_args()
    matched = verify(args.logs)
    for mode in stage.MODES:
        a, b = matched[76, mode].copy(), matched[78, mode].copy()
        for fields in (a, b):
            del fields["requested"]
        require(
            a == b and a["initial"] == "0.8000" and a["warning"],
            "different effective target",
        )
    if args.live:
        results = list(fresh({76: (JOBS[76], original), 78: (JOBS[78], delivery)}))
        require(
            formatted(results) == (HERE / "placement.json").read_bytes(),
            "job log changed",
        )
