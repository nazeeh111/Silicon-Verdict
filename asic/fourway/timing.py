"""Characterize registered four-way layouts under a fixed sampling command.

The unmodified extracted view supplies register timing, uncertainties, clock
arrival, net delays, standard cell models and control costs. No chip is driven.
"""

import argparse
import json
import re
import subprocess
from decimal import Decimal
from pathlib import Path

from asic.accumulator import devices
from asic.accumulator.proof import state_map
from asic.accumulator.study import pack
from asic.recurrence import gates, held, replay
from characterization.library import CMOS, verify
from characterization.paired.replay import evaluate
from characterization.toggle.run import library
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import chains as c
from . import delivery, logic
from . import stage as s

JOBS = {"four": "feedback-compact", "exchange4": "feedback-permuted"}
OUTPUT = s.OUT / "reports"
PERIOD = 20_000_000
# Neither echo depends on the prior state in capture mode. count[0] is tied high.
# The unexpected-command flag may have a residual feedback arc. Include every
# reported control bit in the ceiling, also when constant propagation is partial.
ACTIVE = set(range(8, 40)) | set(range(48, 120)) | {121, 122}
CONTROL = frozenset((0, 1, 2, 3, 4, 5, 14, 15))


def pins(net):
    return {name: index for name, (index, _) in state_map(net.decode()).items()}


