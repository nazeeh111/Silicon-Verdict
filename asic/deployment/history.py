"""Re-examine the SV5 reports with the same test applied to the new layouts."""

import argparse
import csv
import io
import json
import tempfile
from collections import Counter
from pathlib import Path

from asic.accumulator.study import unpack
from asic.recurrence import archives, gates
from characterization.library import verify
from manufacturing import recurrence
from manufacturing.records import digest, formatted, require

from . import confirm, stage, witness
from . import panel as p

FOLDER = p.BASE / "reference"
HISTORY = stage.previous.BASE / "records"
SOURCE = "audit/recurrence/analysis/two-held.json"
LOCK = "4a42882aebff2cd01db1d2ec863e5eca591b8a570e6e07ddfab9a82cbdc64fc0"
FOUR = ("direction", "settled_sides", "stable_sides", "single_bit")
PUBLISHED = {"ff": [20, 17, 14, 14], "tt": [16, 14, 13, 13], "ss": [17, 15, 14, 14]}


def inputs(raw=False, fetch=False):
    kit = recurrence.core_parts()
    files = recurrence.restore(kit)["two"]
    net = files["submission/" + stage.TOP + ".v"]
    design = files["final/def/" + stage.TOP + ".def"]
    src = json.loads((HISTORY / "feedback-screen.json").read_bytes())
    manifest = archives.check(src, "feedback-screen")
    block = (FOLDER / "two-held.json").read_bytes()
    require(
        digest(block) == LOCK == manifest["files"][SOURCE], "different SV5 timing data"
    )
    if raw or fetch:
        require(
            archives.raw(src, "feedback-screen", fetch)[SOURCE] == block,
            "different archive",
        )
    views = unpack(json.loads(block))
    arms = {
        k: {
            "task": t,
            "coefficients": [x, y],
            "methods": [m, n],
            "sha256": [digest(stage.previous.source(t, r).encode()) for r in (m, n)],
        }
        for k, (t, x, y, m, n, _) in zip(
            p.ARMS, stage.previous.ROSTER.values(), strict=True
        )
    }
    return net, design, arms, views


def products(case, roles):
    f = io.StringIO(newline="")
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(
        [
            "corner",
            "lane",
            "task",
            "method",
            "launch_bit",
            "output_bit",
            "period_fs",
            "limiting",
            "path_segments",
            *FOUR,
            "witness_a",
            "witness_b",
            "clock_skew_fs",
        ]
    )
    for row in case["rows"]:
        d = row["path"]
        job = roles[d["lane"]]
        writer.writerow(
            [
                row["corner"],
                d["lane"],
                job["task"],
                job["method"],
                d["launch"],
                d["bit"],
                row["period_fs"],
                int(row["limiting"]),
                len(d["path"]),
                *(row[k]["count"] for k in FOUR),
                *(row["ab"] or ("", "")),
                row["terms_fs"]["clock_skew"],
            ]
        )
    return f.getvalue().encode()


def summary(case):
    data = case["rows"]
    limits = [r for r in data if r["limiting"]]

    def distinct(x):
        return len({digest(formatted(u["path"])) for u in x})

    def census(x):
        return [sum(v[k]["count"] > 0 for v in x) for k in FOUR]

    return {
        "paths": len(data),
        "limiting": len(limits),
        "different_chains": distinct(data),
        "different_limits": distinct(limits),
        "order": list(FOUR),
        "all": census(data),
        "limit": census(limits),
        "by_corner": {
            c: census([v for v in data if v["corner"] == c]) for c in witness.CORNERS
        },
        "certified_by_bit": dict(
            sorted(Counter(str(v["path"]["bit"]) for v in data if v["ab"]).items())
        ),
    }


