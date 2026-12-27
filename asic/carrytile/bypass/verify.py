"""Prove the mapped transition and price the entire registered comparison."""

import argparse
import json
from decimal import Decimal
from pathlib import Path

from benchmark.trace.bitproof import Diagram
from characterization.library import LIB as LOGIC_LIB
from manufacturing.records import digest, formatted, require

from .. import proof, stage
from . import design, mapping


def variables(d):
    # Use the variable order assumed by the inherited reference translator.
    pins = {"clk": d.node(0), "rst_n": d.node(1), "ena": d.node(2)}
    for bit in range(8):
        pins[f"uio_in[{bit}]"] = d.node(3 + bit)
        pins[f"ui_in[{bit}]"] = d.node(11 + bit)
    order = [*range(138, 142), *range(98, 106), 96, 97, *range(106, 138)]
    for i in range(32):
        order.extend((64 + i, i, 32 + i))
    require(sorted(order) == list(range(142)), "incomplete free state")
    old = [d.node(19 + order.index(i)) for i in range(142)]
    return pins, old


def reference(d, mode, pins, old, variant):
    """Alter just two observable functions of the independent carry recurrence."""
    require(variant in design.VARIANTS, "control variant")
    after, out = proof.spec(d, old, pins, mode)
    if variant == "published":
        return after, out

    def selected(command):
        ok = pins["ena"]
        for i in range(8):
            bit = pins[f"uio_in[{i}]"]
            ok = d.gate("&", ok, bit if command >> i & 1 else d.gate("^", bit, 1))
        return ok

    # At 26 the high nibble is E instead of D, including while reset is asserted.
    read = selected(26)
    # The other 255 addresses keep both output bits. D xor E is 3.
    for bit in (4, 5):
        out[bit] = d.gate("^", out[bit], read)
    if variant == "matched":
        # A copy captures iff FIRE, pending, reset released, branch and lane
        # enabled. No reachability assumption about the rest of the state.
        enable = selected(193)
        for bit in (old[139], pins["rst_n"], old[105]):
            enable = d.gate("&", enable, bit)
        for lane, k in enumerate(stage.methods(mode)):
            write = d.gate("&", enable, old[98 + k])
            data = d.gate("^", old[96], old[102 + lane])
            for j in range(32 * lane, 32 * (lane + 1)):
                after[j] = d.gate(
                    "|",
                    d.gate("&", write, data),
                    d.gate("&", d.gate("^", write, 1), after[j]),
                )
    return after, out


def prove(net, mode, variant):
    # The Liberty expression parser normalizes the cell prefix. Check the
    # entire typical library after that rename before using any function.
    cmos = mapping.LIB.read_bytes()
    require(
        digest(cmos) == mapping.LIBERTY
        and cmos.replace(b"sg13cmos5l", b"sg13g2") == LOGIC_LIB["tt"].read_bytes(),
        "logic and mapping cell functions may differ",
    )
    circuit = proof.Network(net.decode())
    topology = circuit.structure()
    d = Diagram()
    pins, old = variables(d)
    actual, out = circuit.actual(d, pins, old)
    want, pads = reference(d, mode, pins, old, variant)
    require(
        len(actual) == len(want) == 142 and len(out) == len(pads) == 24, "state shape"
    )
    differences = [
        i
        for i, (a, b) in enumerate(zip(actual + out, want + pads, strict=True))
        if a != b
    ]
    require(not differences, "mismatched functions " + str(differences[:10]))
    controls = {}
    for label in ("arithmetic_gate", "bypass_gate"):
        ports = circuit.cells[label][2]
        saved = ports["B"]
        try:
            ports["B"] = "1'h0"
            broken, _ = circuit.actual(d, pins, old)
        finally:
            ports["B"] = saved
        controls["disabled_" + label] = (broken[31], want[31])
    if variant != "published":
        _, legacy = reference(d, mode, pins, old, "published")
        controls["legacy_status"] = out[4], legacy[4]
    if variant == "matched":
        stuck, _ = reference(d, mode, pins, old, "tagged")
        controls["stuck_broadcast"] = actual[0], stuck[0]
        # Interchange only the two inversion settings in the reference.
        crossed = old.copy()
        crossed[102], crossed[103] = old[103], old[102]
        wrong, _ = reference(d, mode, pins, crossed, "matched")
        for j in (0, 32):
            controls["wrong_selector_" + str(j // 32)] = actual[j], wrong[j]
    mutants = {}
    for name, (left, right) in controls.items():
        w = d.witness(d.gate("^", left, right))
        require(
            d.evaluate(left, w) != d.evaluate(right, w), "surviving mutation " + name
        )
        mutants[name] = hex(w)
    require(topology["tap_indices"] == list(stage.TAPS), "timing references")
    return {
        "state_functions": len(actual),
        "output_functions": len(out),
        "independent_bits": len(old) + len(pins),
        "topology_sha256": digest(formatted(topology)),
        "counterexamples": mutants,
    }


def report(folder, modes):
    rows = {}
    versions = set()
    limits = {}
    areas = mapping.area_map()
    for mode in modes:
        costs = {}
        for variant in design.VARIANTS:
            net, item = mapping.reopen(folder / mode, mode, variant, areas)
            versions.add(item["yosys"])
            checked = prove(net, mode, variant)
            name = mode + "/" + variant
            rows[name] = {
                "receipt": digest(formatted(item)),
                "net": item["net"],
                "area_um2": item["area_um2"],
                "proof": checked,
            }
            costs[variant] = Decimal(item["area_um2"])
            print(
                "proved",
                name,
                item["area_um2"],
                len(checked["counterexamples"]),
                flush=True,
            )
        delta = costs["matched"] - costs["tagged"]
        limits[mode] = {
            "delta_um2": format(delta, ".6f"),
            "delta_percent": format(100 * delta / costs["tagged"], ".5f"),
            "at_most_three_percent": 100 * delta <= 3 * costs["tagged"],
        }
        print(mode, limits[mode], flush=True)
    require(len(versions) == 1, "mixed mapping releases")
    return {
        "schema": "sv-lane-bypass-proof-1",
        "experiment": design.FREEZE,
        "evidence": "two_state_mapped_cells",
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "yosys": versions.pop(),
        "rows": rows,
        "comparison": limits,
        "complete": set(modes) == set(design.MODES),
        "predicted_area_limit_met_everywhere": (
            all(r["at_most_three_percent"] for r in limits.values())
            if set(modes) == set(design.MODES)
            else None
        ),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--mode", choices=design.MODES)
    cli.add_argument("--save", action="store_true")
    opt = cli.parse_args()
    if opt.save and opt.mode:
        cli.error("a saved report covers all six assignments")
    data = report(opt.folder, [opt.mode] if opt.mode else design.MODES)
    path = opt.folder / "proof.json"
    if opt.save:
        design.write(opt.folder, {path.name: formatted(data)})
    if not opt.mode:
        require(path.read_bytes() == formatted(data), "proof record changed")
    print(json.dumps(data["comparison"], indent=2))
