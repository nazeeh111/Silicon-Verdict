"""Flat standard-cell correspondence from arbitrary inputs and register state.

The reference transition uses an independent 32-column carry recurrence.
The gate side is evaluated from the pinned Liberty Boolean functions. The
proof is for two-state logic. Neither delay nor metastability is modeled.
"""

import argparse
import ast
import re
from collections import Counter
from pathlib import Path

from asic.accumulator.proof import DFF, ports
from asic.offset.census import circuit
from benchmark.trace.bitproof import Diagram
from characterization.exercise.model import expression
from characterization.library import verify
from manufacturing.records import formatted

from . import stage
from .stage import digest, require

WORDS = {
    **{f"q{i}": (32 * i, 32) for i in range(8)},
    "operand": (256, 32),
    "setting": (290, 8),
    "captured": (298, 16),
    "token": (314, 8),
    "extra": (322, 8),
}
FLAGS = {
    "carry": 288,
    "previous": 289,
    "armed": 330,
    "pending": 331,
    "done": 332,
    "invalid": 333,
}
COUNT = 334


def signal(w):
    return re.sub(r"\s+", "", w.strip().lstrip("\\"))


def canonical(raw):
    text = signal(raw)
    text = re.sub(r"^lane_([0-7])\.b\[", r"q\1[", text)
    return re.sub(r"^lane_[0-7]\.a\[", "operand[", text)


def states(text):
    expected = {f"{w}[{j}]": i + j for w, (i, n) in WORDS.items() for j in range(n)}
    expected.update(FLAGS)
    found = {}
    for name, body in DFF.findall(text):
        p = ports(body)
        key = canonical(p["Q"])
        require(key in expected and name not in found, "unrecognized state " + key)
        found[name] = (expected.pop(key), p)
    require(not expected and len(found) == COUNT, "incomplete state")
    return found


def aliases(text):
    out = {}
    for left, right in re.findall(r"(?m)^\s*assign\s+([^;=]+)=([^;]+);", text):
        left = signal(left)
        right = signal(right)
        if left in {"uio_out", "uio_oe"}:
            require(right == "8'h00", "different tri-state assignment")
            for bit in range(8):
                out[f"{left}[{bit}]"] = "1'h0"
        elif left.startswith(("uo_out[", "uio_oe[", "uio_out[")):
            require(left not in out, "duplicate alias")
            out[left] = right
    return out


