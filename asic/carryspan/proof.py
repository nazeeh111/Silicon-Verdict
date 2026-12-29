"""Relate a 206-register controller to four positions of the original reference.

The embedding preserves the original method selectors and broadcast semantics.
Unused slots have zero initial state, receive no private commands and are
projected out. All new command values, including illegal ones, are covered.
"""

import argparse
from collections import Counter
from pathlib import Path

from asic.carryline import proof as prior
from benchmark.trace.bitproof import Diagram
from characterization.library import verify
from manufacturing.records import formatted

from . import stage
from .stage import digest, require

COUNT = 206
SOURCE = 160
FIRST_TAP = 170
LAST_TAP = 186
SHIFT = 128


class Network(prior.Network):
    def __init__(self, text, *, width=128):
        require(width in (64, 128), "register bank width")
        self.width = width
        self.registers = {}
        count = width + 78
        expected = {i + (256 - width if i >= width else 0): i for i in range(count)}
        wire_names = {
            f"{name}[{j}]": i + j
            for name, (i, size) in prior.WORDS.items()
            for j in range(size)
        }
        wire_names.update(prior.FLAGS)
        for name, body in prior.DFF.findall(text):
            p = prior.ports(body)
            wire = prior.canonical(p["Q"])
            old = wire_names.get(wire)
            require(
                old in expected and name not in self.registers,
                "unknown register " + wire,
            )
            self.registers[name] = (expected.pop(old), p)
        self.bybit = {i: k for k, (i, _) in self.registers.items()}
        self.cells, self.drivers = prior.circuit(text)
        self.other = prior.aliases(text)
        require(
            not expected
            and set(self.bybit) == set(range(count))
            and set(self.registers)
            == {n for n, (_, out, _) in self.cells.items() if out == "Q"}
            and not set(self.other) & set(self.drivers),
            "incomplete circuit",
        )

    def structure(self):
        return isolated_topology(self, self.width)


