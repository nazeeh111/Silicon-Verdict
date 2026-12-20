"""Probe real IHP cell ports in settled-state simulation of the archived routed netlists."""

import argparse
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from asic.carryspan import path, sidepins, stimulus, timing
from characterization.library import CMOS, verify
from firmware import carrytile as fw
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import audit, delivery, packets, stage

PLAN = "484a9bfb831a71df314f6a22302aa592f18834aad4a249b3c5baedcc7b05ef1f"
PROGRAM = "c2d16ac5899887c9581cae18f96f9a2d60b4498dc71587a293ca863f3b1b1efd"
REVISION = "e702ea122727bb10d75e1deeb77da90bd7412843"


def trace(graph, points):
    """Read both sides of every wire, plus the other inputs to each traversed gate."""
    edges = {}
    side = set()
    for i in range(0, len(points), 2):
        p, q = points[i : i + 2]
        a, p1 = p["pin"].split("/")
        b, p2 = q["pin"].split("/")
        require(
            graph.out[a] == p1 and graph.pins[a][p1] == graph.pins[b][p2],
            "not a routed edge",
        )
        require(
            sidepins.EDGES[p["sv_transition"]] == sidepins.EDGES[q["sv_transition"]],
            "different wire sense",
        )
        for pt in (p, q):
            pin = pt["pin"]
            require(pin not in edges, "non-simple path")
            edges[pin] = sidepins.EDGES[pt["sv_transition"]]
        if i + 2 < len(points):
            require(
                points[i + 2]["pin"] == b + "/" + graph.out[b], "gate discontinuity"
            )
            side.update(
                b + "/" + key for key in graph.pins[b] if key not in (graph.out[b], p2)
            )
    return edges, side


def route_masks(mode, net, raw):
    graph = path.Network(net, 64)
    case = packets.load(mode)
    doc = audit.document(mode)
    paths = {}
    names = set()
    sources = {}
    for c in CORNERS:
        binary = raw[audit.PREFIX + mode + "-" + c + ".json"]
        frame = json.loads(binary)
        require(
            frame["report_sha256"] == digest(formatted(doc))
            and doc["net_sha256"] == digest(net),
            "unexpected layout",
        )
        sources[c] = digest(binary)
        for sign in ("rise", "fall"):
            rules = case["signs"][sign]["classes"][c]
            grouped = stimulus.paths_for(
                graph, doc["registers"], frame, sign, rules, 64
            )
            for view, plans in grouped.items():
                key = c + "-" + sign + "-" + view
                paths[key] = []
                for report in plans:
                    edges, side = trace(graph, report["source_path"])
                    names.update(edges)
                    names.update(side)
                    paths[key].append((edges, side))
    ordered = sorted(names)
    offsets = {s: i for i, s in enumerate(ordered)}

    def mask(names):
        return format(sum(1 << offsets[k] for k in names), "x")

    rows = {
        key: [
            [mask(edges), mask(k for k, v in edges.items() if v), mask(side)]
            for edges, side in tuples
        ]
        for key, tuples in paths.items()
    }
    return ordered, rows, sources


def bench(names):
    """Generate only passive hierarchical reads. The routed source stays byte-identical."""
    require(len(names) > 1 and names == sorted(set(names)), "port ordering")
    assignments = [f"    wire [{len(names) - 1}:0] observed;"]
    for i, name in enumerate(names):
        require(
            re.fullmatch(r"[A-Za-z_]\w*/[A-Za-z_]\w*", name), "unrecognized hierarchy"
        )
        instance, port = name.split("/")
        assignments.append(
            f"    assign observed[{i}]=unit_under_test.{instance}.{port};"
        )
    text = (stage.HERE / "paired.sv").read_text()
    old = "                    @(negedge clk);\n                end\n                data=0;"
    new = """                    @(negedge clk);
                    if (i==3) begin
                        if(command!==8'hc1 || data!==8'had) $fatal(1,"launch");
                        $display("PORTS %0d %h",id,observed);
                    end
                end
                data=0;"""
    require(
        text.count(old) == 1 and text.count("    integer fd,") == 1, "testbench drift"
    )
    text = text.replace("    integer fd,", "\n".join(assignments) + "\n    integer fd,")
    text = text.replace(old, new)
    # Keep mismatches in the evidence for independent analysis.
    return text.replace(
        "if (want!==actual) $fatal(1,", "if (want!==actual) $display("
    ).encode()