def formula(d, node, pins):
    if isinstance(node, ast.Name):
        return pins[node.id]
    if isinstance(node, ast.Constant) and node.value in (0, 1):
        return int(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
        return d.gate("^", 1, formula(d, node.operand, pins))
    if isinstance(node, ast.BinOp):
        op = {ast.BitOr: "|", ast.BitAnd: "&", ast.BitXor: "^"}[type(node.op)]
        return d.gate(op, formula(d, node.left, pins), formula(d, node.right, pins))
    raise ValueError("unknown Boolean expression")


def ordering():
    # Controls precede data. Interleave the corresponding bits of the nine
    # independent 32-bit words to keep arithmetic state small.
    priority = [*range(330, 334), *range(290, 298), 288, 289, *range(298, 330)]
    for bit in range(32):
        priority += [256 + bit] + [32 * i + bit for i in range(8)]
    require(sorted(priority) == list(range(COUNT)), "invalid variable order")
    return {v: j + 19 for j, v in enumerate(priority)}


class Network:
    def __init__(self, text):
        self.registers = states(text)
        self.cells, self.drivers = circuit(text)
        self.other = aliases(text)
        self.bybit = {j: n for n, (j, _) in self.registers.items()}
        require(
            set(self.bybit) == set(range(COUNT))
            and {k for k, (_, o, _) in self.cells.items() if o == "Q"}
            == set(self.registers),
            "register census",
        )
        require(not set(self.other) & set(self.drivers), "driven alias")

    def actual(self, d, values, prior):
        cache = {"1'h0": 0, "1'h1": 1, "1'b0": 0, "1'b1": 1, **values}
        active = set()

        def visit(w):
            if w in cache:
                return cache[w]
            require(w not in active, "cyclic netlist")
            active.add(w)
            if w in self.other:
                answer = visit(self.other[w])
            else:
                require(w in self.drivers, "undriven net " + w)
                name = self.drivers[w]
                kind, out, connections = self.cells[name]
                if out == "Q":
                    idx = self.registers[name][0]
                    answer = prior[idx]
                else:
                    ports = {k: visit(v) for k, v in connections.items() if k != out}
                    answer = formula(d, expression(kind, out), ports)
            active.remove(w)
            cache[w] = answer
            return answer

        after = []
        for idx in range(len(self.bybit)):
            cell = self.bybit[idx]
            pins = self.cells[cell][2]
            require(
                visit(pins["CLK"]) == values["clk"] and visit(pins["RESET_B"]) == 1,
                "clock or reset mismatch " + cell,
            )
            after.append(visit(pins["D"]))
        outputs = [
            visit(f"{k}[{j}]")
            for k in ("uo_out", "uio_out", "uio_oe")
            for j in range(8)
        ]
        return after, outputs

    def structure(self):
        order = [f"delay_{i:03d}" for i in range(1, 126)]
        for k in order:
            require(self.cells[k][0] == "sg13cmos5l_dlygate4sd3_1", "delay type " + k)
        require(
            "carry_branch" in self.cells
            and self.cells["carry_branch"][0].startswith("sg13cmos5l_buf_"),
            "missing dedicated buffer",
        )
        line = set(order) | {"carry_branch"}
        memo = {}
        active = set()

        def visit(wire):
            if wire in memo:
                return memo[wire]
            require(wire not in active, "loop")
            active.add(wire)
            sources = set()
            chains = set()
            if wire in self.drivers:
                name = self.drivers[wire]
                _, out, pins = self.cells[name]
                if out == "Q":
                    pos = self.registers[name][0]
                    sources.add(pos)
                    if pos == 288:
                        chains.add(())
                else:
                    for k, v in pins.items():
                        if k != out:
                            roots, paths = visit(v)
                            sources.update(roots)
                            chains.update(paths)
                    if name in line:
                        require(sources == {288} and len(chains) == 1, "foreign launch")
                        chains = {path + (name,) for path in chains}
            active.remove(wire)
            memo[wire] = (sources, chains)
            return memo[wire]

        for j in range(COUNT):
            n = self.bybit[j]
            roots, paths = visit(self.cells[n][2]["D"])
            if j < 256:
                require(
                    paths == {(*order[:112], "carry_branch")},
                    "wrong path at " + str(j),
                )
                require(
                    j in roots and all(k >= 256 or k // 32 == j // 32 for k in roots),
                    "lane sharing",
                )
            elif 298 <= j < 314:
                require(paths == {tuple(order[: 110 + j - 298])}, "wrong tap " + str(j))
            else:
                require(not any(paths), "line enters control logic")
        return {
            "state": [self.bybit[k] for k in range(COUNT)],
            "ordered_cells": order,
            "fork": "carry_branch",
            "source": self.bybit[288],
            "isolator": self.cells["carry_branch"][0],
            "repair_delays": sum(
                k == "sg13cmos5l_dlygate4sd3_1" and n not in line
                for n, (k, _, _) in self.cells.items()
            ),
            "types": dict(Counter(k for k, _, _ in self.cells.values())),
        }


def reference(d, prior, inputs, swapped):
    def op_and(*args):
        val = 1
        for x in args:
            val = d.gate("&", val, x)
        return val

    def op_or(*args):
        val = 0
        for x in args:
            val = d.gate("|", val, x)
        return val

    def neg(x):
        return d.gate("^", 1, x)

    def choose(selector, one, zero):
        return op_or(op_and(selector, one), op_and(neg(selector), zero))

    def word_mux(sel, a, b):
        return [choose(sel, x, y) for x, y in zip(a, b, strict=True)]

    def constant(n, width):
        return [(n >> i) & 1 for i in range(width)]

    def add(x, y, c):
        result = []
        for u, v in zip(x, y, strict=True):
            result.append(d.gate("^", c, d.gate("^", u, v)))
            c = op_or(op_and(u, v), op_and(u, c), op_and(v, c))
        return result

    reset_n, enabled = inputs["rst_n"], inputs["ena"]
    pins = [inputs[f"uio_in[{i}]"] for i in range(8)]
    write_data = [inputs[f"ui_in[{i}]"] for i in range(8)]
    commands = [
        op_and(*[bit if code >> i & 1 else neg(bit) for i, bit in enumerate(pins)])
        for code in range(256)
    ]
    a = prior[256:288]
    ci = prior[288]
    control = prior[290:298]
    count = prior[322:330]
    flags = prior[330:334]
    armed, pending, done, _ = flags
    launch = op_and(enabled, commands[193], armed)
    capture = op_and(enabled, commands[193], pending)
    load = op_and(enabled, neg(pending), op_or(*commands[128:169]))
    arm = op_and(enabled, neg(pending), commands[192])
    extra = op_and(enabled, commands[193], done, neg(armed), neg(pending))
    bad = op_or(op_and(neg(enabled), armed), op_and(enabled, op_or(*commands[43:])))
    # Priority written from lowest to highest, with pending ahead of commands.
    new = word_mux(bad, constant(8, 4), flags)
    new = word_mux(extra, flags, new)
    new = word_mux(load, constant(0, 4), new)
    new = word_mux(launch, [0, 1, done, flags[3]], new)
    new = word_mux(arm, constant(1, 4), new)
    new = word_mux(pending, [armed, 0, capture, neg(capture)], new)
    next_count = word_mux(
        op_and(extra, neg(op_and(*count))), add(count, constant(1, 8), 0), count
    )
    next_count = word_mux(arm, constant(0, 8), next_count)
    after = prior.copy()
    after[330:] = new
    after[322:330] = next_count
    after[314:322] = word_mux(capture, write_data, prior[314:322])
    after[298:314] = word_mux(capture, [ci] * 16, prior[298:314])
    after[290:298] = word_mux(arm, write_data, control)
    after[289] = choose(launch, ci, prior[289])
    after[288] = choose(
        launch,
        d.gate("^", ci, neg(control[6])),
        choose(op_and(load, commands[168]), write_data[0], ci),
    )
    for chunk in range(4):
        where = slice(256 + 8 * chunk, 264 + 8 * chunk)
        after[where] = word_mux(
            op_and(load, commands[164 + chunk]), write_data, prior[where]
        )
    methods = (1, 0, 0, 1, 3, 2, 2, 3) if swapped else (0, 1, 1, 0, 2, 3, 3, 2)
    for lane, k in enumerate(methods):
        start = lane * 32
        q = prior[start : start + 32]
        result = word_mux(control[7], [ci] * 32, add(a, q, ci))
        for j in range(4):
            enable = op_and(
                load, op_or(commands[128 + 4 * lane + j], commands[160 + j])
            )
            loc = slice(8 * j, 8 * j + 8)
            after[start + 8 * j : start + 8 * j + 8] = word_mux(
                op_and(capture, control[k]),
                result[loc],
                word_mux(enable, write_data, q[loc]),
            )
    old_data = (
        prior[:288]
        + [ci, prior[289], *constant(41, 6)]
        + prior[290:330]
        + flags
        + constant(13, 4)
    )
    require(len(old_data) == 344 and len(after) == COUNT, "scoreboard widths")
    response = [
        op_and(
            enabled,
            op_or(*(op_and(commands[j], old_data[j * 8 + i]) for j in range(43))),
        )
        for i in range(8)
    ]
    return [op_and(bit, reset_n) for bit in after], response + [0] * 16


def prove(text, mode, *, parser=Network, isolated=False):
    network = parser(text)
    detail = network.structure()
    d = Diagram()
    pins = {"clk": d.node(0), "rst_n": d.node(1), "ena": d.node(2)}
    for i in range(8):
        pins[f"uio_in[{i}]"] = d.node(3 + i)
        pins[f"ui_in[{i}]"] = d.node(11 + i)
    order = ordering()
    prior = [d.node(order[j]) for j in range(COUNT)]
    actual, pads = network.actual(d, pins, prior)
    target, want = reference(d, prior, pins, "flip" in mode)
    discrepancy = [
        i
        for i, (a, b) in enumerate(zip(actual + pads, target + want, strict=True))
        if a != b
    ]
    require(not discrepancy, "unequal state or outputs " + repr(discrepancy[:20]))
    mutants = {
        "operand": (actual[256], actual[259]),
        "inactive_lane": (actual[0], prior[0]),
        "tap": (actual[298], prior[298]),
        "carry": (actual[288], prior[288]),
        "clock": (pins["clk"], 1),
        "status": (pads[2], 0),
        "stale": (actual[332], prior[332]),
    }
    if isolated:
        for name in ("arithmetic_gate", "bypass_gate"):
            ports = network.cells[name][2]
            previous = ports["A"]
            try:
                ports["A"] = "1'h0"
                broken, _ = network.actual(d, pins, prior)
            finally:
                ports["A"] = previous
            mutants[name] = (broken[31], target[31])
    counterexamples = {}
    for name, (left, right) in mutants.items():
        value = d.witness(d.gate("^", left, right))
        require(
            d.evaluate(left, value) != d.evaluate(right, value),
            "failed negative control",
        )
        counterexamples[name] = hex(value)
    return {
        "schema": "sv-carry-relation-1",
        "physical": False,
        "approved": False,
        "net": digest(text.encode()),
        "mode": mode,
        "registers": COUNT,
        "outputs": len(pads),
        "free": len(pins) + len(prior),
        "mutants": counterexamples,
        "nodes": len(d.nodes),
        "topology": detail,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=stage.MODES)
    cli.add_argument("net", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    verify()
    result = prove(args.net.read_text(), args.mode)
    with args.out.open("xb") as writer:
        writer.write(formatted(result))
    print(args.mode, result["nodes"], "nodes and", len(result["mutants"]), "controls")
