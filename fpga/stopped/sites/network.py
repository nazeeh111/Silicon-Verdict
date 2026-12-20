"""Read the narrow combinational language emitted for two frozen iCE40 images.

Nodes are addressed by their output wires. Count LUT and carry primitives
separately, even if both occupy the same logic cell. No time units here.
"""

import re
from collections import Counter
from typing import NamedTuple

from .check import DECODED, need, sha

NUM = r"(?:1'b[01]|[01])"
NET = r"(?:n[0-9]+|[A-Z][A-Z_]*)"
ARG = f"(?:{NET}|{NUM})"
XYZ = r" +(\d+) +(\d+) +(\d+) \*/ "
GATE = re.compile(r"assign +(" + NET + r") += /\* (LUT|CARRY)" + XYZ + r"(.+);")
ALIAS = re.compile(r"/\* FF" + XYZ + r"assign (" + NET + r") = (" + NET + r");")
REG = re.compile(
    r"/\* FF"
    + XYZ
    + r"always @\(posedge (BURST|CLK)\) if \(("
    + ARG
    + r")\) ("
    + NET
    + r") <= ("
    + ARG
    + r") \? (1'b[01]) : ("
    + ARG
    + r");"
)
CONST = re.compile(r"assign +(" + NET + r") += (" + NUM + r");")
TOKEN = re.compile(ARG + r"|[!()&|?:]")
ZERO = {"0", "1'b0"}
ONE = {"1", "1'b1"}
INPUTS = {"CLK", "BURST", "RX", "BTN_N"}


class Gate(NamedTuple):
    kind: str
    site: tuple
    tree: tuple | str
    inputs: tuple


class Register(NamedTuple):
    site: tuple
    clock: str
    enable: str
    reset: str
    value: str
    data: str


def parse(expr):
    """A scalar bit, logical inversion, &, |, or conditional. No eval."""
    tokens = TOKEN.findall(expr)
    need("".join(tokens) == expr.replace(" ", ""), "unexpected expression")
    terms = iter([*tokens, None])
    peek = next(terms)

    def take(expected=None):
        nonlocal peek
        current = peek
        need(
            current is not None and expected in (None, current),
            "missing operator or term",
        )
        peek = next(terms)
        return current

    def single():
        if peek == "(":
            take()
            a = conditional()
            take(")")
            return a
        if peek == "!":
            take()
            return ("!", single())
        name = take()
        need(re.fullmatch(ARG, name) is not None, "invalid leaf")
        return name

    def product():
        val = single()
        while peek == "&":
            val = (take(), val, single())
        return val

    def conditional():
        val = product()
        while peek == "|":
            val = (take(), val, product())
        if peek == "?":
            take()
            yes = conditional()
            take(":")
            return ("?", val, yes, conditional())
        return val

    root = conditional()
    need(peek is None, "extra expression")
    return root, tuple(sorted(set(re.findall(r"\b" + NET + r"\b", expr))))


def loc(match, start=1):
    x, y, z = tuple(int(match[i]) for i in range(start, start + 3))
    need(x > 0 and y > 0 and z < 8, "cell coordinates")
    return x, y, z


