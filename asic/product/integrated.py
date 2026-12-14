"""Trace the actual six feedback words through the shared mask, write mux and clock tree."""

import re
from collections import Counter, defaultdict
from types import SimpleNamespace

from benchmark.product.sources import dump, need, sha
from benchmark.product.truth import INPUTS, MASK, golden
from characterization.exercise.model import Signal

from . import net, pairs, proof

WORDS = range(6)
BITS = range(16)


def fixed(wire):
    if wire in ("ena", "rst_n", "1'h1", "1'b1"):
        return MASK
    if wire in ("1'h0", "1'b0"):
        return 0
    port = re.fullmatch(r"(ui|uio)_in\[([0-7])\]", wire)
    need(port, "undeclared leaf " + wire)
    data = 255 if port[1] == "ui" else 47
    return MASK * ((data >> int(port[2])) & 1)


def index(i):
    return 16 * i


class Circuit(net.Net):
    def __init__(self, text):
        super().__init__(text)
        regs = proof.register_map(text)
        self.reg = {i: name for name, (i, _pins) in regs.items()}
        self.q = [self.flops[self.reg[j]]["Q"] for j in range(124)]
        self.d = [self.flops[self.reg[j]]["D"] for j in range(124)]
        self.address = {w: i for i, w in enumerate(self.q)}
        need(
            set(regs) == set(self.flops) and len(set(self.q)) == 124,
            "different state ports",
        )
        self.io = SimpleNamespace(
            pins={k: v for k, (_, v) in self.pins.items()},
            kind={k: t for k, (t, _) in self.pins.items()},
            registers=regs,
            out={k: self.output(k) for k in self.outputs},
            source=dict(self.drivers),
        )
        # Include terminal clock loads without changing the annotated netlist.
        for k, t in self.io.kind.items():
            if re.fullmatch(r"clkload\d+", k):
                need(t.startswith(("sg13cmos5l_inv_", "sg13cmos5l_buf_")), "clock load")
                self.io.out[k] = "Y" if "_inv_" in t else "X"
        self.reach = {}
        self.users = defaultdict(set)
        self.words = [Word(self, i) for i in WORDS]
        for k, owners in self.users.items():
            if len(owners) > 1:
                need(
                    not any(
                        z < 96 for z in self.reach[self.outputs[k]] if type(z) is int
                    ),
                    "shared cell with a data input",
                )

    def inventory(self):
        counts = Counter()
        groups = {}
        for g, owners in self.users.items():
            roots = self.reach[self.outputs[g]]
            category = purpose(roots)
            counts[category] += 1
            if len(owners) > 1:
                groups[g] = {"banks": sorted(owners), "type": category}
        return {
            "total_instances": len(self.pins),
            "state_bits": len(self.reg),
            "input_cells": dict(counts),
            "shared": groups,
            "registers": {str(k): v for k, v in sorted(self.reg.items())},
            "clock_loads": sorted(k for k in self.pins if k.startswith("clkload")),
            "words": [b.summary() for b in self.words],
        }


def purpose(roots):
    local = any(type(k) is int and k < 96 for k in roots)
    mask = any(type(k) is int and k >= 96 for k in roots)
    control = any(type(k) is str for k in roots)
    return (
        "+".join(
            v for v, ok in (("data", local), ("mask", mask), ("control", control)) if ok
        )
        or "constant"
    )


class Word:
    def __init__(self, circuit, i):
        self.c = c = circuit
        self.i = i
        self.current = c.q[index(i) : index(i + 1)]
        self.ends = c.d[index(i) : index(i + 1)]
        self.mask = c.q[96:112]
        self.lookup = {w: j for j, w in enumerate(self.current)}
        self.lookup_mask = {w: j for j, w in enumerate(self.mask)}
        self.order, self.roots = c.order(self.ends)
        self.control = {
            w: fixed(w) for w in self.roots - set(self.current) - set(self.mask)
        }
        need(set(self.mask + self.current) <= self.roots, "missing word or mask bit")
        for w in self.roots:
            c.reach[w] = frozenset([c.address.get(w, w)])
        for k in self.order:
            w = c.outputs[k]
            support = frozenset().union(*(c.reach[s] for s in c.ins[k].values()))
            need(c.reach.setdefault(w, support) == support, "support disagreement")
            c.users[k].add(i)
        for bit, w in enumerate(self.ends):
            members = {k for k in c.reach[w] if type(k) is int}
            need(
                {k for k in members if k >= 96} == {96 + bit}
                and all(j // 16 == i for j in members if j < 96)
                and len(members) >= 2,
                "data dependency outside bank or corresponding mask bit",
            )
        self.result = golden()
        self.unit = {}

    def summary(self):
        roots = [sorted(map(str, self.c.reach[w])) for w in self.ends]
        types = Counter(purpose(self.c.reach[self.c.outputs[k]]) for k in self.order)
        return {
            "bank": self.i,
            "gates": len(self.order),
            "types": dict(types),
            "inputs": roots,
            "topology": sha(dump([[k, *self.c.pins[k]] for k in self.order])),
        }

    def apply(self, words, masks, launch=None):
        values = {w: Signal(m, MASK) for w, m in self.control.items()}
        values.update(
            {
                w: Signal(words[j], 0 if launch == j else MASK)
                for w, j in self.lookup.items()
            }
        )
        values.update({w: Signal(masks[j], MASK) for w, j in self.lookup_mask.items()})
        return self.c.settle(self.order, values)

    def fixed_mask(self, x):
        need(x in (0, 1), "mask bit")
        data = self.apply(INPUTS, [x * MASK] * 16)
        values = {k: s.value for k, s in data.items()}
        need(
            all(v.stable == MASK for v in data.values())
            and all(
                (values[w] ^ x * MASK) == self.result[j]
                for j, w in enumerate(self.ends)
            ),
            "mask partition",
        )
        return values

    def changes(self, launch):
        need(launch in BITS, "launch bit")
        final = tuple(v ^ (MASK if i == launch else 0) for i, v in enumerate(INPUTS))
        masks = tuple(v ^ f for v, f in zip(final, self.result, strict=True))
        first = self.apply(INPUTS, masks, launch)
        last = self.apply(final, masks)
        ans = {}
        for w, s in first.items():
            t = last[w]
            need(
                t.stable == MASK and ((s.value ^ t.value) & s.stable) == 0,
                "incorrect stable wire",
            )
            ans[w] = (s.value, t.value, s.stable)
        for k, w in enumerate(self.ends):
            q2 = masks[k] ^ pairs.flip(self.result[k], launch)
            need(ans[w][:2] == (final[k], q2), "wrong two-edge transition")
        return ans
