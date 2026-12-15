"""Exhaustive settled arithmetic and transfer of the fixed two-edge stimuli."""

import re
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from asic.product import net
from benchmark.product.truth import INPUTS, MASK, columns, golden
from characterization.exercise.model import Signal

from . import design, formal
from .design import digest, formatted, require

LANES = tuple(range(8))
ALL = tuple(range(96))


def indices(lane):
    require(lane in LANES, "lane")
    k = 16 * lane if lane < 4 else 64 + 8 * (lane - 4)
    return range(k, k + (16 if lane < 4 else 8))


def role(bit):
    require(0 <= bit < 96, "endpoint")
    return bit // 16 if bit < 64 else 4 + (bit - 64) // 8


def family(lane):
    return "product" if lane < 4 else "filter"


def command(netname, a):
    if netname in ("1'b0", "1'h0"):
        return 0
    if netname in ("1'b1", "1'h1", "ena", "rst_n"):
        return MASK
    m = re.fullmatch(r"(ui|uio)_in\[([0-7])\]", netname)
    require(m, "unrecognized stimulus source " + netname)
    i = int(m[2])
    return a[i] if m[1] == "ui" else MASK * ((47 >> i) & 1)


class Network(net.Net):
    def __init__(self, text, *, interfaces=None):
        super().__init__(text, interfaces=interfaces)
        self.registers = formal.registers(text)
        self.ids = {i: k for k, (i, _) in self.registers.items()}
        require(self.registers.keys() == self.flops.keys(), "state mismatch")
        self.q = [self.flops[self.ids[j]]["Q"] for j in range(124)]
        self.d = [self.flops[self.ids[j]]["D"] for j in range(124)]
        self.index = {w: i for i, w in enumerate(self.q)}
        require(len(self.index) == 124, "merged registers")
        self.io = SimpleNamespace(
            registers=self.registers,
            pins={k: v for k, (_, v) in self.pins.items()},
            kind={k: t for k, (t, _) in self.pins.items()},
            out={k: self.output(k) for k in self.outputs},
        )
        self.ordering, self.roots = self.order(self.d[:96])
        dep = {
            w: frozenset([self.index[w]]) if w in self.index else frozenset()
            for w in self.roots
        }
        self.users = {}
        for gate in self.ordering:
            w = self.outputs[gate]
            bits = frozenset().union(*(dep[t] for t in self.ins[gate].values()))
            dep[w] = bits
            if bits:
                owners = {role(j) for j in bits if j < 96}
                require(len(owners) <= 1, "cross-lane logic")
                self.users[gate] = next(iter(owners)) if owners else "mask"
        self.support = []
        for i, w in enumerate(self.d[:96]):
            bits = dep[w]
            expected = {96 + i % 16} if i < 64 else set()
            require(
                set(bits) & set(range(96, 124)) == expected
                and any(j < 96 for j in bits)
                and all(role(j) == role(i) for j in bits if j < 96),
                "nonlocal operand or mask",
            )
            self.support.append(sorted(bits))

    def run_inputs(self, p, q, m, a, second=None):
        values = {}
        for root in self.roots:
            if root in self.index:
                i = self.index[root]
                require(i < 112, "monitor reached data")
                v = p[i % 16] if i < 64 else q[i % 8] if i < 96 else m[i - 96]
                change = (
                    0
                    if second is None
                    else v
                    ^ (
                        second[0][i % 16]
                        if i < 64
                        else second[1][i % 8]
                        if i < 96
                        else v
                    )
                )
            else:
                v = command(root, a)
                change = 0
            values[root] = Signal(v, MASK ^ change)
        return self.settle(self.ordering, values)

    def verify_arithmetic(self):
        expected = columns(
            [((i & 255) * 37 + (i >> 8) * 45) & 255 for i in range(65536)], 8
        )
        proofs = []
        for value in (0, MASK):
            ans = self.run_inputs(INPUTS, INPUTS[8:], [value] * 16, INPUTS[:8])
            outputs = [ans[n] for n in self.d[:96]]
            ref = [v ^ value for v in golden()] * 4 + list(expected) * 4
            require(
                len(outputs) == 96
                and all(
                    q.stable == MASK and q.value == v
                    for q, v in zip(outputs, ref, strict=True)
                ),
                "arithmetic mismatch",
            )
            proofs.append(
                digest(b"".join(x.value.to_bytes(8192, "little") for x in outputs))
            )
        return {
            "cones": self.support,
            "tables": proofs,
            "unique_inputs": 65536,
            "cell_count_by_owner": {
                str(k): v for k, v in Counter(self.users.values()).items()
            },
        }

    def values(self, rows):
        def packed(key, n, i=None):
            return columns([r[key] if i is None else r[key][i] for r in rows], n)

        m = packed("mask", 16)
        a = packed("A", 8)
        u = packed("product", 16, 0)
        v = packed("product", 16, 1)
        b = packed("filter", 8, 0)
        c = packed("filter", 8, 1)
        first = self.run_inputs(u, b, m, a, (v, c))
        second = self.run_inputs(v, c, m, a)
        active = (1 << len(rows)) - 1
        for tick, signals in enumerate([first, second], 1):
            target = (
                list(packed("product", 16, tick)) * 4
                + list(packed("filter", 8, tick)) * 4
            )
            require(
                all(
                    (signals[w].value ^ t) & active == 0
                    for w, t in zip(self.d[:96], target, strict=True)
                ),
                "lost expected state",
            )
        require(
            first.keys() == second.keys()
            and all(
                (s.stable & (s.value ^ second[w].value)) == 0 for w, s in first.items()
            ),
            "unstable side pin",
        )
        return first, second

    def directed(self, values, row, index, lane):
        before, after = values
        flag = 1 << index
        kind = family(lane)
        bit = row[kind + "_bit"]
        launch = row[kind + "_launch"]
        ports = indices(lane)
        capture = self.ids[ports[bit]] + "/D"
        pin = capture
        w = self.d[ports[bit]]
        data = []
        held = {}
        links = {}
        while True:
            require((before[w].value ^ after[w].value) & flag, "unchanged wire")
            driver = self.drivers[w]
            polarity = int(bool(before[w].value & flag))
            data.append([w, polarity, driver + "/" + self.output(driver), pin])
            if driver in self.registers:
                require(self.registers[driver][0] == ports[launch], "unexpected launch")
                break
            unstable = [
                name
                for name, t in self.ins[driver].items()
                if not before[t].stable & flag
            ]
            if len(unstable) != 1:
                return {
                    "status": "unresolved",
                    "lane": lane,
                    "output": bit,
                    "at": driver,
                    "unresolved_pins": sorted(unstable),
                    "capture_d": capture,
                }
            (switch,) = unstable
            for p, t in self.ins[driver].items():
                if p != switch:
                    require(
                        (before[t].value ^ after[t].value) & flag == 0
                        and before[t].stable & flag,
                        "uncertain held pin",
                    )
                    held[driver + "/" + p] = int(bool(before[t].value & flag))
                    links[driver + "/" + p] = t
            pin = driver + "/" + switch
            w = self.ins[driver][switch]
        data.reverse()
        require(
            data[0][1] == ((row[kind][0] >> launch) & 1)
            and data[-1][1] == ((row[kind][1] >> bit) & 1),
            "wrong polarity",
        )
        return {
            "status": "stable",
            "lane": lane,
            "output": bit,
            "launch": launch,
            "capture_d": capture,
            "launch_q": data[0][2],
            "case": held,
            "side": links,
            "path": data,
        }

    def test(self):
        rows = design.population()
        levels = self.values(rows)
        out = {}
        for n, r in enumerate(rows):
            out["target" if n == 0 else "draw" + str(n - 1)] = [
                self.directed(levels, r, n, lane) for lane in LANES
            ]
        return out


def verify(netlist):
    graph = Network(netlist.decode())
    tables = graph.verify_arithmetic()
    trials = graph.test()
    stable = {
        k: [q["lane"] for q in v if q["status"] == "stable"] for k, v in trials.items()
    }
    require(set(stable) == {"target", *(f"draw{i}" for i in range(8))}, "coverage")
    ans = {
        "tests": trials,
        "source": digest(netlist),
        "physical": False,
        "approved": False,
        "evidence": "settled_gates",
        "stable": stable,
        "design": design.PIN,
        "tables": tables,
    }
    print("Graph", digest(formatted(ans)), stable, flush=True)
    return ans


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("netlist", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    design.check()
    design.write(a.output, formatted(verify(a.netlist.read_bytes())))