def check_held(index, reports, opens):
    """Check every endpoint in both timing directions before taking any maximum."""
    require(
        len(index) == 124 and set(index.values()) == set(range(124)), "state identity"
    )
    for name in ("limits", "setup", "fanout"):
        require(not reports[name + ".rpt"].strip(), "electrical exception " + name)
    pulse = reports["pulse.rpt"]
    require("slack (MET)" in pulse and "VIOLATED" not in pulse, "pulse width")
    ann = reports["annotation.rpt"].strip().splitlines()
    missing = [x.strip() for x in ann[1:-1]]
    require(
        ann[0] == f"Found {len(missing)} unannotated drivers."
        and ann[-1] == "Found 0 partially unannotated drivers."
        and len(missing) == len(set(missing))
        and all(re.fullmatch(r"clkload\d+/[XY]", p) and p in opens for p in missing),
        "lost parasitic loads",
    )
    rows = {}
    for mode in ("reg", "held"):
        for kind in ("max", "min"):
            file = f"{mode}_{kind}"
            items = json.loads(reports[file + ".json"], parse_float=Decimal)["checks"]
            bybit = {}
            for item in items:
                q, d = item["startpoint"], item["endpoint"]
                require(
                    item["path_type"] == kind
                    and item["type"] == "check"
                    and d.endswith("/D")
                    and q.endswith("/Q")
                    and d[:-2] in index
                    and q[:-2] in index,
                    "bad register edge",
                )
                start, end = index[q[:-2]], index[d[:-2]]
                require(
                    start // 8 == end // 8 and end not in bybit,
                    "foreign driver or repeated capture",
                )
                slack = Decimal(item["slack"]) * 10**15
                require(slack.is_finite() and 0 < slack < 25_000_000, "bad slack")
                bound = round(slack)
                bybit[str(end)] = {
                    "start": start,
                    "slack_fs": bound,
                    "fs": PERIOD - bound if kind == "max" else bound,
                }
            expected = set(range(124)) if mode == "reg" else ACTIVE
            require(
                expected <= set(map(int, bybit)),
                f"missing {file} endpoints {sorted(expected - set(map(int, bybit)))}",
            )
            rows[file] = bybit
    maximum = rows["held_max"]
    costs = {}
    for key, row in maximum.items():
        k = str(int(key) // 8)
        costs[k] = max(costs.get(k, 0), row["fs"])
    require(
        all(costs.get(str(lane), 0) > 0 for lane in (1, 2, 3, 4, 14, 15, *c.LANES)),
        "unresolved periods",
    )
    controls = {k: v for k, v in costs.items() if int(k) in CONTROL}
    return {
        "coverage": {k: len(v) for k, v in rows.items()},
        "registers": rows,
        "bank_fs": costs,
        "controls_fs": controls,
        "ceiling_fs": max(controls.values()),
        "worst_slack_fs": {
            k: min(r["slack_fs"] for r in v.values()) for k, v in rows.items()
        },
        "unconnected": sorted(missing),
        "script_sha256": digest(held.script().encode()),
    }


def run_held(exe, source, folder):
    reports = {}
    for corner in CORNERS:
        where = folder / corner
        where.mkdir(parents=True, exist_ok=False)
        for name, body in zip(
            ("chip.v", "chip.sdc", "chip.spef"), source[1:4], strict=True
        ):
            (where / name).write_bytes(body)
        (where / "cells.lib").write_bytes(library(corner).read_bytes())
        (where / "held.tcl").write_text(held.script())
        result = subprocess.run(
            [exe, "-no_init", "-no_splash", "-exit", "held.tcl"],
            cwd=where,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=420,
            check=False,
        )
        (where / "transcript.log").write_text(result.stdout)
        require(
            result.returncode == 0
            and "Error:" not in result.stdout
            and "Warning:" not in result.stdout
            and "REGISTER_CENSUS 124" in result.stdout
            and "SV5_HELD_DONE" in result.stdout,
            result.stdout[-1000:],
        )
        reports[corner] = {
            f.name: f.read_text()
            for f in where.iterdir()
            if f.suffix in (".json", ".rpt")
        }
    return reports


def queries(graph):
    out = {}
    for item in graph["trials"]:
        for lane, path in item["paths"].items():
            for corner in CORNERS:
                uid = item["name"] + "-" + corner + "-" + lane
                require(uid not in out, "duplicate test")
                out[uid] = (path, replay.command(path, corner))
    return out


def timing(index, graph, opens, raw):
    records = raw["held"]
    commands = queries(graph)
    directed = raw["directed"]
    require(
        set(records) == set(CORNERS) and set(commands) == set(directed),
        "missing timing cases",
    )
    base = {k: check_held(index, records[k], opens) for k in CORNERS}
    selected = {}
    for uid, (path, script) in commands.items():
        result = evaluate("period", path, directed[uid])
        if result["status"] == "exact":
            require(result["required_fs"] > 0, "non-positive delay")
        selected[uid] = {
            **result,
            "script": digest(script.encode()),
            "report": digest(directed[uid].encode()),
        }
    return {"static": base, "directed": selected}


def make(mode, exe, fetch, processes):
    verify(fetch)
    c.original()
    devices.audit(mode)
    source = delivery.record(mode, fetch)
    release, net = source[:2]
    index = pins(net)
    graph = c.read(mode)
    require(
        formatted(c.census(mode, source)) == formatted(graph), "placed connectivity"
    )
    dest = s.OUT / mode
    proof = logic.proof(mode, net.decode(), dest / "proof", processes)
    c.check_proof(proof, release["netlist"])
    args, kw = c.arguments(graph)
    simulation = gates.simulate(dest / "cases", net, *args, **kw)
    print("Stored words and internal path checks", simulation, flush=True)
    sample = dest / "bus"
    (sample / "test").mkdir(parents=True)
    (sample / "test/tb.sv").write_text(s.bench(mode))
    (sample / "chip.v").write_bytes(net)
    sources = [
        str(CMOS / "verilog" / f"sg13cmos5l_{kind}.v") for kind in ("udp", "stdcell")
    ]
    masks = logic.simulation(sample, [*sources, "chip.v"], s.STANDARD)
    issue = run_held(exe, source, dest / "static")
    queue = queries(graph)
    print("Directed requests", len(queue), flush=True)
    responses = replay.run(exe, dest / "paths", source, queue, processes)
    raw = {"held": issue, "directed": responses}
    opens = json.loads((delivery.DEVICES / (mode + ".json")).read_bytes())["opens"]
    answers = timing(index, graph, opens, raw)
    record = {
        "mode": mode,
        "source": digest(formatted(release)),
        "state": index,
        "controls": opens,
        "chains": digest(formatted(graph)),
        "plan": s.PLAN,
        "physical": False,
        "approved": False,
        "schema": "sv-four-timing-1",
        "evidence": "asic_timing_and_logic",
        "libraries": {k: digest(library(k).read_bytes()) for k in CORNERS},
        "gates": simulation,
        "masks": masks,
        "proof": proof,
        "responses": pack(raw),
        "answers": answers,
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    delivery.save(OUTPUT / (mode + ".json"), formatted(record), True)
    for k, a in answers["static"].items():
        print("HELD", mode, k, a["bank_fs"], "control", a["ceiling_fs"])
    for uid, answer in answers["directed"].items():
        print("PATH", uid, answer.get("required_fs", answer["status"]))
    return record


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=JOBS)
    p.add_argument("--sta", type=Path, required=True)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--jobs", choices=(1, 2, 3, 4), type=int, default=2)
    a = p.parse_args()
    make(a.mode, a.sta.resolve(), a.fetch, a.jobs)