def execute(folder, verilog, observer, commands, expected):
    for name, data in (
        ("chip.v", verilog),
        ("commands.txt", commands),
        ("probe.sv", observer),
    ):
        with (folder / name).open("xb") as f:
            f.write(data)
    sources = [str(CMOS / "verilog" / f"sg13cmos5l_{m}.v") for m in ("udp", "stdcell")]
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "tb",
            "-DLANES=2",
            f"-DCOUNT={len(expected)}",
            "-DFUNCTIONAL",
            "-DSIM",
            "-o",
            "gates.vvp",
            *sources,
            "chip.v",
            "probe.sv",
        ],
        check=True,
        cwd=folder,
        timeout=900,
    )
    p = subprocess.run(
        ["vvp", "gates.vvp"],
        text=True,
        cwd=folder,
        capture_output=True,
        timeout=2700,
        check=False,
    )
    lines = p.stdout.splitlines()
    require(
        p.returncode == 0
        and lines.count(f"PASS scheduled={len(expected)} bytes={len(expected) * 19}")
        == 1,
        "incomplete run " + (p.stdout + p.stderr)[-280:],
    )
    result = {"PORTS": [], "BANK": []}
    for line in lines:
        if not line.startswith(("PORTS ", "BANK ")):
            continue
        kind, index, value = line.split()
        require(int(index) == len(result[kind]), "out-of-order record")
        result[kind].append(value.lower())
    require(all(len(row) == len(expected) for row in result.values()), "missing values")
    require((folder / "chip.v").read_bytes() == verilog, "circuit edit")
    return result


def run(pair, out, fetch=False, first_only=False):
    verify(fetch)
    require(
        digest((stage.HERE / "gate-observation.md").read_bytes()) == PLAN,
        "changed plan",
    )
    cmds, expected = fw.commands()
    require(digest(cmds) == PROGRAM and len(expected) == 792, "unexpected commands")
    _, raw = audit.summaries(pair, raw=True, fetch=fetch)
    out.mkdir(parents=True, exist_ok=False)
    for mode in audit.PAIRS[pair]:
        net = delivery.gates(mode, fetch)
        names, paths, files = route_masks(mode, net, raw)
        test = bench(names)
        print("Observing", mode, len(names), "ports", flush=True)
        with TemporaryDirectory(dir=out.parent, ignore_cleanup_errors=True) as tmp:
            result = execute(Path(tmp), net, test, cmds, expected)
        record = {
            "schema": "sv-tile-direct-1",
            "mode": mode,
            "approved": False,
            "physical": False,
            "decision": "HOLD",
            "plan": PLAN,
            "revision": REVISION,
            "commands": PROGRAM,
            "net": digest(net),
            "traces": files,
            "bench": digest(test),
            "names": names,
            "paths": paths,
            "pins": result["PORTS"],
            "banks": result["BANK"],
        }
        with (out / (mode + "-ports.json")).open("xb") as f:
            f.write(formatted(record))
        print(
            "Recorded",
            mode,
            len(result["PORTS"]),
            "pin vectors and",
            len(result["BANK"]) * 19,
            "read bytes",
            flush=True,
        )
        if first_only:
            break


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pair", choices=audit.PAIRS)
    parser.add_argument("--out", type=Path, default=timing.REPORTS)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--first-only", action="store_true")
    run(**vars(parser.parse_args()))