def isolated_topology(bank, width, *, direct_bypass=None):
    """Check all data paths. The default uses the common buffered stage 112."""
    require(
        direct_bypass is None
        or (type(direct_bypass) is int and width == 64 and direct_bypass in (108, 112)),
        "unregistered bypass connection",
    )
    require(width in (64, 128, 256), "unsupported lane count")
    source = width + 32
    first_tap = width + 42
    order = [f"delay_{i:03d}" for i in range(1, 141)]
    branch = "carry_branch"
    gates = ["arithmetic_gate", "bypass_gate"]
    for name in order:
        require(bank.cells[name][0] == "sg13cmos5l_dlygate4sd3_1", "changed stage")
    require(
        bank.cells[branch][0].startswith("sg13cmos5l_buf_")
        and all(bank.cells[g][0].startswith("sg13cmos5l_and2_") for g in gates),
        "branch type",
    )
    labels = set(order + [branch] + gates)
    memo = {}
    visiting = set()

    def visit(w):
        if w in memo:
            return memo[w]
        require(w not in visiting, "cycle")
        visiting.add(w)
        roots = set()
        paths = set()
        if w in bank.drivers:
            name = bank.drivers[w]
            _, out, pins = bank.cells[name]
            if out == "Q":
                i = bank.registers[name][0]
                roots.add(i)
                if i == source:
                    paths.add(())
            else:
                for pin, value in pins.items():
                    if pin != out:
                        a, b = visit(value)
                        roots.update(a)
                        paths.update(b)
                if name in labels:
                    require(
                        roots == ({source, width + 41} if name in gates else {source})
                        and len(paths) == 1,
                        "foreign launch",
                    )
                    paths = {t + (name,) for t in paths}
        visiting.remove(w)
        memo[w] = (roots, paths)
        return roots, paths

    required = {(*order[:112], branch, "arithmetic_gate")}
    if direct_bypass is None:
        required.add((*order[:112], branch, "bypass_gate"))
    else:
        required.add((*order[:direct_bypass], "bypass_gate"))
    for bit, name in bank.bybit.items():
        roots, paths = visit(bank.cells[name][2]["D"])
        if bit < width:
            require(
                bit in roots and all(x >= width or x // 32 == bit // 32 for x in roots),
                "lane leakage",
            )
            require(paths == required, "missing or extra branch " + str(bit))
        elif first_tap <= bit < first_tap + 16:
            require(
                paths == {tuple(order[: stage.TAPS[bit - first_tap]])},
                "incorrect tap",
            )
        else:
            require(not any(paths), "unexpected delayed control")
    return {
        "state": [bank.bybit[i] for i in range(width + 78)],
        "ordered_cells": order,
        "tap_indices": list(stage.TAPS),
        "source": bank.bybit[source],
        "fork": branch,
        **({"direct_bypass_stage": direct_bypass} if direct_bypass is not None else {}),
        "branches": {g: bank.cells[g][0] for g in gates},
        "repair_delays": sum(
            k == "sg13cmos5l_dlygate4sd3_1" and n not in labels
            for n, (k, _, _) in bank.cells.items()
        ),
        "types": dict(Counter(k for k, _, _ in bank.cells.values())),
    }


def slots(swapped):
    if isinstance(swapped, tuple):
        require(sorted(swapped) == [0, 1, 4, 5], "bad permutation")
        return swapped
    return [5, 4, 1, 0] if swapped else [0, 1, 4, 5]


def translate(cmd, swapped):
    """Every undefined read and write must project to a rejected command."""
    if 0 <= cmd <= 15 or 128 <= cmd <= 143:
        return (cmd & 128) + 4 * slots(swapped)[(cmd & 15) // 4] + cmd % 4
    if 16 <= cmd <= 26 or 144 <= cmd <= 152:
        return cmd + 16
    return cmd if cmd in (192, 193) else 255


def spec(d, old, pins, swapped):
    embedded = [0] * 256 + old[128:]
    include = []
    for lane, location in enumerate(slots(swapped)):
        start = location * 32
        embedded[start : start + 32] = old[lane * 32 : lane * 32 + 32]
        include.extend(range(start, start + 32))
    include.extend(range(256, 334))

    # Input variables 3 to 10 are the original little-endian operation pins.
    def dispatch(bit, i=0, cmd=0):
        if i == 8:
            return translate(cmd, swapped) >> bit & 1
        return d.node(
            3 + i, dispatch(bit, i + 1, cmd), dispatch(bit, i + 1, cmd + (1 << i))
        )

    values = {**pins, **{f"uio_in[{j}]": dispatch(j) for j in range(8)}}
    after, pads = prior.reference(d, embedded, values, False)
    return [after[i] for i in include], pads


def prove(text, mode):
    stage.methods(mode)
    net = Network(text)
    topology = net.structure()
    d = Diagram()
    inputs = {"clk": d.node(0), "rst_n": d.node(1), "ena": d.node(2)}
    for i in range(8):
        inputs[f"uio_in[{i}]"] = d.node(3 + i)
        inputs[f"ui_in[{i}]"] = d.node(11 + i)
    priority = [*range(202, 206), *range(162, 170), 160, 161, *range(170, 202)]
    for i in range(32):
        priority.extend([128 + i, *(32 * k + i for k in range(4))])
    require(sorted(priority) == list(range(COUNT)), "variable order")
    old = [d.node(19 + priority.index(i)) for i in range(COUNT)]
    actual, out = net.actual(d, inputs, old)
    target, expected = spec(d, old, inputs, "flip" in mode)
    mismatch = [
        i
        for i, (x, y) in enumerate(zip(actual + out, target + expected, strict=True))
        if x != y
    ]
    require(not mismatch, "incorrect transition or output " + repr(mismatch[:12]))
    # Use an actual gate mutation in addition to stale and permuted outputs.
    left = net.cells["arithmetic_gate"][2]
    prior_input = left["B"]
    left["B"] = "1'h0"
    bad, _ = net.actual(d, inputs, old)
    left["B"] = prior_input
    wrong = {
        "disabled_sum": (bad[31], target[31]),
        "swapped_lanes": (actual[31], target[63]),
        "stale_tap": (old[185], target[185]),
        "suppressed_carry": (old[160], target[160]),
        "masked_clock": (inputs["clk"], 0),
        "status": (out[1], 0),
        "operand": (actual[128], actual[144]),
    }
    witnesses = {}
    for k, (a, b) in wrong.items():
        witness = d.witness(d.gate("^", a, b))
        require(d.evaluate(a, witness) != d.evaluate(b, witness), "negative control")
        witnesses[k] = hex(witness)
    return {
        "schema": "sv-carryspan-proof-1",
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
