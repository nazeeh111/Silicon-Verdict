"""Independent bit-sliced check for the registered UP5K wrapper.

Only model the primitive vocabulary produced by the fixed fixture. Bit v of
each integer is the signal on operands (v & 255, v >> 8). The input and
output registers must form two full, disjoint banks on the same clock.
"""

import math
from functools import lru_cache
from hashlib import sha256

N = 65536
MASK = (1 << N) - 1


def need(ok, text):
    if not ok:
        raise ValueError(text)


def column(bit):
    run = 1 << bit
    return (MASK // ((1 << (run * 2)) - 1)) * (((1 << run) - 1) << run)


INPUTS = tuple(column(k) for k in range(16))


@lru_cache(None)
def oracle(x, y):
    # Construct the truth table independently of the generated program or graphs.
    table = bytes((x * (v & 255) + y * (v >> 8)) & 255 for v in range(N))
    cols = []
    for bit in range(8):
        buf = bytearray(N // 8)
        for i, name in enumerate(table):
            buf[i // 8] |= ((name >> bit) & 1) << (i % 8)
        cols.append(int.from_bytes(buf, "little"))
    return tuple(cols)


def lut4(init, pins):
    need(
        len(init) == 16 and set(init) <= {"0", "1"} and len(pins) == 4,
        "LUT truth table",
    )
    values = [MASK if b == "1" else 0 for b in reversed(init)]
    for mask in pins:
        values = [
            (lo & (MASK ^ mask)) | (hi & mask)
            for lo, hi in zip(values[::2], values[1::2], strict=True)
        ]
    return values[0]


def prove(top, x, y):
    ports = top["ports"]
    need(set(ports) == {"clk", "a", "b", "y"}, "FPGA ports")
    for name, port in ports.items():
        need(
            port["direction"] == ("output" if name == "y" else "input")
            and len(port["bits"]) == (1 if name == "clk" else 8),
            "port contract",
        )
    (clock,) = ports["clk"]["bits"]
    inputs = ports["a"]["bits"] + ports["b"]["bits"]
    outputs = ports["y"]["bits"]
    ports_used = inputs + outputs + [clock]
    need(
        len(set(ports_used)) == 25 and all(type(k) is int for k in ports_used),
        "aliased ports",
    )
    launches = {}
    captures = {}
    drivers = {}
    count = {"SB_CARRY": 0, "SB_LUT4": 0, "SB_DFF": 0}
    busy = set(inputs + [clock])
    for cell in top["cells"].values():
        tag = cell["type"]
        c = cell["connections"]
        if tag == "$scopeinfo" and not c:
            continue
        need(
            tag in count and all(len(b) == 1 for b in c.values()),
            "unsupported FPGA primitive",
        )
        count[tag] += 1
        pins = {p: v[0] for p, v in c.items()}
        if tag == "SB_DFF":
            need(set(c) == {"C", "Q", "D"} and pins["C"] == clock, "register clock")
            out = pins["Q"]
            if pins["D"] in inputs:
                need(out not in outputs and pins["D"] not in launches, "launch bank")
                launches[pins["D"]] = out
            else:
                need(out in outputs, "capture bank")
                captures[out] = pins["D"]
        elif tag == "SB_CARRY":
            need(set(c) == {"I0", "I1", "CI", "CO"}, "carry pins")
            out = pins.pop("CO")
            drivers[out] = (None, [pins[p] for p in ("I0", "I1", "CI")])
        else:
            need(set(c) == {"I0", "I1", "I2", "I3", "O"}, "LUT pins")
            out = pins.pop("O")
            drivers[out] = (
                cell["parameters"]["LUT_INIT"],
                [pins[f"I{i}"] for i in range(4)],
            )
        need(type(out) is int and out not in busy, "two drivers")
        busy.add(out)
    need(
        count["SB_DFF"] == 24
        and set(captures) == set(outputs)
        and set(launches) == set(inputs),
        "register coverage",
    )
    q = {launches[k]: v for k, v in zip(inputs, INPUTS, strict=True)}
    q.update({"0": 0, "1": MASK})
    pending = set()

    def bit(node):
        if node in q:
            return q[node]
        need(
            node in drivers and node not in pending, "cycle, extra state or unknown bit"
        )
        pending.add(node)
        init, args = drivers[node]
        signals = [bit(n) for n in args]
        if init is None:
            a, b, c = signals
            q[node] = (a & b) | ((a | b) & c)
        else:
            q[node] = lut4(init, signals)
        pending.remove(node)
        return q[node]

    actual = tuple(bit(captures[k]) for k in outputs)
    for node in drivers:
        bit(node)
    for k, (got, want) in enumerate(zip(actual, oracle(x, y), strict=True)):
        diff = got ^ want
        if diff:
            first = (diff & -diff).bit_length() - 1
            raise ValueError(
                f"wrong LUT network on bit {k} for inputs {first & 255}, {first >> 8}"
            )
    return {
        "counts": count,
        "all_inputs": N,
        "table": sha256(
            b"".join(z.to_bytes(N // 8, "little") for z in actual)
        ).hexdigest(),
    }


def routed(report):
    """Read only the synchronous path. Sum every delay term before rounding."""
    ((name, frequency),) = report["fmax"].items()
    edge = "posedge " + name
    (path,) = [
        d["path"] for d in report["critical_paths"] if d["from"] == d["to"] == edge
    ]
    need(
        path[0]["type"] == "clk-to-q" and path[-1]["type"] == "setup",
        "timing endpoints",
    )
    classes = {}
    for part in path:
        dt = part["delay"]
        need(math.isfinite(dt), "nonfinite segment")
        classes.setdefault(part["type"], []).append(dt)
    mhz = frequency["achieved"]
    ns = math.fsum(p["delay"] for p in path)
    need(
        frequency["constraint"] == 12
        and mhz > 0
        and ns > 0
        and abs(ns - 1000 / mhz) < 0.0001,
        "reported clock and path sum differ",
    )
    return {
        "ps": round(1e6 / mhz),
        "segments": len(path),
        "fs": {k: round(math.fsum(d) * 1e6) for k, d in classes.items()},
    }
