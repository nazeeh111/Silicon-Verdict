"""Parallel, transport-delay simulation of consecutive binary input transitions.

One Python integer bit represents one trajectory. All gates have delay
one tick. There is no capacitance, pulse filtering, cell delay or jitter.
"""

import json
from collections import Counter

from manufacturing.records import require

from . import blocks


def op(kind, args, mask):
    if kind == "$_NOT_":
        return (~args[0]) & mask
    if kind == "$_BUF_":
        return args[0]
    if kind == "$_MUX_":
        a, b, s = args
        return (a & ~s) | (b & s)
    a, b = args
    if kind == "$_AND_":
        return a & b
    if kind == "$_OR_":
        return a | b
    if kind == "$_XOR_":
        return a ^ b
    if kind == "$_XNOR_":
        return (~(a ^ b)) & mask
    if kind == "$_NAND_":
        return (~(a & b)) & mask
    if kind == "$_NOR_":
        return (~(a | b)) & mask
    if kind == "$_ANDNOT_":
        return a & ~b
    if kind == "$_ORNOT_":
        return mask & (a | ~b)
    raise ValueError("unsupported gate " + kind)


def gates(network, primary):
    cells = {}
    for obj in network["cells"].values():
        bits = obj["connections"]
        names = sorted(k for k in bits if k != "Y")
        require(
            names in (["A"], ["A", "B"], ["A", "B", "S"])
            and all(len(x) == 1 for x in bits.values()),
            "gate interface",
        )
        (y,) = bits["Y"]
        require(
            type(y) is int and y not in cells and y not in primary, "multiple drivers"
        )
        cells[y] = (obj["type"], tuple(bits[k][0] for k in names))
    order = []
    depth = dict.fromkeys((*primary, "0", "1"), 0)
    queue = set()

    def visit(key):
        if key in depth:
            return depth[key]
        require(key in cells and key not in queue, "loop or unknown input")
        queue.add(key)
        gate, src = cells[key]
        depth[key] = 1 + max(visit(a) for a in src)
        queue.remove(key)
        order.append((key, gate, src))
        return depth[key]

    for name in cells:
        visit(name)
    return order, depth


def packed(words, width):
    return [
        sum(((w >> bit) & 1) << j for j, w in enumerate(words)) for bit in range(width)
    ]


def simulate(net, n, operation):
    doc = json.loads(net)
    require(set(doc["modules"]) == {"top"}, "not flat")
    mod = doc["modules"]["top"]
    ports = mod["ports"]
    extra = blocks.spec(n, operation)
    pins = ["a", "b"] + ([extra] if extra else [])
    require(
        set(ports) == set(pins) | {"y"}
        and ports["y"]["direction"] == "output"
        and len(ports["y"]["bits"]) == n
        and all(
            ports[k]["direction"] == "input"
            and len(ports[k]["bits"]) == (1 if k == extra else n)
            for k in pins
        ),
        "operand interface",
    )
    primary = [bit for k in pins for bit in ports[k]["bits"]]
    require(len(primary) == len(set(primary)), "tied ports")
    outputs = ports["y"]["bits"]
    order, depth = gates(mod, primary)
    bound = max(depth[x] for x in outputs)
    words, answers = zip(
        *(
            tuple(int(word, 2) for word in r.split())
            for r in blocks.vectors(n, operation)
        ),
        strict=True,
    )
    tests = len(words) - 1
    mask = (1 << tests) - 1
    now = {"0": 0, "1": mask}
    now.update(zip(primary, packed(words[:-1], len(primary)), strict=True))
    for y, kind, sources in order:
        now[y] = op(kind, [now[u] for u in sources], mask)
    previous = [now[k] for k in outputs]
    require(previous == packed(answers[:-1], n), "incorrect stable input")
    now.update(zip(primary, packed(words[1:], len(primary)), strict=True))
    changes = []
    for _ in range(bound + 1):
        updated = {y: op(kind, [now[u] for u in src], mask) for y, kind, src in order}
        now.update(updated)
        result = [now[k] for k in outputs]
        changes.append(
            sum((x ^ y).bit_count() for x, y in zip(result, previous, strict=True))
        )
        previous = result
    require(
        previous == packed(answers[1:], n) and changes[-1] == 0,
        "final value or settling",
    )
    return {
        "ticks": max(j for j, v in enumerate(changes, 1) if v),
        "output_changes": changes,
        "transitions": tests,
        "depth": bound,
        "gates": dict(Counter(k for y, k, src in order)),
    }
