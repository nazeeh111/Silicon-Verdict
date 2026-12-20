"""All-state equivalence of the two-lane implementation to the original arithmetic.

Expand each of the two absent private words to a constant zero in the old state.
Map those addresses to the two omitted methods. Keep status and control updates,
including a write while the capture is pending, and project their new data away.
This proves the observable transition for every valuation including illegal commands.
"""

import argparse
from pathlib import Path

from asic.carryspan import proof as span
from benchmark.trace.bitproof import Diagram
from characterization.library import verify
from manufacturing.records import formatted

from . import stage
from .stage import digest, require

COUNT = 142
WIDTH = 64
SOURCE = 96
FIRST_TAP = 106
LAST_TAP = 122


class Network(span.Network):
    def __init__(self, text):
        super().__init__(text, width=WIDTH)


def spec(d, old, pins, mode):
    selected = stage.methods(mode)
    require(len(selected) == 2 and len(set(selected)) == 2, "distinct methods")
    mapping = [0, 1, 4, 5]
    keep = [mapping[i] for i in selected]
    permutation = tuple(keep + [k for k in mapping if k not in keep])
    expanded = old[:64] + [0] * 64 + old[64:]
    after, pads = span.spec(d, expanded, pins, permutation)
    return after[:64] + after[128:], pads


def prove(text, mode):
    net = Network(text)
    topology = net.structure()
    d = Diagram()
    inputs = {"clk": d.node(0), "rst_n": d.node(1), "ena": d.node(2)}
    for i in range(8):
        inputs[f"uio_in[{i}]"] = d.node(3 + i)
        inputs[f"ui_in[{i}]"] = d.node(11 + i)
    priority = [*range(138, 142), *range(98, 106), 96, 97, *range(106, 138)]
    for i in range(32):
        priority.extend([64 + i, i, 32 + i])
    require(sorted(priority) == list(range(COUNT)), "variable order")
    old = [d.node(19 + priority.index(i)) for i in range(COUNT)]
    actual, out = net.actual(d, inputs, old)
    target, expected = spec(d, old, inputs, mode)
    require(
        len(out) == len(expected) == 24 and len(actual) == len(target) == COUNT, "width"
    )
    mismatch = [
        i
        for i, (a, b) in enumerate(zip(actual + out, target + expected, strict=True))
        if a != b
    ]
    require(not mismatch, "wrong transition or output " + repr(mismatch[:12]))
    # Deliberately break the standard-cell graph, separately on each of the two branches.
    wrong = {}
    for gate in ("arithmetic_gate", "bypass_gate"):
        pins = net.cells[gate][2]
        saved = pins["B"]
        pins["B"] = "1'h0"
        bad, _ = net.actual(d, inputs, old)
        pins["B"] = saved
        wrong["suppress_" + gate] = (bad[31], target[31])
    wrong.update(
        {
            "swapped_lane": (actual[31], target[63]),
            "stale_reference": (old[121], target[121]),
            "suppressed_launch": (old[96], target[96]),
            "status": (out[1], 0),
            "operand": (actual[64], target[80]),
            "lost_enable": (old[32], target[32]),
            "swapped_output_pins": (out[0], out[1]),
        }
    )
    witnesses = {}
    for k, (a, b) in wrong.items():
        witness = d.witness(d.gate("^", a, b))
        require(
            d.evaluate(a, witness) != d.evaluate(b, witness), "mutant survived " + k
        )
        witnesses[k] = hex(witness)
    return {
        "schema": "sv-carrytile-proof-1",
        "net": digest(text.encode()),
        "mode": mode,
        "approved": False,
        "physical": False,
        "topology": topology,
        "mutants": witnesses,
        "registers": COUNT,
        "outputs": len(out),
        "nodes": len(d.nodes),
        "free": len(old) + len(inputs),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=stage.MODES)
    cli.add_argument("net", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    verify()
    result = prove(args.net.read_text(), args.mode)
    with args.out.open("xb") as handle:
        handle.write(formatted(result))
    print(
        args.mode, result["nodes"], "nodes", len(result["mutants"]), "counterexamples"
    )
