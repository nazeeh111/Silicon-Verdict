"""A deterministic transition frame and an independent scalar word oracle."""

from functools import lru_cache
from hashlib import sha256, shake_256

from benchmark.product.truth import MASK, N, columns, gate, scalar

from .program import need
from .rtl import width

DOMAIN = b"Silicon Verdict | sparse | v1"


@lru_cache(None)
def rows(p):
    """Low input first. First 64 rows repeat single-bit assignments in every bit."""
    n = 3 + p
    stream = shake_256(DOMAIN).digest(6 * (N - 64))
    directed = tuple(bytes(255 * ((k >> j) & 1) for j in range(n)) for k in range(64))
    return directed + tuple(stream[k : k + n] for k in range(0, len(stream), 6))


def total(p, mask, row):
    operands = []
    rest = iter(row)
    for j in range(3):
        value = next(rest)
        if j < p:
            value &= next(rest)
        operands.append(255 - value if (mask >> j) & 1 else value)
    return sum(operands)


@lru_cache(None)
def hex_file(p, mask):
    return "".join(
        f"{total(p, mask, row):03x}{row[::-1].hex()}\n" for row in rows(p)[:4096]
    )


@lru_cache(None)
def golden(p, mask, initial):
    words = rows(p)
    if initial:
        table = bytes(range(255, -1, -1))
        words = (v.translate(table) for v in words)
    return columns((total(p, mask, v) for v in words), 10)


@lru_cache(None)
def inputs(p):
    return columns((int.from_bytes(v, "little") for v in rows(p)), width(p))


def graph(top, p):
    ports = top["ports"]
    need(set(ports) == {"x", "y"}, "interface")
    for name, n, io in [("x", width(p), "input"), ("y", 10, "output")]:
        port = ports[name]
        need(
            len(port["bits"]) == n
            and port["direction"] == io
            and port.get("offset", 0) == port.get("upto", 0) == 0,
            "port orientation",
        )
    x, y = [ports[name]["bits"] for name in ("x", "y")]
    need(
        len(set(x + y)) == len(x + y) and all(type(k) is int for k in x + y),
        "port aliases",
    )
    depth = dict.fromkeys(x + ["0", "1"], 0)
    unbound = {}
    for cell in top["cells"].values():
        code = cell["type"]
        if code == "$scopeinfo" and not cell["connections"]:
            continue
        pins = scalar(cell)
        need(code.startswith("$_") and code.endswith("_") and "Y" in pins, "primitive")
        code = code[2:-1]
        out = pins.pop("Y")
        order = (
            ("A",)
            if code in ("BUF", "NOT")
            else ("A", "B", "S")
            if code == "MUX"
            else ("A", "B")
        )
        need(
            set(pins) == set(order)
            and type(out) is int
            and out not in depth
            and out not in unbound,
            "driver or pin set",
        )
        unbound[out] = (code, tuple(pins[k] for k in order))
    ordered = []
    while unbound:
        before = len(unbound)
        for out, (code, sources) in list(unbound.items()):
            if all(k in depth for k in sources):
                ordered.append((out, code, sources))
                depth[out] = 1 + max(depth[k] for k in sources)
                del unbound[out]
        need(len(unbound) < before, "cycle or missing driver")
    need(all(o in depth for o in y), "undefined output")
    return x, y, ordered, max(depth.values())


def transport(top, p, mask, *, reference=golden):
    """One unit per generic primitive, simultaneous inputs, full glitch propagation."""
    x, y, sequence, depth = graph(top, p)
    target = inputs(p)
    state = {"0": 0, "1": MASK, **dict(zip(x, (MASK ^ v for v in target), strict=True))}
    for k, op, sources in sequence:
        state[k] = gate(op, *(state[s] for s in sources))
    need(tuple(state[k] for k in y) == reference(p, mask, True), "initial truth")
    state.update(zip(x, target, strict=True))
    changes = []
    last = [0] * len(y)
    for tick in range(1, depth + 2):
        new = state.copy()
        for k, op, sources in sequence:
            new[k] = gate(op, *(state[s] for s in sources))
        flags = 0
        for i, k in enumerate(y):
            if new[k] != state[k]:
                last[i] = tick
                flags |= new[k] ^ state[k]
        changes.append(flags)
        if new == state:
            break
        state = new
    else:
        raise ValueError("no settling")
    need(tuple(state[k] for k in y) == reference(p, mask, False), "final truth")
    counts = {}
    covered = 0
    for tick in range(len(changes), 0, -1):
        bits = changes[tick - 1] & ~covered
        if bits:
            counts[str(tick)] = bits.bit_count()
        covered |= bits
    counts["0"] = N - covered.bit_count()
    need(
        sum(counts.values()) == N and max(map(int, counts)) == max(last) > 0,
        "transition histogram",
    )
    slow = changes[max(last) - 1]
    index = (slow & -slow).bit_length() - 1
    return {
        "ticks": max(last),
        "last_by_bit": last,
        "counts": counts,
        "index": index,
        "target": rows(p)[index].hex(),
        "depth": depth,
        "gates": len(sequence),
        "frame": sha256(b"".join(rows(p))).hexdigest(),
    }
