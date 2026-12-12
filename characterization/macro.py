"""Map the whole chip for SG13CMOS5L, audit lane identity and run the gate scoreboard."""

import argparse
import gzip
import hashlib
import json
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

from library import CMOS, HERE, LIB, ROOT, verify
from map_cells import OUT
from timing import REG, design, evaluate, shapes, view

sys.path.insert(1, str(ROOT / "scripts"))
from chip import mapping

CHIP = OUT / "cmos5l"
TOP = "tt_um_silicon_verdict"
FLOW = """read_verilog ../../../src/project.v
synth -flatten -noabc -top tt_um_silicon_verdict
read_liberty -lib -ignore_miss_func ../../../.work/cmos/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib
dfflibmap -liberty ../../../.work/cmos/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib
abc -liberty ../../../.work/cmos/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib
clean
check -assert
stat -liberty ../../../.work/cmos/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib
write_json chip.json
write_verilog -noattr chip.v
"""


def run(cmd, log, timeout):
    with (CHIP / log).open("wb") as stream:
        subprocess.run(
            cmd,
            cwd=CHIP,
            stdout=stream,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=timeout,
        )
    return (CHIP / log).read_text()


def synthesize(frozen=False):
    CHIP.mkdir(parents=True, exist_ok=True)
    (CHIP / "flow.ys").write_text(FLOW)
    if frozen:
        receipts = [
            json.loads((HERE / "results" / f"{layout}.json").read_text())["inputs"]
            for layout in ("paired", "swapped")
        ]
        for path in (
            ROOT / "src/project.v",
            HERE / "cmos5l.json",
            ROOT / "data/selection.json",
        ):
            if any(sha(path) != r[path.name] for r in receipts):
                raise ValueError("stale frozen graph input " + path.name)
        for name in ("chip.v", "chip.json"):
            with gzip.open(HERE / "results" / (name + ".gz")) as stream:
                raw = stream.read(2_000_000)
            if any(hashlib.sha256(raw).hexdigest() != r[name] for r in receipts):
                raise ValueError("frozen mapping mismatch " + name)
            (CHIP / name).write_bytes(raw)
    else:
        run(["yosys", "-s", "flow.ys"], "flow.log", 600)
    # Use the supplied cell truth tables and UDPs unmodified. No SDF annotation.
    model = CMOS / "verilog"
    run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "tb",
            "-o",
            "gate.vvp",
            str(model / "sg13cmos5l_udp.v"),
            str(model / "sg13cmos5l_stdcell.v"),
            "chip.v",
            "../../../test/tb.sv",
        ],
        "compile.log",
        600,
    )


def standard_cells():
    raw = (CHIP / "chip.json").read_text()
    module = json.loads(raw)["modules"][TOP]
    for name in list(module["cells"]):
        c = module["cells"][name]
        if c["type"] == "$scopeinfo":
            del module["cells"][name]
            continue
        if not c["type"].startswith("sg13cmos5l_"):
            raise ValueError("unexpected cell " + c["type"])
        # Canonical names after checking byte equality of the relevant tables.
        c["type"] = c["type"].replace("sg13cmos5l_", "sg13g2_")
    return module


def inventory(module):
    drivers = {}
    for name, cell in module["cells"].items():
        for pin, direction in cell["port_directions"].items():
            (wire,) = cell["connections"][pin]
            if direction == "output":
                if wire in drivers:
                    raise ValueError(f"multiply driven {wire}")
                drivers[wire] = name
    return drivers


def boundary(module, drivers, lane):
    def bits(name):
        return module["netnames"][f"lane_{lane}.{name}"]["bits"]

    def ff(q):
        c = module["cells"][drivers[q]]
        if (
            c["type"] != REG
            or c["connections"]["CLK"] != module["ports"]["clk"]["bits"]
        ):
            raise ValueError("missing or wrongly clocked register")
        return c["connections"]["D"][0]

    a, b = bits("a_q"), ([] if lane == 0 else bits("b_q"))
    capture = bits("sampled")
    qset = set(a + b + capture)
    if len(qset) != (16 if lane == 0 else 24):
        raise ValueError("registers were merged")
    for q in qset:
        ff(q)
    ends = list(map(ff, capture))
    cone = {}
    visited = set()

    def trace(w):
        if w in visited:
            return
        visited.add(w)
        if w in a + b:
            return
        gate = drivers[w]
        c = module["cells"][gate]
        if c["type"] == REG:
            raise ValueError(f"lane {lane} shares launch with another lane")
        cone[gate] = c
        for p, v in c["connections"].items():
            if c["port_directions"][p] == "input":
                trace(v[0])

    for d in ends:
        trace(d)
    if not set(a + b) <= visited:
        raise ValueError("omitted launch bits")
    if lane == 0 and ends != a:
        raise ValueError("broken echo")
    dut = {
        "cells": cone,
        "ports": {k: {"bits": v} for k, v in zip(("a", "b", "y"), [a, b, ends])},
    }
    return {drivers[q] for q in qset}, dut


