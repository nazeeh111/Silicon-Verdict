"""Directed single-bit witnesses on the archived Tiny Tapeout engineering netlist.

A Python integer is a truth table of all 65,536 input words. Transitions
are kept only through gates with one provably switching input, with every
other pin stable. Interval scores describe the SDF entries, not devices.
"""

import argparse
import ast
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import re
from typing import NamedTuple

from library import HERE, verify
from shuttle import TOP, SHUTTLE, FILES, validate
from timing import cells, blocks, prop

SDF = {
    "tt": (
        "typ_1p20V_25C",
        "e02de0290c756057c3d7d6d6b31db15a7d89567dea5024fa5dcea0d24c875050",
    ),
    "ss": (
        "slow_1p08V_125C",
        "c8c2e0e918d767a37bc99eb10321b7605538a09952889899fa1007e7e7888abd",
    ),
    "ff": (
        "fast_1p32V_m40C",
        "a826d0e44746c80807bdc818b937ff95b4e7dec22c0b3cb720ddc9aa94da742b",
    ),
}
UNCERTAINTY = 250
FULL = (1 << 65536) - 1
BITS = [(FULL // (1 + (1 << (1 << i)))) << (1 << i) for i in range(16)]
RISE, FALL = 0, 1
OUT = HERE / "results/transitions.json"


def flip(values, bit):
    """At position i return the original truth bit at i XOR (1 << bit)."""
    mask = BITS[bit]
    return ((values & mask) >> (1 << bit)) | ((values & (FULL ^ mask)) << (1 << bit))


@dataclass(frozen=True)
class Signal:
    value: int
    stable: int

    def __invert__(self):
        return Signal(FULL ^ self.value, self.stable)

    def __and__(self, b):
        # A stable controlling zero makes the output stable.
        return Signal(
            self.value & b.value,
            (self.stable & b.stable)
            | (self.stable & ~self.value)
            | (b.stable & ~b.value),
        )

    def __or__(self, b):
        return ~(~self & ~b)

    def __xor__(self, b):
        return Signal(self.value ^ b.value, self.stable & b.stable)


@lru_cache(None)
def expression(kind, output):
    lib = cells("tt")[kind.replace("sg13cmos5l_", "sg13g2_")]
    body = dict(blocks(lib, "pin", 4))[output]
    text = prop(body, "function").translate(str.maketrans("!*+", "~&|"))
    return ast.parse(text, mode="eval").body


def logic(node, args):
    """Interpret only the Boolean grammar of the pinned cell library."""
    if isinstance(node, ast.Name):
        return args[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
        return ~logic(node.operand, args)
    if isinstance(node, ast.BinOp):
        op = {
            ast.BitAnd: Signal.__and__,
            ast.BitOr: Signal.__or__,
            ast.BitXor: Signal.__xor__,
        }
        return op[type(node.op)](logic(node.left, args), logic(node.right, args))
    if isinstance(node, ast.Constant) and node.value in (0, 1):
        return Signal(FULL * node.value, FULL)
    raise ValueError("unsupported Boolean grammar")


def interval(text):
    nums = text.split(":")
    if len(nums) != 3 or not all(re.fullmatch(r"-?[0-9]+\.[0-9]{3}", n) for n in nums):
        raise ValueError("unexpected delay triple " + text)
    ps = [int(n.replace(".", "")) for n in nums]
    return min(ps), max(ps)


def plus(*parts):
    return tuple(map(sum, zip(*parts, strict=True)))


def minus(a, b):
    return a[0] - b[1], a[1] - b[0]


def merge(a, b):
    return min(a[0], b[0]), max(a[1], b[1])


class DelayTables:
    """Strict subset of SDF 3.0 used in this one artifact, in integer ps."""

    def __init__(self, corner, net):
        name, digest = SDF[corner]
        path = SHUTTLE / f"final/sdf/nom_{name}/{TOP}__nom_{name}.sdf"
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("unknown SDF")
        self.read_tables(path.read_text(), net, (7153, 10258, 784, 784))

    def read_tables(self, raw, net, census):
        """Parse a digest-verified SDF body and check design-specific counts."""
        if "(TIMESCALE 1ns)" not in raw or "(DIVIDER .)" not in raw:
            raise ValueError("units or hierarchy")
        self.arcs = {}
        self.wires = {}
        self.setup = {}
        self.width = {}
        seen = Counter()
        for chunk in raw.split("\n (CELL\n")[1:]:
            inst = re.search(r"\(INSTANCE ([^\s)]+)\)", chunk)
            if inst is None:
                if f'(CELLTYPE "{TOP}")' not in chunk:
                    raise ValueError("unexpected top")
                for src, dst, rise, fall in re.findall(
                    r"\(INTERCONNECT (\S+) (\S+) \(([^()]*)\)(?: \(([^()]*)\))?\)",
                    chunk,
                ):
                    if dst in self.wires:
                        raise ValueError("multiple interconnect drivers")
                    self.wires[dst] = (src, (interval(rise), interval(fall or rise)))
                continue
            ins = inst[1]
            if f'(CELLTYPE "{net.kind[ins]}")' not in chunk:
                raise ValueError("SDF cell type mismatch")
            for p, q, rise, fall in re.findall(
                r"\(IOPATH (\w+) (\w+) \(([^()]*)\) \(([^()]*)\)\)", chunk
            ):
                seen["arcs"] += 1
                if p == "RESET_B" and q == "Q":
                    continue
                if q != net.out[ins]:
                    raise ValueError("wrong output")
                for edge, triplet in enumerate([rise, fall]):
                    key = ins, p, edge
                    # Envelope over all listed conditional and default cell paths.
                    pair = interval(triplet)
                    self.arcs[key] = merge(self.arcs.get(key, pair), pair)
            # A collapsed dictionary cannot distinguish duplicates from one check.
            # Accept only the standalone forms in the pinned timing files.
            for edge, triplet in re.findall(
                r"(?m)^[ \t]*\(SETUP \((pos|neg)edge D\) \(posedge CLK\) \(([^()]*)\)\)[ \t]*$",
                chunk,
            ):
                key = ins, int(edge == "neg")
                if key in self.setup:
                    raise ValueError("duplicate setup timing constraint")
                self.setup[key] = interval(triplet)
            for edge, triplet in re.findall(
                r"(?m)^[ \t]*\(WIDTH \((pos|neg)edge CLK\) \(([^()]*)\)\)[ \t]*$", chunk
            ):
                key = ins, int(edge == "neg")
                if key in self.width:
                    raise ValueError("duplicate pulse timing constraint")
                self.width[key] = interval(triplet)
            # The nominal reset is held inactive during our registered transition.
            reset = re.findall(
                r"(?m)^[ \t]*\(WIDTH \(negedge RESET_B\) \(([^()]*)\)\)[ \t]*$", chunk
            )
            if len(reset) > 1:
                raise ValueError("duplicate reset width")
            for value in reset:
                interval(value)
            seen["reset"] += len(reset)
        clauses = len(re.findall(r"\(\s*(?:SETUP(?:HOLD)?|WIDTH)\b", raw, re.I))
        if clauses != len(self.width) + len(self.setup) + seen["reset"]:
            raise ValueError("unsupported SDF timing check")
        if self.width.keys() != self.setup.keys() or any(
            (reg, 1 - e) not in self.width for reg, e in self.width
        ):
            raise ValueError("unmatched data and pulse constraints")
        if (len(self.wires), seen["arcs"], len(self.setup), len(self.width)) != census:
            raise ValueError(
                "unexpected SDF coverage "
                + str((len(self.wires), seen, len(self.setup), len(self.width)))
            )
        self.net = net
        self.used = set()

    def interconnect(self, n, p, e):
        key = n + "." + p
        src, delays = self.wires[key]
        if self.net.source(n, p) != src:
            raise ValueError(
                f"Verilog and SDF disagree at {key} expected {self.net.source(n, p)} saw {src}"
            )
        self.used.add(key)
        return delays[e]

    @lru_cache(None)
    def clock(self, reg, edge):
        t = (0, 0)
        n, p = reg, "CLK"
        seen = set()
        while True:
            if n in seen:
                raise ValueError("clock loop")
            seen.add(n)
            t = plus(t, self.interconnect(n, p, edge))
            src = self.net.source(n, p)
            if src == "clk":
                return t
            n, q = src.split(".")
            if not self.net.kind[n].startswith("sg13cmos5l_buf_") or q != "X":
                raise ValueError("clock tree is not a positive buffer cascade")
            p = "A"
            t = plus(t, self.arcs[n, p, edge])


class Circuit:
    def __init__(self, path):
        self.kind = {}
        self.pins = {}
        self.out = {}
        self.driver = {}
        self.flops = {}
        self.uses = Counter()
        v = path.read_text()
        for kind, n, body in re.findall(
            r"^ (sg13cmos5l_\w+)\s+(\w+)\s*\(([^;]*)\);", v, re.M
        ):
            if n in self.kind:
                raise ValueError("repeated instance")
            self.kind[n] = kind
            if kind.startswith(("sg13cmos5l_decap", "sg13cmos5l_fill")):
                continue
            pins = {
                k: b.strip().lstrip("\\")
                for k, b in re.findall(r"\.(\w+)\(([^()]*)\)", body)
            }
            # Seven load-only CTS buffers have no connected output pin.
            if (
                re.fullmatch(r"clkload[0-6]", n)
                and kind == "sg13cmos5l_buf_8"
                and set(pins) == {"A"}
            ):
                self.out[n] = "X"
                self.pins[n] = pins
                self.uses.update(pins.values())
                continue
            (q,) = [p for p in pins if p in {"Q", "X", "Y", "L_HI", "L_LO"}]
            self.out[n] = q
            output = pins.pop(q)
            if output in self.driver:
                raise ValueError("multiple drivers")
            self.driver[output] = n + "." + q
            self.pins[n] = pins
            self.uses.update(pins.values())
            if q == "Q":
                self.flops[n] = output
        if len(self.kind) != 5147 or len(self.flops) != 392:
            raise ValueError("unexpected netlist grammar")

    def source(self, n, p):
        wire = self.pins[n][p]
        return self.driver.get(wire, wire)

    def cone(self, lane):
        prefix = "edges" if lane == 15 else f"lane_{lane}.sampled"
        capture = [self.driver[f"{prefix}[{i}]"].split(".")[0] for i in range(8)]
        sources = {}
        order = []
        marked = set()

        def walk(src):
            if src in marked:
                return
            marked.add(src)
            if "." not in src:
                if src not in ("rst_n", "ena"):
                    raise ValueError("unexpected direct input " + src)
                sources[src] = None
                return
            n, q = src.split(".")
            if q == "Q":
                wire = self.flops[n]
                if lane == 15:
                    match = re.fullmatch(r"edges\[([0-7])\]", wire)
                    if not match:
                        raise ValueError("foreign state " + wire)
                    sources[src] = int(match[1])
                else:
                    match = re.fullmatch(rf"lane_{lane}\.([ab])_q\[([0-7])\]", wire)
                    if not match:
                        raise ValueError("shared register " + wire)
                    sources[src] = int(match[2]) + 8 * (match[1] == "b")
                return
            inputs = {p: self.source(n, p) for p in self.pins[n]}
            for x in inputs.values():
                walk(x)
            order.append((n, src, inputs, expression(self.kind[n], q)))

        for reg in capture:
            walk(self.source(reg, "D"))
        return capture, sources, order


class PathRecord(NamedTuple):
    mask: int
    edge: int
    launch: str
    hops: tuple


def evaluate_cone(cone, bit):
    _, sources, order = cone
    vals = {}
    paths = {}
    for src, i in sources.items():
        vals[src] = Signal(FULL if i is None else BITS[i], 0 if i == bit else FULL)
        paths[src] = (
            []
            if i != bit
            else [
                PathRecord(
                    BITS[i] if e == FALL else FULL ^ BITS[i], e, src.split(".")[0], ()
                )
                for e in (RISE, FALL)
            ]
        )
    for n, src, pins, expr in order:
        args = {p: vals[x] for p, x in pins.items()}
        result = logic(expr, args)
        vals[src] = result
        change = result.value ^ flip(result.value, bit)
        if change & result.stable:
            raise ValueError("changed output marked stable")
        records = []
        covered = 0
        if change:
            for name, node in pins.items():
                if not paths[node]:
                    continue
                eligible = change
                for p, s in args.items():
                    if p != name:
                        eligible &= s.stable
                for a in paths[node]:
                    base = a.mask & eligible
                    if not base:
                        continue
                    for e, mask in [
                        (FALL, base & result.value),
                        (RISE, base & ~result.value),
                    ]:
                        if mask:
                            if mask & covered:
                                raise ValueError("ambiguous path")
                            covered |= mask
                            records.append(
                                PathRecord(
                                    mask, e, a.launch, a.hops + ((n, name, a.edge, e),)
                                )
                            )
        paths[src] = records
    return vals, paths


@lru_cache(None)
def reference(kind):
    # Independent byte arithmetic, using explicit enumeration once per function.
    fn = {
        "echo": lambda a, b: a,
        "xor": lambda a, b: a ^ b,
        "add": lambda a, b: a + b,
        "fir35": lambda a, b: 3 * a + 5 * b,
        "counter": lambda a, b: a + 1,
    }[kind]
    data = bytes(fn(i & 255, i >> 8) & 255 for i in range(65536))
    return [
        int.from_bytes(
            bytes(
                sum(((v >> j) & 1) << k for k, v in enumerate(data[i : i + 8]))
                for i in range(0, 65536, 8)
            ),
            "little",
        )
        for j in range(8)
    ]


def task(lane):
    if lane == 15:
        return "counter"
    if lane == 0:
        return "echo"
    if lane in (1, 14):
        return "xor"
    return "add" if lane < 8 else "fir35"


def score(t, record, capture):
    launch, edge, hops = record.launch, record.edge, record.hops
    first = hops[0][2] if hops else edge
    cells = t.arcs[launch, "CLK", first]
    wires = t.interconnect(capture, "D", edge)
    for n, p, start, end in hops:
        cells = plus(cells, t.arcs[n, p, end])
        wires = plus(wires, t.interconnect(n, p, start))
    launch_clk = t.clock(launch, RISE)
    capture_clk = t.clock(capture, RISE)
    skew = minus(capture_clk, launch_clk)
    setup = t.setup[capture, edge]
    total = minus(plus(cells, wires, setup, (UNCERTAINTY, UNCERTAINTY)), skew)
    if not 0 < total[0] <= total[1] < 10000:
        raise ValueError("bad period score " + str(total))
    return dict(
        period_ps=total,
        cell_ps=cells,
        wire_ps=wires,
        setup_ps=setup,
        capture_minus_launch_ps=skew,
        logic_stages=len(hops),
    )


def analyze(net, views, lane):
    cone = net.cone(lane)
    capture, sources, gates = cone
    key = task(lane)
    expected = reference(key)
    change_count = resolved = 0
    extrema = {c: [None, None] for c in views}
    for bit in range(1 if lane == 15 else 16):
        vals, paths = evaluate_cone(cone, bit)
        for j, reg in enumerate(capture):
            node = net.source(reg, "D")
            v = vals[node].value
            if v != expected[j]:
                raise ValueError(f"exhaustive output mismatch {lane}/{j}")
            scope = 1 << 6 if lane == 15 else FULL
            changed = (v ^ flip(v, bit)) & scope
            change_count += changed.bit_count()
            for r in paths[node]:
                m = r.mask & scope
                if not m:
                    continue
                if m & ~changed:
                    raise ValueError("path to unchanged output")
                resolved += m.bit_count()
                x = (m & -m).bit_length() - 1
                y = x ^ (1 << bit)
                for c, view in views.items():
                    times = score(view, r, reg)
                    for i in range(2):
                        rank = (times["period_ps"][i], -bit, -j, -x)
                        if extrema[c][i] is None or rank > extrema[c][i][0]:
                            extrema[c][i] = (
                                rank,
                                dict(
                                    **times,
                                    start=x,
                                    stop=y,
                                    bit=bit,
                                    output_bit=j,
                                    edge=("rise", "fall")[r.edge],
                                    launch=r.launch,
                                    capture=reg,
                                    hops=[list(h) for h in r.hops],
                                ),
                            )
    if not 0 < resolved <= change_count:
        raise ValueError(f"no single-transition witnesses for lane {lane}")
    return dict(
        task=key,
        directed_pairs=1 if lane == 15 else 16 * 65536,
        output_bit_changes=change_count,
        certified_changes=resolved,
        unresolved_changes=change_count - resolved,
        combinational_instances=len(gates),
        witnesses={c: [x[1] for x in pair] for c, pair in extrema.items()},
    )


def responses(a, b):
    return [a, a ^ b] + [(a + b) & 255] * 6 + [(3 * a + 5 * b) & 255] * 6 + [a ^ b]


def generate():
    verify()
    validate()
    net = Circuit(SHUTTLE / "submission" / (TOP + ".v"))
    views = {c: DelayTables(c, net) for c in SDF}
    lanes = {}
    stimuli = set()
    for lane in [15, *range(15)]:
        row = analyze(net, views, lane)
        lanes[str(lane)] = row
        if lane != 15:
            for group in row["witnesses"].values():
                for rec in group:
                    x, y = rec["start"], rec["stop"]
                    stimuli.add((x & 255, x >> 8, y & 255, y >> 8))
        print(
            lane,
            row["certified_changes"],
            row["unresolved_changes"],
            [row["witnesses"]["tt"][i]["period_ps"][i] for i in range(2)],
            flush=True,
        )
    return dict(
        domain="routed_sdf_single_transition",
        hardware=False,
        authorized_for_testing=False,
        sdf_sha256={k: v[1] for k, v in SDF.items()},
        netlist_sha256=FILES["submission/" + TOP + ".v"],
        protocol_sha256=hashlib.sha256(
            (HERE / "transition-protocol.md").read_bytes()
        ).hexdigest(),
        uncertainty_ps=UNCERTAINTY,
        lanes=lanes,
        stimuli=[
            {
                "inputs": [a, b, c, d],
                "primed": responses(a, b),
                "captured": responses(c, d),
            }
            for a, b, c, d in sorted(stimuli)
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    result = generate()
    content = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.write:
        OUT.write_text(content)
    elif OUT.read_text() != content:
        raise ValueError("witness drift")
    print("Distinct two-vector trials", len(result["stimuli"]))