class Network:
    def __init__(self, mode, source):
        need(sha(source) == DECODED[mode], "unrecognized network")
        self.regs = {}
        self.alias = {}
        self.gates = {}
        self.cache = {}
        targets = set(INPUTS)
        placed = set()
        for line in source.decode("ascii").splitlines():
            if (
                line.startswith(
                    ("module ", "endmodule", "input ", "output ", "reg ", "wire ", "//")
                )
                or not line
            ):
                continue
            if m := REG.fullmatch(line):
                key = m[6]
                site = loc(m)
                self.regs[key] = Register(site, m[4], m[5], m[7], m[8], m[9])
                tag = ("FF", site)
            elif m := GATE.fullmatch(line):
                key = m[1]
                site = loc(m, 3)
                root, inputs = parse(m[6])
                self.gates[key] = Gate(m[2], site, root, inputs)
                tag = (m[2], site)
            elif m := ALIAS.fullmatch(line):
                key = m[4]
                self.alias[key] = m[5]
                tag = ("FF", loc(m))
            elif m := CONST.fullmatch(line):
                key = m[1]
                self.alias[key] = m[2]
                tag = None
            else:
                raise ValueError("unreadable primitive: " + line[:90])
            need(
                key not in targets and tag not in placed,
                "repeated drive or site",
            )
            targets.add(key)
            if tag is not None:
                placed.add(tag)
        need(
            Counter(r.clock for r in self.regs.values()) == {"BURST": 144, "CLK": 389},
            "clock counts",
        )
        need(
            all(x in targets for g in self.gates.values() for x in g.inputs),
            "undriven gate",
        )

    def cone(self, key, stack=frozenset()):
        """Return (primitive names, register/pin leaves, structural depth)."""
        if key in self.cache:
            return self.cache[key]
        need(key not in stack, "combinational loop")
        if key in self.regs or key in INPUTS:
            return (frozenset(), frozenset([key]), 0)
        if key in ZERO | ONE:
            return (frozenset(), frozenset(), 0)
        if key in self.alias:
            result = self.cone(self.alias[key], stack | {key})
        else:
            need(key in self.gates, "unbound leaf")
            sub = [self.cone(k, stack | {key}) for k in self.gates[key].inputs]
            result = (
                frozenset([key]).union(*(x[0] for x in sub)),
                frozenset().union(*(x[1] for x in sub)),
                1 + max((x[2] for x in sub), default=0),
            )
        self.cache[key] = result
        return result

    def volume(self, nodes):
        counts = Counter(self.gates[k].kind for k in nodes)
        spots = {self.gates[k].site for k in nodes}
        return {"lut": counts["LUT"], "carry": counts["CARRY"], "positions": len(spots)}

    def union(self, roots):
        cones = [self.cone(k) for k in roots]
        return (
            set().union(*(x[0] for x in cones)),
            set().union(*(x[1] for x in cones)),
            max(x[2] for x in cones),
        )

    def inputs(self):
        ctrl = set()
        for r in self.regs.values():
            if r.clock == "BURST":
                for pin in (r.data, r.enable, r.reset):
                    for t in self.cone(pin)[1]:
                        need(t in self.regs, "raw pin in burst domain")
                        if self.regs[t].clock == "CLK":
                            ctrl.add(t)
        return ctrl

    def report(self, index):
        need(
            len(index) == 64
            and [8 * (a["address"] - 6) + a["bit"] for a in index] == list(range(64)),
            "index",
        )
        mapped = set()
        lanes = []
        allnodes = set()
        pools = []
        clk = self.inputs()
        for i in range(0, 64, 8):
            rows = index[i : i + 8]
            keys = {row["q"] for row in rows}
            need(len(keys) == 8 and not (keys & mapped), "reused register")
            mapped.update(keys)
            for row in rows:
                reg = self.regs[row["q"]]
                need(
                    reg.site == (row["x"], row["y"], row["slot"])
                    and reg.clock == "BURST",
                    "wrong register",
                )
            entry = {"address": rows[0]["address"], "role": rows[0]["role"]}
            for pin in ("data", "enable", "reset"):
                roots = [getattr(self.regs[r["q"]], pin) for r in rows]
                nodes, leaves, depth = self.union(roots)
                allnodes.update(nodes)
                if pin == "data":
                    pools.append(nodes)
                entry[pin] = {
                    **self.volume(nodes),
                    "depth": depth,
                    "inputs": sorted(leaves),
                    "other_burst": sorted(leaves - keys - clk),
                    "bits": [
                        {
                            "root": k,
                            "depth": self.cone(k)[2],
                            "nodes": sorted(self.cone(k)[0]),
                        }
                        for k in roots
                    ],
                }
            lanes.append(entry)
        d = set().union(*pools)
        sharing = []
        for i, t in enumerate(pools):
            for j, u in enumerate(pools[:i]):
                sharing.append(
                    {
                        "addresses": [j + 6, i + 6],
                        "same_role": lanes[i]["role"] == lanes[j]["role"],
                        **self.volume(t & u),
                    }
                )
        return {
            "clock_inputs": sorted(clk),
            "logic": {
                k: [self.gates[k].kind, *self.gates[k].site] for k in sorted(allnodes)
            },
            "data": self.volume(d),
            "data_enable_reset": self.volume(allnodes),
            "shared_data": self.volume(
                {k for k in d if sum(k in t for t in pools) > 1}
            ),
            "lanes": lanes,
            "pairs": sharing,
        }