def check(recompute=False, eda=False, raw=False, fetch=False):
    source, design, arms, views = inputs(raw, fetch)
    gate_data = {"arms": {}, "net": digest(source), "panel": "dsp"}
    if recompute or eda:
        verify(fetch)
        case, probes = witness.audit(source, design, arms, "base", views)
        case["limiting"] = {
            name: case["limiting"][k]
            for name, k in zip(stage.previous.ROSTER, p.ARMS, strict=True)
        }
    else:
        case = json.loads((FOLDER / "paths.json").read_bytes())
    info = summary(case)
    require(
        info["by_corner"] == PUBLISHED
        and info["limit"] == [2, 0, 0, 0]
        and info["limiting"] == 36
        and info["paths"] == 288
        and digest(source) == case["net"]
        and digest(design) == case["def"],
        "SV5 endpoint inventory",
    )
    query, expect = confirm.model(source, case["rows"])
    if eda:
        stage.OUT.mkdir(parents=True, exist_ok=True)
        dry = Path(tempfile.mkdtemp(prefix="path-check-", dir=stage.OUT))
        print("Preserving simulation logs and solver input in", dry)
        job = gates.simulate(dry / "gates", source, gate_data, gate_data, extra=probes)
        status = confirm.run(source, case["rows"], dry / "sat")
    else:
        receipt = json.loads((FOLDER / "replay.json").read_bytes())
        status = receipt["sat"]
        job = receipt["uncut"]
    require(
        all(status[k] == v for k, v in expect.items())
        and status["model"] == digest(query.encode())
        and status["physical"] is False
        and status["proof"]
        == [
            "SAT proof finished - no model found: SUCCESS!",
            "SAT proof finished - model found: FAIL!",
        ]
        and job["netlist"] == status["netlist"] == case["net"]
        and job["device_tested"] is False
        and job["directed_snapshots"] == 2 * case["certified"]
        and set(job["mutations"]) == {"bad_data", "extra_pulse"},
        "proof scope",
    )
    raw_log = (FOLDER / "solver.json").read_bytes()
    require(
        digest(raw_log)
        == "d6160869a6d206acbc934199ca59fe12895d77fba0983052f9d58b173a5c51f8",
        "changed solver evidence",
    )
    logs = json.loads(raw_log)
    require(
        [s for s in logs["sat/query.log"].splitlines() if "SAT proof finished" in s]
        == status["proof"]
        and f"PASS trials={job['trials']} checks={job['bus_reads']}"
        in logs["gates/reference.log"].splitlines()
        and all(v in logs["gates/" + k + ".log"] for k, v in job["mutations"].items()),
        "solver evidence conflict",
    )
    require(
        digest((FOLDER / "replay.json").read_bytes())
        == "6d6e9224612b95463a0be471bedca35525c7d95b09f6924e1556d935e1b7aff3",
        "changed SV5 evidence receipt",
    )
    if recompute or eda:
        body, counts = gates.build(gate_data, gate_data, extra=probes)
        require(
            all(job[k] == v for k, v in counts.items())
            and job["testbench"] == digest(body.encode()),
            "gate replay",
        )
    blob = formatted(case)
    flat = products(case, p.assignments(arms, "base"))
    record = formatted(
        {
            "schema": "sv5-limits-1",
            "approved": False,
            "physical": False,
            "evidence": "recovered_model",
            "timing": LOCK,
            "coverage": info,
            "paths": digest(blob),
            "table": digest(flat),
            "uncut": job,
            "sat": status,
        }
    )
    for name, b in (("paths.json", blob), ("paths.csv", flat), ("replay.json", record)):
        f = FOLDER / name
        require(f.read_bytes() == b, "changed endpoint record " + name)
    print(digest(record), info)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument(
        "--read",
        action="store_true",
        help="enumerate all 65536 ordered state pairs again",
    )
    parser.add_argument(
        "--eda", action="store_true", help="also rerun SAT and the intact gate test"
    )
    opt = parser.parse_args()
    check(opt.read, opt.eda, opt.raw or opt.fetch, opt.fetch)