def extra_load(module, dut, corner):
    """Include fanout back into launch enables and anywhere outside the data cone."""
    loads = defaultdict(float)
    inputs = dut["ports"]["a"]["bits"] + dut["ports"]["b"]["bits"]
    wires = set(inputs)
    for c in dut["cells"].values():
        for p, v in c["connections"].items():
            if c["port_directions"][p] == "output":
                wires.add(v[0])
    for name, cell in module["cells"].items():
        if name in dut["cells"]:
            continue
        for p, (w,) in cell["connections"].items():
            if w in wires and cell["port_directions"][p] == "input":
                loads[w] += view(corner, cell["type"])[1][p]
    for w in dut["ports"]["y"]["bits"]:
        loads[w] -= view(corner, REG)[1]["D"]
    if any(v < -1e-9 for v in loads.values()):
        raise ValueError("missing capture load")
    return loads


def audit(module):
    drivers = inventory(module)
    groups = {}
    lanes = mapping(json.loads((ROOT / "data/selection.json").read_text()))
    records = []
    for i, label in enumerate(lanes[:-1]):
        ffs, dut = boundary(module, drivers, i)
        for cell in ffs | set(dut["cells"]):
            if cell in groups:
                raise ValueError("shared data logic " + cell)
            groups[cell] = i
        summary = {
            "lane": i,
            "name": label,
            "flops": len(ffs),
            "logic": len(dut["cells"]),
        }
        if i:
            graph = design(dut)
            for corner in LIB:
                t = evaluate(graph, corner, wire_pf=extra_load(module, dut, corner))
                for k in ["required_ps", "hold_margin_ps", "clipped"]:
                    summary[f"{corner}_{k}"] = t[k]
        records.append(summary)
    counts = Counter(c["type"] for c in module["cells"].values())
    if counts[REG] != 392:
        raise ValueError("expected 392 flops")

    def area(names):
        return round(
            sum(
                w * h for n in names for w, h in [shapes()[module["cells"][n]["type"]]]
            ),
            4,
        )

    logic = {
        n
        for n, i in groups.items()
        if 2 <= i <= 13 and module["cells"][n]["type"] != REG
    }
    all_area = area(module["cells"])
    return {
        "domain": "mapped_cmos5l_functional",
        "cells": sum(counts.values()),
        "flops": counts[REG],
        "total_um2": all_area,
        "liberty_area_um2": round(
            sum(view("tt", k)[0] * n for k, n in counts.items()), 5
        ),
        "competing_combinational_um2": area(logic),
        "remaining_um2": round(all_area - area(logic), 4),
        "independent_registers": len(groups) - sum(r["logic"] for r in records),
        "lanes": records,
    }, groups


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exhaustive", action="store_true")
    parser.add_argument(
        "--simulation-timeout",
        type=int,
        metavar="SECONDS",
        help="optional positive wall limit for vvp. The HDL has its own time limit",
    )
    parser.add_argument(
        "--frozen",
        action="store_true",
        help="restore and simulate the exact published mapping",
    )
    parser.add_argument("--out", type=Path, default=CHIP / "audit.json")
    a = parser.parse_args()
    if a.simulation_timeout is not None and a.simulation_timeout < 1:
        parser.error("--simulation-timeout requires a positive number of seconds")
    verify()
    synthesize(a.frozen)
    result, _ = audit(standard_cells())
    n = 65536 if a.exhaustive else 256
    log = run(
        ["vvp", "-i", "gate.vvp", f"+n={n}"], "simulation.log", a.simulation_timeout
    )
    if f"PASS trials={n + 20} checks={(n + 20) * 55}" not in log:
        raise ValueError("incomplete gate scoreboard")
    result.update(
        mapping_source="replayed" if a.frozen else "resynthesized",
        trials=n + 20,
        checks=(n + 20) * 55,
        source_sha256=sha(ROOT / "src/project.v"),
        test_sha256=sha(ROOT / "test/tb.sv"),
        flow_sha256=sha(CHIP / "flow.ys"),
        netlist_sha256=sha(CHIP / "chip.v"),
        model_manifest_sha256=sha(HERE / "cmos5l.json"),
    )
    a.out.write_text(json.dumps(result, indent=2) + "\n")
    print(
        result["total_um2"], "um2", result["cells"], "cells", result["flops"], "flops"
    )
    print(log)


if __name__ == "__main__":
    main()
