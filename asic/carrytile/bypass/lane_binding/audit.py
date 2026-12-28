"""Check each source assignment and the routed gates feeding each private word."""

import json
from functools import cache
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ... import proof, stage
from .. import design, directional, project, routed

HERE = Path(__file__).resolve().parent
METHODS = ("default", "neural")


def source_lane(source, lane, method, variant):
    """Check the emitted source form, independently of the complete RTL digest."""
    enable = METHODS.index(method)
    copy = "delayed_copy"
    if variant == "matched":
        copy += f" ^ setting[{4 + lane}]"
    block = f"""sv_{method} lane_{lane}(.a(operand),.b(q{lane}),.cin(delayed_sum),.y(y{lane}));
    always @(posedge clk) begin
        if(!rst_n) q{lane}<=0;
        else if(capture && setting[{enable}])
            q{lane}<=setting[7] ? {{32{{{copy}}}}} : y{lane};"""
    require(source.count(block) == 1, "arithmetic module or enable differs")
    return enable


def arithmetic(nodes):
    """Hash only gates whose entire fan-in is arithmetic, before control merges."""
    hashes = []
    for kind, out, inputs in nodes:
        leaves = {p: hashes[v] if isinstance(v, int) else v for p, v in inputs.items()}
        key = None
        if None not in leaves.values():
            key = digest(formatted([kind, out, leaves]))
        hashes.append(key)
    pure = sorted(h for h in hashes if h is not None)
    require(pure, "empty arithmetic graph")
    return {"arithmetic_cells": len(pure), "arithmetic_sha256": digest(formatted(pure))}


def trace_lane(net, lane, enable, variant):
    """Index the shared data graph in output-bit and then input-pin order."""
    nodes = []
    independent_groups = set()

    @cache
    def visit(wire):
        """Return all state roots, data graph index and arithmetic depth, if any."""
        if wire not in net.drivers:
            return frozenset(), None, None
        name = net.drivers[wire]
        kind, out, pins = net.cells[name]
        if name == "arithmetic_gate":
            require(out == "X" and wire == "delayed_sum", "arithmetic branch pin")
            return frozenset(), "cin", 0
        if name == "bypass_gate":
            return frozenset(), None, None
        if out == "Q":
            j = net.registers[name][0]
            label = None
            if j < 64:
                require(j // 32 == lane, "other private register")
                label = f"q[{j % 32}]"
            elif j < 96:
                label = f"a[{j - 64}]"
            return frozenset([j]), label, None

        inputs = {p: visit(pins[p]) for p in sorted(pins) if p != out}
        roots = frozenset().union(*(r for r, _, _ in inputs.values()))
        columns = {j % 32 for j in roots if j < 96}
        if len(columns) >= 2 and 0 not in columns:
            independent_groups.add(name)
        data = {p: index for p, (_, index, _) in inputs.items()}
        if not any(x is not None for x in data.values()):
            return roots, None, None
        depths = [d for _, _, d in inputs.values() if d is not None]
        nodes.append([kind, out, data])
        return roots, len(nodes) - 1, 1 + max(depths) if depths else None

    controls = {98 + enable, 105, 139}  # enable, branch select, pending
    if variant == "matched":
        controls.add(102 + lane)
    ends, pins, depths = [], [], []
    for bit in range(32):
        name = net.bybit[32 * lane + bit]
        _, out, p = net.cells[name]
        require(out == "Q" and p[out] == f"lane_{lane}.b[{bit}]", "wrong feedback pin")
        roots, endpoint, depth = visit(p["D"])
        expected = controls | set(range(64, 65 + bit))
        expected.update(range(32 * lane, 32 * lane + bit + 1))
        require(roots == expected and depth is not None, "incorrect D pin ancestry")
        ends.append(endpoint)
        depths.append(depth)
        pins.append([name + "/D", p["D"], name + "/Q", p["Q"]])
    return {
        "enable_bit": enable,
        "enable_pin": net.bybit[98 + enable] + "/Q",
        "pins_sha256": digest(formatted(pins)),
        "data_graph_sha256": digest(formatted([nodes, ends])),
        "data_cells": len(nodes),
        **arithmetic(nodes),
        "multi_column_cells_excluding_bit_zero": len(independent_groups),
        "max_cells_after_arithmetic_gate": max(depths),
        "d_pins": [row[0] for row in pins],
    }


def layout(mode, manifest, programs):
    doc, raw, _, _ = directional.package(mode)
    base, variant = project.split(mode)
    source = design.rtl(base, variant)
    item = manifest["inputs"][mode]
    require(
        digest(source.encode()) == item["files"]["src/project.v"]
        and item["methods"] == doc["methods"],
        "unregistered source or labels",
    )
    net = proof.Network(raw.decode("ascii"))
    topology = net.structure()
    relation = doc["relation"]
    require(
        topology == doc["registers"]
        and digest(formatted(topology)) == relation["topology_sha256"]
        and relation["net"] == doc["net_sha256"]
        and relation["mode"] == mode,
        "inconsistent routed register map",
    )
    lanes = []
    for lane, method in enumerate(item["methods"]):
        program = programs[method]
        module = program.replace("module top(", f"module sv_{method}(")
        require(source.count(module) == 1, "different arithmetic body")
        enable = source_lane(source, lane, method, variant)
        lanes.append(
            {
                "lane": lane,
                "method": method,
                "program_sha256": digest(program.encode()),
                **trace_lane(net, lane, enable, variant),
            }
        )
    return {
        "project_v_sha256": item["files"]["src/project.v"],
        "net_sha256": doc["net_sha256"],
        "run": doc["pin"]["run"],
        "lanes": lanes,
    }


def report():
    raw = project.LOCK.read_bytes()
    require(digest(raw) == routed.LOCK, "different layout registration")
    manifest = json.loads(raw)
    programs = stage.programs()
    layouts = {m: layout(m, manifest, programs) for m in directional.LAYOUTS}
    return {
        "schema": "sv-e-lane-binding-1",
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "layouts": layouts,
    }


if __name__ == "__main__":
    rows = report()
    require(formatted(rows) == (HERE / "binding.json").read_bytes(), "binding changed")
    print("Verified 4 archived E netlists, 8 lane assignments and 256 D pins. HOLD.")
