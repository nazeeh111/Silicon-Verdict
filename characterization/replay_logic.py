"""Replay the exact measured cell graphs, separately from re-synthesis.

The archive contains the project's own connectivity only. Read cell properties
from the verified library, rebuild Verilog, and prove the replayed gates against
the independent arithmetic miters before comparing all 672 timing records.
"""

import argparse
import csv
import gzip
import io
import itertools
import json
import re
import subprocess

from library import HERE, LIB, verify
from map_cells import TASKS, METHODS, MODES, OUT, render, miter, sha
from report import COLUMNS, SCENARIOS, summarize
from timing import design, evaluate, view

RESULTS = HERE / "results"


def read_networks():
    with gzip.open(RESULTS / "logic.json.gz", "rb") as src:
        graphs = json.loads(src.read(2_000_000))
    proofs = json.loads((RESULTS / "proofs.json").read_text())["cases"]
    for net, record, key in zip(
        graphs, proofs, itertools.product(TASKS, METHODS, MODES), strict=True
    ):
        t, m, mapper = key
        if not (
            (record["task"], record["method"], record["mapper"]) == key
            and record["proof"] == "pass"
            and sha(render(t, m).encode()) == record["rtl"]
            and sha(miter(t).encode()) == record["proof_input"]
            and len(net["gates"]) == record["cells"]
            and sha(json.dumps(net, sort_keys=True).encode()) == record["net_sha256"]
        ):
            raise ValueError("changed graph, source or oracle " + str(key))
        yield key, net


def reconstruct(net):
    ports = net["ports"]
    if set(ports) != {"a", "b", "y"} or any(
        len(p["bits"]) != 8 or p["direction"] != ("output" if k == "y" else "input")
        for k, p in ports.items()
    ):
        raise ValueError("interface")
    cells = {}
    for i, (kind, pins) in enumerate(net["gates"]):
        _, inputs, arcs = view("tt", kind)
        outputs = {dst for src, dst, arc in arcs if arc == "combinational"}
        if len(outputs) != 1 or set(pins) != set(inputs) | outputs:
            raise ValueError("cell direction mismatch")
        if not all(re.fullmatch("[A-Za-z_][A-Za-z_0-9]*", x) for x in (kind, *pins)):
            raise ValueError("identifier")
        cells[f"U{i}"] = dict(
            type=kind,
            connections=pins,
            port_directions={p: "input" if p in inputs else "output" for p in pins},
        )
    graph = design(dict(ports=ports, cells=cells))
    sources, sinks, gates = graph
    nets = sorted(set(sources) | {g[3] for g in gates})
    if not all(type(k) is int and 1 <= k <= 1_000_000 for k in nets):
        raise ValueError("wire identifier")
    lines = ["module dut(input [7:0] a, b, output [7:0] y);"]
    lines.append("wire " + ",".join(f"n{k}" for k in nets) + ";")
    lines.extend(f"assign n{k}={port};" for k, port in sources.items())
    for name, kind, out, y, pins in gates:
        links = ",".join(f".{p}(n{v})" for p, v in (pins | {out: y}).items())
        lines.append(f"{kind} {name}({links});")
    lines.extend(f"assign y[{i}]=n{w};" for i, w in enumerate(sinks))
    lines.append("endmodule")
    return graph, "\n".join(lines) + "\n"


def components(folder, prove=True, timeout=None):
    folder.mkdir(exist_ok=True, parents=True)
    script = []
    graphs = []
    for i, (key, payload) in enumerate(read_networks()):
        graph, verilog = reconstruct(payload)
        graphs.append((key, graph))
        name = f"circuit_{i}.v"
        (folder / name).write_text(verilog + miter(key[0]))
        script += [
            "design -reset",
            f'read_liberty -ignore_miss_func "{LIB["tt"]}"',
            "read_verilog " + name,
            "prep -top miter -flatten",
            "check -assert",
            "sat -verify -prove mismatch 0 -show a,b",
        ]
    (folder / "check.ys").write_text("\n".join(script) + "\n")
    if prove:
        with (folder / "proof.log").open("wb") as s:
            subprocess.run(
                ["yosys", "-s", "check.ys"],
                cwd=folder,
                check=True,
                stdout=s,
                stderr=subprocess.STDOUT,
                timeout=timeout,
            )
        if (folder / "proof.log").read_text().count(
            "SAT proof finished - no model found: SUCCESS!"
        ) != len(graphs):
            raise ValueError("incomplete formal replay")
        print(len(graphs), "independently rebuilt SAT miters passed", flush=True)
    return graphs


def curves(graphs):
    rows = []
    for (task, method, mode), graph in graphs:
        for case, (corner, add) in SCENARIOS.items():
            result = evaluate(graph, corner, add)
            late, early = result.pop("setup"), result.pop("hold")
            rows.append(
                dict(
                    task=task,
                    method=method,
                    mapper=mode,
                    scenario=case,
                    cells=len(graph[2]),
                    setup_path_clips=late["path_clips"],
                    hold_path_clips=early["path_clips"],
                    **result,
                )
            )
    summarize(rows)
    s = io.StringIO(newline="")
    writer = csv.DictWriter(s, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return s.getvalue().encode()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--timing-only", action="store_true", help="skip the 112 SAT calls")
    p.add_argument(
        "--proof-timeout",
        type=int,
        metavar="SECONDS",
        help="optional solver wall-clock limit for resource-constrained runs",
    )
    args = p.parse_args()
    if args.proof_timeout is not None and args.proof_timeout < 1:
        p.error("proof timeout must be positive")
    verify()
    work = OUT / "logic-replay"
    rows = curves(components(work, not args.timing_only, args.proof_timeout))
    (work / "corners.csv").write_bytes(rows)
    if rows != (RESULTS / "corners.csv").read_bytes():
        raise ValueError("exact-graph timing diverged")
    print("All 672 exact-graph timing rows match", sha(rows))


if __name__ == "__main__":
    main()
