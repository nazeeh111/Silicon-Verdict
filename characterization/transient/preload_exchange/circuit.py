"""Fixed combinational cut at the carry branch and registered sources.

Represent receiver loads at their SPEF nodes. Drive each boundary at its
actual source terminal, never a remote receiver. This omits clocking, launch
impedance, the long input prefix and simultaneous external switching.
"""

import argparse
import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from asic.carryspan.path import Network
from asic.carrytile import delivery, stage
from bench.carrytile.preload import design
from characterization.library import verify
from manufacturing.records import digest, formatted, require, tree

from .. import reduce as rc
from .. import simulator as sim

HOME = Path(__file__).resolve().parent
PLAN = "21448796e001ebf4480411ace47e905aa9b8405cc902a7e30567324906ab2a51"
REGISTRATION = "65b3e5bae51c8bfe2474a596ef22b86eb9cc7caa"
MODES = ("carrytile", "carryfliptile")
PERIOD = {"ff": 12000, "tt": 15000, "ss": 25000}
SOLVERS = {"coarse": ("2e-4", 4), "fine": ("5e-5", 2)}
BITS = (29, 30, 31, 61, 62, 63)
TARGETS = {
    "carrytile": {31: (30, 63), 32: (31, 62)},
    "carryfliptile": {31: (31, 61), 32: (30, 63)},
}
VARIANTS = ("original", "coupled")
TABLE = "74654899cf96f01340c06454dbaa7e419aac8cf63d4c0655ef4986b6a94606a7"


def files(mode, fetch=False):
    require(mode in MODES, "unknown layout")
    require(digest((HOME / "plan.md").read_bytes()) == PLAN, "changed pretest")
    doc = json.loads((delivery.RECORDS / (mode + ".json")).read_bytes())
    pin = doc["pin"]
    delivery.verify_pin(mode, pin)
    data = tree(pin["evidence"], fetch)
    prefix = "submission/" + stage.TOP
    keys = [prefix + ".v", prefix + ".nom.spef"]
    require(digest(data["manifest.json"]) == pin["manifest_sha256"], "source manifest")
    manifest = json.loads(data["manifest.json"])["files"]
    for key, col in zip(keys, ("net_sha256", "spef_sha256"), strict=True):
        require(
            digest(data[key]) == manifest[key] == doc[col], "netlist or SPEF mismatch"
        )
    return doc, data[keys[0]], data[keys[1]]


def complete_graph(raw):
    """Restore the input-only instances excluded by the logic graph."""
    graph = Network(raw, 64)
    empty = re.findall(
        r"(?m)^\s*(sg13cmos5l_(?:fill|decap)_\d+)\s+(FILLER_\d+_\d+)\s+\(\);",
        raw.decode("ascii"),
    )
    non_signal = {name for kind, name in empty if graph.kind[name] == kind}
    require(
        len(non_signal) == len(empty) > 0 and not non_signal & set(graph.pins),
        "unconnected fill inventory",
    )
    missing = set(graph.kind) - set(graph.pins) - non_signal
    records = re.findall(
        r"(?m)^\s*(sg13cmos5l_\w+)\s+(\w+)\s+\(\.A\((\w+)\)\);", raw.decode("ascii")
    )
    require(
        len(records) == len(missing) and {v[1] for v in records} == missing,
        "input-only inventory",
    )
    for cell, name, net in records:
        require(graph.kind[name] == cell, "cell type")
        if cell == "sg13cmos5l_inv_1":
            require(
                re.fullmatch("clkload[0-9]+", name) and net.startswith("clknet_"),
                "unexpected clock stub",
            )
        else:
            require(
                cell == "sg13cmos5l_antennanp"
                and name == "ANTENNA_1"
                and net == "carry",
                "unexpected floating load",
            )
        graph.pins[name] = {"A": net}
        graph.out[name] = None
    return graph, missing


