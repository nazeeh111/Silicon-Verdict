"""Bit-sliced independent reader for every released cover and its input AIG.

All bit k values share inputs (a=k%256,b=k//256). Parse only the scalar
equation grammar issued here. Never execute the equations as Python.
"""

import ast
import operator
import re
from functools import lru_cache

from benchmark.unmapped.primitives import INPUTS, MASK, N, oracle

from .fixed import HEAD, check, sha

PINS = {
    f"{name}[{j}]": INPUTS[k * 8 + j] for k, name in enumerate("ab") for j in range(8)
}
OUT = [f"y[{j}]" for j in range(8)]


def compare(x, y, values):
    expected = oracle(x, y)
    for j, (u, v) in enumerate(zip(values, expected, strict=True)):
        diff = u ^ v
        if diff:
            k = (diff & -diff).bit_length() - 1
            raise ValueError(
                f"wrong bit {j} at a={k % 256}, b={k // 256}, x={x}, y={y}"
            )
    return sha(b"".join(v.to_bytes(N // 8, "little") for v in values))


def graph(x, y, aag):
    lines = aag.split("\nc\n", 1)[0].splitlines()
    tag, n, ni, nl, no, ng = lines[0].split()
    n, ng = int(n), int(ng)
    check(
        (tag, ni, nl, no) == ("aag", "16", "0", "8")
        and n == ng + 16
        and 0 < ng < 10000,
        "compact AIG",
    )
    check(len(lines) == 1 + 16 + 8 + ng + 24, "AIG dimensions")
    symbols = dict(s.split() for s in lines[25 + ng :])
    incoming = {int(lines[1 + i]): symbols[f"i{i}"] for i in range(16)}
    outputs = {symbols[f"o{i}"]: int(lines[17 + i]) for i in range(8)}
    check(
        set(incoming) == set(range(2, 34, 2))
        and set(incoming.values()) == PINS.keys()
        and set(outputs) == set(OUT),
        "AIG ports",
    )
    tables = {i: PINS[name] for i, name in incoming.items()}
    tables[0] = 0

    def get(i):
        check(i >= 0 and i & ~1 in tables, "AIG undefined pin")
        return tables[i & ~1] ^ (MASK if i & 1 else 0)

    for i, s in enumerate(lines[25 : 25 + ng], 17):
        pin, u, v = map(int, s.split())
        check(pin == i * 2, "AIG gate order")
        tables[pin] = get(u) & get(v)
    return compare(x, y, [get(outputs[k]) for k in OUT])


def equations(x, y, rtl):
    check(
        rtl.startswith(HEAD) and rtl.endswith("endmodule\n"), "bound equation interface"
    )
    binds = {}
    declared = set()
    for s in rtl[len(HEAD) : -len("endmodule\n")].splitlines():
        wire = re.fullmatch(r"wire (tr_\d+);", s)
        if wire:
            check(wire[1] not in declared, "duplicate wire")
            declared.add(wire[1])
            continue
        group = re.fullmatch(
            r"assign (tr_\d+|y\[[0-7]\]) = ([a-z_0-9\[\]~ ()&^|']+);", s
        )
        check(group and group[1] not in binds, "equation or driver")
        expr = group[2].replace("1'b0", "0").replace("1'b1", "1")
        expr = re.sub(r"([ab])\[([0-7])\]", r"\1\2", expr)
        binds[group[1]] = ast.parse(expr, mode="eval").body
    check(set(binds) == declared | set(OUT), "pins and drivers")
    pins = {s[0] + s[2]: v for s, v in PINS.items()}
    ops = {ast.BitAnd: operator.and_, ast.BitOr: operator.or_, ast.BitXor: operator.xor}
    active = set()
    seen = set()

    @lru_cache(None)
    def signal(key):
        if key in pins:
            return pins[key], 0
        check(key not in active and key in binds, "missing or circular wire")
        active.add(key)
        seen.add(key)
        value, level = solve(binds[key])
        active.remove(key)
        return value, level + int(key in declared)

    def solve(node):
        if isinstance(node, ast.Name):
            return signal(node.id)
        if (
            isinstance(node, ast.Constant)
            and type(node.value) is int
            and node.value in (0, 1)
        ):
            return MASK * node.value, 0
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
            v, d = solve(node.operand)
            return MASK ^ v, d
        check(
            isinstance(node, ast.BinOp) and type(node.op) in ops,
            "unknown cell function",
        )
        a, da = solve(node.left)
        b, db = solve(node.right)
        return ops[type(node.op)](a, b), max(da, db)

    values, depths = zip(*(signal(k) for k in OUT), strict=True)
    check(seen == set(binds), "dead pin")
    return compare(x, y, values), len(declared), max(depths)
