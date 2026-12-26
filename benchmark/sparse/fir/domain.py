"""All binary words through a pure AND/inverter graph with a two-edge shell.

Node zero denotes constant false. A literal is twice its node number, XOR 1
for negation. None denotes an arbitrary bit. The three-valued reduction is
conservative and rejects any output that retains an unknown dependency.
"""

from functools import lru_cache
from hashlib import sha256

from ..program import canonical, exact, need

INPUTS = 24
OUTPUTS = 10
WORDS = 1 << INPUTS
CHUNK = 1 << 16
MASK = (1 << CHUNK) - 1
WIRE = {"$_AND_": "YAB", "$_NOT_": "YA", "$_DFF_P_": "QDC"}


def scalar(coeff, word):
    """Conventional signed dot product with a fixed nonnegative output bias."""
    return sum(w * ((word >> (6 * i)) & 63) for i, w in enumerate(coeff)) - 63 * sum(
        min(0, w) for w in coeff
    )


def export(top, sequential):
    """Retain the complete logical wiring, dropping source paths and cell names."""
    ports = top["ports"]
    dims = {"x": 24, "y": 10}
    if sequential:
        dims.update(clk=1, rstn=1)
    need(set(ports) == set(dims), "unexpected ports")
    pins = {}
    for name, n in dims.items():
        p = ports[name]
        need(
            p["direction"] == ("output" if name == "y" else "input")
            and p.get("offset", 0) == p.get("upto", 0) == 0
            and len(p["bits"]) == n,
            "port direction or range",
        )
        pins[name] = p["bits"]
    logic = []
    for cell in top["cells"].values():
        code = cell["type"]
        c = cell["connections"]
        if code == "$scopeinfo" and not c:
            continue
        need(code in WIRE, "unsupported cell " + code)
        order = WIRE[code]
        need(set(c) == set(order) and all(len(v) == 1 for v in c.values()), "pins")
        logic.append([code, *(c[k][0] for k in order)])
    return {"ports": pins, "cells": sorted(logic, key=lambda r: r[1])}


def validate(view, sequential):
    """Refuse additional state, non-primary clocks and partial or ambiguous graphs."""
    p = view["ports"]
    need(
        set(p) == ({"x", "y", "clk", "rstn"} if sequential else {"x", "y"}), "port set"
    )
    ids = [i for v in p.values() for i in v]
    need(
        len(set(ids)) == len(ids)
        and all(type(i) is int and i >= 2 for i in ids)
        and len(p["x"]) == 24
        and len(p["y"]) == 10
        and (not sequential or len(p["clk"]) == len(p["rstn"]) == 1),
        "port aliases",
    )
    starts = set(ids) - set(p["y"])
    drivers = starts.copy()
    comb = {}
    registers = {}
    for op, k, *args in view["cells"]:
        need(
            op in WIRE
            and len(args) + 1 == len(WIRE[op])
            and type(k) is int
            and k >= 2
            and k not in drivers,
            "bad driver",
        )
        need(
            all((type(x) is int and x >= 2) or x in ("0", "1") for x in args),
            "unknown pin",
        )
        drivers.add(k)
        if op == "$_DFF_P_":
            need(sequential and args[1] == p["clk"][0], "unexpected clock")
            registers[k] = args[0]
        else:
            need(not sequential or p["clk"][0] not in args, "clock in logic")
            comb[k] = args
    need(len(registers) == (34 if sequential else 0), "register census")
    need(
        set(p["y"]) <= drivers and set(registers.values()) <= drivers,
        "missing state or output",
    )
    defined = starts | set(registers) | {"0", "1"}
    sequence = []
    while comb:
        before = len(comb)
        for k, args in list(comb.items()):
            if all(x in defined for x in args):
                sequence.append((k, *args))
                defined.add(k)
                del comb[k]
        need(len(comb) < before, "missing logic or cycle")
    return sequence, registers