def close(g):
    used = set()
    active = set()
    inputs = {}

    def visit(w):
        if w in used:
            return
        used.add(w)
        source = g.drivers.get(w)
        if source is None:
            require(re.fullmatch(r"(?:ena|rst_n|uio?_in\[[0-7]\])", w), "undriven " + w)
            inputs[w] = (None, w, None)
            return
        require(g.pins[source][g.out[source]] == w, "alias in closure")
        if source == "carry_branch":
            require(
                w == "branch" and g.out[source] == "X", "wrong common launch terminal"
            )
            inputs[w] = (source, "X", None)
        elif source in g.registers:
            require(g.out[source] == "Q", "not a registered output")
            inputs[w] = (source, "Q", g.registers[source][0])
        else:
            active.add(source)
            for pin, wire in g.pins[source].items():
                if pin != g.out[source]:
                    visit(wire)

    for j in BITS:
        visit(g.pins[g.state[j]]["D"])
    expected = {*range(64), *range(256, 288), 290, 291, 297, 331}
    actual = {i for _, _, i in inputs.values() if i is not None}
    require(
        actual == expected and "branch" in inputs and "carry_branch" not in active,
        "wrong cut state",
    )
    require(
        {"arithmetic_gate", "bypass_gate"} <= active and not active & set(g.registers),
        "lost branch or retained register",
    )
    require(all(set(g.pins[k].values()) <= used for k in active), "unbound input")
    return active, used, inputs


class Cut:
    """Adapt the verified distributed wiring model to a register-output boundary."""

    def __init__(self, mode, batch):
        doc, verilog, spef = batch
        require(doc["mode"] == mode and len(doc["methods"]) == 2, "placement identity")
        g, extra = complete_graph(verilog)
        self.gates, self.kept, self.inputs = close(g)
        self.nets, self.coupling, self.owner, ports, _ = rc.parse(g, spef, verilog)
        require(
            self.kept <= set(self.nets)
            and all(g.pins[key]["A"] not in self.kept for key in extra),
            "missing wire or unexpected input-only load",
        )
        nodes = sorted(k for k, v in self.owner.items() if v in self.kept)
        self.node = {k: f"n{i}" for i, k in enumerate(nodes)}
        self.pin = {k: self.node[v] for k, v in ports.items() if v in self.node}
        self.sources = {
            w: self.pin[gname, pin] for w, (gname, pin, _) in self.inputs.items()
        }
        # The shared wiring reducer expects every internal driver to be a
        # retained cell. Represent only the exact clamped SPEF source terminal
        # as a port. All receiving pins, including the omitted D pins, remain.
        for wire, (instance, terminal, _) in self.inputs.items():
            resistors, ground, bindings = self.nets[wire]
            before = [
                entry for entry in bindings if entry[0] == ports[instance, terminal]
            ]
            require(len(before) == 1, "ambiguous clamped terminal")
            node, owner, pin, role, _ = before[0]
            require(
                (owner, pin) == (instance, terminal)
                and role == ("O" if owner else "I"),
                "clamp must be at driver",
            )
            self.nets[wire] = (
                resistors,
                ground,
                [
                    (node, None, wire, "I", None) if row == before[0] else row
                    for row in bindings
                ],
            )
        self.targets = {j: self.pin[g.state[j], "D"] for j in BITS}
        require(
            len(set(self.sources.values())) == len(self.inputs)
            and len(set(self.targets.values())) == 6
            and not set(self.sources.values()) & set(self.targets.values()),
            "boundary alias",
        )
        kinds = Counter(g.kind[k] for k in self.gates)
        self.subckts = sim.selected_library(kinds)
        ports = dict(re.findall(r"(?im)^\.subckt (\w+) ([^\n]+)$", self.subckts))
        self.logic = []
        for index, name in enumerate(sorted(self.gates)):
            model = g.kind[name]
            pins = ports[model].split()
            require(
                len(set(pins)) == len(pins)
                and set(pins) == set(g.pins[name]) | {"VDD", "VSS"},
                "formal pins",
            )
            signals = [
                "rail" if p == "VDD" else "0" if p == "VSS" else self.pin[name, p]
                for p in pins
            ]
            self.logic.append(f"Xg{index} " + " ".join(signals) + " " + model)
        self.stats = {
            "mode": mode,
            "gds": doc["gds_sha256"],
            "netlist": digest(verilog),
            "spef": digest(spef),
            "gates": len(self.gates),
            "nets": len(self.kept),
            "nodes": len(nodes),
            "input_only_checked": sorted(extra),
            "cell_counts": dict(sorted(kinds.items())),
            "boundary": {
                k: [self.sources[k], *v] for k, v in sorted(self.inputs.items())
            },
            "targets": {str(k): v for k, v in self.targets.items()},
            "schematics": digest(self.subckts.encode()),
            "instance_map": digest(formatted(sorted(self.gates))),
        }
        self.mode = mode

        self._blocks = {}

    def wires(self, corner):
        if corner not in self._blocks:
            self._blocks[corner] = rc.Circuit.wires(self, corner)
        return self._blocks[corner]


