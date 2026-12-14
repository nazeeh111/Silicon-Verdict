"""Reconstruct the common witnesses and cross-check the cell Verilog in Icarus."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from benchmark.product import asic, rank
from benchmark.product.sources import WORK, dump, need, put, sha
from benchmark.product.truth import product
from characterization.library import CMOS, FIVE

from . import common, coverage, pairs, solver

PINS = {
    "placed": "f0be0d55218e6ea6810af9de53c6fcb0f469e4f44d5844a13ca0d87673e9fb5c",
    "mapped": "26835f986bd291596107d8d371b207afa18bff8b60142251141f8fc1c272572e",
}


def bench(cores, checks):
    modules = []
    cases = []
    names = sorted(checks)
    vectors = 0
    seen = 0
    for j, name in enumerate(names):
        circuit = cores[name]
        code, indices = solver.raw_gates(circuit, "probe" + str(j), True)
        modules.append(code)
        cases.append(
            f"  wire [15:0] y{j}; wire [{len(indices) - 1}:0] g{j}; probe{j} c{j}(word,y{j},g{j});"
        )
    cases.append("  initial begin")
    for j, name in enumerate(names):
        circuit = cores[name]
        _, indices = solver.raw_gates(circuit, "probe" + str(j), True)
        for u, v in sorted(checks[name]):
            arm = pairs.answer(u, v)
            cases.append(f"    mask=16'd{arm['mask']};")
            for k, w in enumerate((u, v)):
                expected = v if k == 0 else arm["q2"]
                full = sum(
                    pairs.level(circuit.values[t], w) << i for t, i in indices.items()
                )
                size = len(indices)
                cases.append(f"    word=16'd{w}; #100;")
                if vectors == 0 and k == 0:
                    cases.append(
                        '    if($test$plusargs("bad")) begin word=word ^ 1; #100; end'
                    )
                cases.append(
                    f'    if(g{j}!=={size}\'h{full:x}) $fatal(1,"probe mismatch {name} {w}");'
                )
                cases.append(
                    f"    if(y{j}!==16'd{product(w)} || (y{j} ^ mask)!==16'd{expected}) $fatal(1,\"product mismatch {name}\");"
                )
                seen += size
            vectors += 1
    marker = f"PASS {vectors} transitions {seen} settled bits"
    cases.extend([f'    $display("{marker}"); $finish;', "  end", "endmodule", ""])
    return "\n".join(
        [
            "`timescale 1ns/1ps",
            *modules,
            "module tb;",
            "  reg [15:0] word,mask;",
            *cases,
        ]
    ), marker


def simulate(cores, checks):
    body, mark = bench(cores, checks)
    need(checks, "no examples")
    inputs = {}
    for name in ("sg13cmos5l_udp.v", "sg13cmos5l_stdcell.v"):
        path = CMOS / "verilog" / name
        inputs[name] = sha(path.read_bytes())
        need(inputs[name] == FIVE["files"]["verilog/" + name], "simulation library")
    WORK.mkdir(exist_ok=True, parents=True)
    out = Path(tempfile.mkdtemp(prefix="pattern-", dir=WORK))
    put(out / "tb.sv", body.encode())
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "tb",
            "-o",
            "trial.vvp",
            *(CMOS / "verilog" / k for k in inputs),
            "tb.sv",
        ],
        cwd=out,
        check=True,
        timeout=2400,
    )
    observed = {}
    for key in ("reference", "bad"):
        proc = subprocess.run(
            ["vvp", "trial.vvp", "+" + key],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            cwd=out,
            text=True,
            check=False,
            timeout=2400,
        )
        text = proc.stdout
        put(out / (key + ".log"), text.encode())
        need(
            (proc.returncode == 0)
            == (key == "reference")
            == (mark in text.splitlines())
            and ("probe mismatch" in text) == (key == "bad"),
            "unexpected simulation " + text[-330:],
        )
        observed[key] = text.splitlines()[0]
    return {
        "rtl": sha(body.encode()),
        "expected": mark,
        "models": inputs,
        "response": observed,
        "scope": "functional_cell_simulation",
        "physical": False,
    }


def verify(stage, fetch=False):
    if fetch:
        asic.flow.pdk(True)
    files = coverage.archive(stage, fetch)
    rows, proofs = common.inputs(stage)
    chosen = common.selected()
    final = {}
    for side in ("ideal",) if stage == "mapped" else rank.SIDES:
        cores = common.bank(stage, side, files)
        fixed = {p["label"]: p for p in proofs if p["orientation"] == side}
        examples = {}
        checks = {}
        for c in ("tt",) if stage == "mapped" else rank.VIEWS:
            subset = [r for r in rows if (r["orientation"], r["view"]) == (side, c)]
            report, jobs = common.group(stage, cores, fixed, subset)
            for group, w in jobs:
                u, v = w["u"], w["v"]
                for name, core, path in group:
                    need(
                        all(
                            (
                                pairs.level(core.values[k], u),
                                pairs.level(core.values[k], v),
                            )
                            == (d, 1 - d)
                            for k, d in path["pins"]
                        )
                        and all(
                            pairs.level(core.values[k], u)
                            == pairs.level(core.values[k], v)
                            for k in path["sides"]
                        ),
                        "joint pin values",
                    )
                    checks.setdefault(name, set()).add((u, v))
            for name, entry in report["relaxed"].items():
                k, _bit = name.split("/")
                if entry["example"]:
                    w = entry["example"]
                    checks.setdefault(k, set()).add((w["u"], w["v"]))
            examples[c] = report
        final[side] = {"views": examples, "cell_simulation": simulate(cores, checks)}
    return {
        "chosen": chosen,
        "stage": stage,
        "groups": final,
        "plan": common.SPEC,
        "physical": False,
        "approved": False,
    }


def check(stage, live=False, fetch=False, record=False):
    path = coverage.OUTPUT / (stage + "-common.json")
    if live or fetch or record:
        data = dump(verify(stage, fetch))
        if record and not path.exists():
            put(path, data)
        need(data == path.read_bytes(), "common results differ")
    raw = path.read_bytes()
    need(
        sha(raw) == PINS.get(stage) or (record and stage not in PINS), "common evidence"
    )
    r = json.loads(raw)
    need(
        r["approved"] is r["physical"] is False
        and r["chosen"] == common.selected()
        and r["plan"] == common.SPEC,
        "unexpected shared trial",
    )
    print("COMMON", stage, sha(raw))
    for side, row in r["groups"].items():
        print(side, row["cell_simulation"]["response"])
        for c, data in row["views"].items():
            cases = data["groups"]["/".join(r["chosen"])]
            print(
                c,
                [
                    (z["bits"][0], z["equal"], z["stable_single"])
                    for z in cases["rows"]
                    if z["equal"]
                ],
                "relaxed",
                sum(p["count"] > 0 for p in data["relaxed"].values()),
            )
    return r


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("mapped", "placed"))
    for k in ("eda", "fetch", "record"):
        p.add_argument("--" + k, action="store_true")
    opts = p.parse_args()
    check(opts.stage, opts.eda, opts.fetch, opts.record)