def unroll(view, sequential):
    """Only edge one's input is concrete. Leave all other words and initial state free."""
    p = view["ports"]
    ops, regs = validate(view, sequential)
    nodes = {}

    def product(a, b):
        if a == 0 or b == 0:
            return 0
        if a is None or b is None:
            return None
        if a == 1 or a == b:
            return b
        if b == 1:
            return a
        if a == (b ^ 1):
            return 0
        key = (a, b) if a < b else (b, a)
        return nodes.setdefault(key, 2 * (INPUTS + 1 + len(nodes)))

    q = dict.fromkeys(regs)
    for step in range(3 if sequential else 1):
        wires = {"0": 0, "1": 1, **q}
        if sequential:
            wires[p["rstn"][0]] = 1
            wires[p["clk"][0]] = None
        for i, k in enumerate(p["x"], 1):
            wires[k] = 2 * i if step == 0 else None
        for op in ops:
            k, a = op[:2]
            v = wires[a]
            wires[k] = (
                product(v, wires[op[2]])
                if len(op) == 3
                else None
                if v is None
                else v ^ 1
            )
        q = {k: wires[d] for k, d in regs.items()}
    out = [wires[k] for k in p["y"]]
    need(None not in out, "unresolved state or input dependence")
    return list(nodes), out


def pins():
    """One less-significant input changes every bit, the next every two bits."""
    low = [0, MASK]
    for i in range(16):
        t = 1 << i
        x = MASK // ((1 << (2 * t)) - 1) * (((1 << t) - 1) << t)
        low.extend((x, MASK ^ x))
    return low


LOW = pins()


def offset(bits, value):
    """Add one nonnegative constant to 4096 scalar two-sample partial sums at once."""
    carry = 0
    full = (1 << 4096) - 1
    out = []
    for i, x in enumerate(bits):
        one = value >> i & 1
        out.append((x ^ carry ^ (full if one else 0)).to_bytes(512, "little"))
        carry = (x | carry) if one else (x & carry)
    need(value < 1024 and carry == 0, "ten-bit overflow")
    return out


@lru_cache(1)
def reference(coeff):
    """Independent two-sample lookups cover 4096 x 4096 possible input pairs."""
    need(
        len(coeff) == 4
        and all(type(c) is int and c for c in coeff)
        and 512 <= sum(map(abs, coeff)) * 63 <= 1023,
        "coefficient range",
    )
    low = [scalar(coeff[:2], j) for j in range(4096)]
    high = [scalar(coeff[2:], j) for j in range(4096)]
    need(
        min(low) == min(high) == 0
        and max(low) + max(high) == 63 * sum(map(abs, coeff)),
        "partial sums",
    )
    cols = [sum(((x >> b) & 1) << j for j, x in enumerate(low)) for b in range(10)]
    rows = {value: offset(cols, value) for value in set(high)}
    digest = sha256()
    table = []
    for start in range(0, len(high), 16):
        stripe = []
        for bit in range(10):
            data = b"".join(rows[k][bit] for k in high[start : start + 16])
            digest.update(data)
            stripe.append(int.from_bytes(data, "little"))
        table.append(tuple(stripe))
    need(len(table) * CHUNK == WORDS, "incomplete domain")
    return tuple(table), digest.hexdigest()


def evaluate(nodes, out, chunk):
    need(exact(chunk, 256), "chunk")
    values = LOW.copy()
    for i in range(8):
        x = MASK if (chunk >> i) & 1 else 0
        values.extend((x, MASK ^ x))
    for a, b in nodes:
        x = values[a] & values[b]
        values.append(x)
        values.append(x ^ MASK)
    return tuple(values[k] for k in out)


def check(view, sequential, coeff):
    nodes, out = unroll(view, sequential)
    expected, truth = reference(coeff)
    for chunk, row in enumerate(expected):
        actual = evaluate(nodes, out, chunk)
        for bit, (obs, ref) in enumerate(zip(actual, row, strict=True)):
            wrong = obs ^ ref
            if wrong:
                word = chunk * CHUNK + (wrong & -wrong).bit_length() - 1
                raise ValueError(
                    f"wrong bit {bit} at x={word:06x}, expected {scalar(coeff, word)}"
                )
    return {
        "words": WORDS,
        "truth": truth,
        "graph": sha256(canonical(view)).hexdigest(),
        "edges": 2 if sequential else 0,
        "and_nodes": len(nodes),
    }