@lru_cache(maxsize=4)
def operands(k, variant):
    require(k in (31, 32) and variant in VARIANTS, "input not in registration")
    require(digest(design.LOCK.read_bytes()) == TABLE, "different matched operands")
    chosen = json.loads(design.LOCK.read_bytes())["rows"][k]["policies"][variant]
    a, q = chosen["a"], chosen["q"]
    require(a + q == a ^ q == (1 << k) - 1, "different carry condition")
    return a, q


def value(w, index, a, q):
    if index is None:
        if w in ("ena", "rst_n"):
            return 1
        match = re.fullmatch(r"(uio?_in)\[([0-7])\]", w)
        require(match, "unknown bus pin")
        return ((0xC1 if match[1] == "uio_in" else 0xAD) >> int(match[2])) & 1
    if 0 <= index < 64:
        return (q >> (index % 32)) & 1
    if 256 <= index < 288:
        return (a >> (index - 256)) & 1
    require(index in (290, 291, 297, 331), "unexpected control")
    return int(index != 297)


def configure(cut, corner, k, variant, quality):
    a, q = operands(k, variant)
    volts, temp = sim.VIEWS[corner]
    limit = PERIOD[corner]
    tol, step = SOLVERS[quality]
    body, info = cut.wires(corner)
    sources = []
    for i, (name, node) in enumerate(sorted(cut.sources.items())):
        if name == "branch":
            level = f"PWL(0 {volts} 975p {volts} 1025p 0 {limit}p 0)"
        else:
            level = volts if value(name, cut.inputs[name][2], a, q) else "0"
        sources.append(f"Vin{i} {node} 0 {level}")
    watch = {"branch": "v(" + cut.sources["branch"] + ")"}
    watch.update({f"d{k}": f"v({v})" for k, v in cut.targets.items()})
    meta = {
        "plan": PLAN,
        "registration": REGISTRATION,
        "schematic": info,
        "corner": corner,
        "limit_ps": limit,
        "solver": quality,
        "variant": variant,
        "ones": k,
        "a": a,
        "q": q,
        "chosen": list(TARGETS[cut.mode][k]),
        "observables": watch,
    }
    deck = f"""Silicon Verdict branch transfer {cut.mode} {corner} {k} {variant} {quality}
.lib models/cornerMOSlv.lib mos_{corner}
.temp {temp}
.option reltol={tol} abstol=1e-14 vntol=1e-7
{body}
Vdd rail 0 {volts}
{chr(10).join(sources)}
.control
set wr_singlescale
set numdgt=10
tran {step}p {limit}p 0 {step}p
wrdata raw.dat {" ".join(watch.values())}
echo SV_TRANSIENT_COMPLETE
quit
.endc
.end
"""
    return deck, list(watch), meta


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    verify(args.fetch)
    for layout in MODES:
        model = Cut(layout, files(layout, args.fetch))
        print(
            layout,
            model.stats["gates"],
            "cells",
            model.stats["nets"],
            "nets",
            len(model.inputs),
            "drivers",
            flush=True,
        )
        for c in sim.VIEWS:
            for key in (31, 32):
                for variant in VARIANTS:
                    for grid in SOLVERS:
                        text, pins, details = configure(model, c, key, variant, grid)
                        print(
                            layout,
                            c,
                            key,
                            variant,
                            grid,
                            len(text),
                            digest(text.encode()),
                            details["schematic"]["counts"],
                            flush=True,
                        )
