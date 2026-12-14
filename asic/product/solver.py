"""Test zero counts and examples with independent Yosys Liberty SAT queries."""

import os
import re

from benchmark.product import asic, io
from benchmark.product.sources import need, put, sha

from . import pairs

PREDICATES = [
    (domain, test)
    for domain in ("programmable", "feedback", "single")
    for test in ("direction", "equal")
]
EXPECTED = [
    "SAT proof finished - no model found: SUCCESS!",
    "SAT proof finished - model found: FAIL!",
]


def raw_gates(core, name, observe=False):
    # All gate instances, port labels and connections come from the actual
    # mapped net. Only wire names change. Clock and reset are outside F.
    names = {
        w: i
        for i, w in enumerate([*core.leaves, *(core.outputs[k] for k in core.gates)])
    }
    need(
        len(names) == len(core.gates) + 16 and re.fullmatch(r"[A-Za-z]\w+", name),
        "cone boundary",
    )
    n = len(names)
    ports = ",output " if observe else ""
    head = f"module {name}(input [15:0] u,output [15:0] f{ports}"
    if observe:
        lines = [head + f"[{n - 1}:0] pins);"]
    else:
        lines = [head + ");", f"  wire [{n - 1}:0] pins;"]
    lines.append("  assign pins[15:0]=u;")
    for j, k in enumerate(core.gates):
        c, ports = core.pins[k]
        body = ",".join(
            f".{p}(pins[{names[wire]}])" for p, wire in sorted(ports.items())
        )
        lines.append(f"  {c} g{j} ({body});")
    lines.extend(
        f"  assign f[{i}]=pins[{names[wire]}];" for i, wire in enumerate(core.ends)
    )
    return "\n".join(lines + ["endmodule", ""]), names


def miter(core, queries):
    body, index = raw_gates(core, "implementation", True)
    lines = [
        body,
        "module validate(input [15:0] u,v,output bad,corrupt);",
        f"  wire [{len(index) - 1}:0] a,b;",
        "  wire [15:0] fu,fv;",
        "  implementation pre(u,fu,a);",
        "  implementation post(v,fv,b);",
    ]
    tests = []
    stats = {"zero": 0, "example": 0}
    for j, item in enumerate(queries):
        path, data = item["spec"], item["counts"]
        arcs = [
            f"(a[{index[wire]}]==1'b{old} && b[{index[wire]}]==1'b{1 - old})"
            for wire, old in path["pins"]
        ]
        sides = [f"(a[{index[wire]}]==b[{index[wire]}])" for wire in path["sides"]]
        lines.append(f"  wire d{j}=" + " && ".join(arcs) + ";")
        lines.append(f"  wire e{j}=" + " && ".join([f"d{j}", *sides]) + ";")
        for domain, claim in PREDICATES:
            test = data[domain][claim]
            condition = {
                "programmable": "1'b1",
                "feedback": "(v==fu)",
                "single": f"((u^v)==16'd{1 << path['launch']})",
            }[domain]
            literal = "e" if claim == "equal" else "d"
            sat = f"({literal}{j} && {condition})"
            if test["count"] == 0:
                need(test["witness"] is None, "spurious witness")
                terms = sat
                stats["zero"] += 1
            else:
                w = test["witness"]
                need(
                    test["count"] > 0 and w == pairs.answer(w["u"], w["v"]),
                    "bad example",
                )
                check = f"({sat} && ((fu^v)==16'd{w['mask']}) && ((fv^v^fu)==16'd{w['q2']}))"
                terms = f"((u==16'd{w['u']}) && (v==16'd{w['v']}) && !{check})"
                stats["example"] += 1
            name = f"fail{len(tests)}"
            tests.append(name)
            lines.append(f"  wire {name} = {terms};")
    need(
        tests and sum(stats.values()) == len(queries) * len(PREDICATES),
        "predicate coverage",
    )
    lines += [
        "  assign bad=" + " | ".join(tests) + ";",
        "  assign corrupt=bad || (u==1 && v==2);",
        "endmodule",
        "",
    ]
    return "\n".join(lines), stats


def query(core, queries, folder):
    body, stats = miter(core, queries)
    lib = os.path.relpath(asic.LIBS["tt"], folder)
    script = f"""read_liberty -ignore_miss_func {lib}
read_verilog -sv pair.v
prep -flatten -top validate
check -assert
sat -verify -prove bad 0 -show-inputs
sat -falsify -prove corrupt 0 -show-inputs
"""
    put(folder / "pair.v", body.encode())
    put(folder / "check.ys", script.encode())
    raw = io.run(folder, ["yosys", "-s", "check.ys"], "query.log", timeout=1200)
    statuses = [s.strip() for s in raw.splitlines() if "SAT proof finished" in s]
    denials = re.findall(r"(?m)^\s*\\([uv])\s+(\d+)\s+\w+\s+[01]{16}\s*$", raw)
    need(
        statuses == EXPECTED and sorted(denials) == [("u", "1"), ("v", "2")],
        "SAT denial or mutation",
    )
    return {
        "miter": sha(body.encode()),
        "table": core.token,
        "coverage": stats,
        "statuses": statuses,
        "negative": [1, 2],
    }
