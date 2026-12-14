"""All-input equivalence plus a fixed, simultaneous transport stimulus.

Column bit k represents the vector a = k mod 256, b = k // 256.
Every transition starts fully settled. All primaries change together at tick
zero. Every primitive reads the previous tick including data that glitches.
"""

import json
from collections import Counter
from functools import lru_cache
from statistics import median

from benchmark.unmapped.primitives import INPUTS, MASK, N, lut4, routed

from .sources import need, sha


def product(k):
    return (k & 255) * (k >> 8)


def columns(words, n=16):
    out = [bytearray(N // 8) for _ in range(n)]
    for k, v in enumerate(words):
        for i in range(n):
            out[i][k // 8] |= ((v >> i) & 1) << (k % 8)
    return tuple(int.from_bytes(c, "little") for c in out)


@lru_cache(None)
def golden(inverted=False):
    return columns([product(k ^ 65535 if inverted else k) for k in range(N)])


def compare(values, inverted=False):
    expected = golden(inverted)
    for bit, (seen, ref) in enumerate(zip(values, expected, strict=True)):
        wrong = seen ^ ref
        if wrong:
            word = (wrong & -wrong).bit_length() - 1
            if inverted:
                word ^= 65535
            raise ValueError(f"wrong product at {word & 255} * {word >> 8} bit {bit}")
    return sha(b"".join(x.to_bytes(N // 8, "little") for x in values))


def interface(top, fpga):
    ports = top["ports"]
    dims = {"a": 8, "b": 8, "y": 16}
    if fpga:
        dims["clk"] = 1
    need(set(ports) == set(dims), "ports")
    buses = {}
    for k, w in dims.items():
        b = ports[k]
        need(
            len(b["bits"]) == w
            and b["direction"] == ("output" if k == "y" else "input")
            and b.get("offset", 0) == b.get("upto", 0) == 0,
            "direction or width",
        )
        buses[k] = b["bits"]
    pins = [v for z in buses.values() for v in z]
    need(
        len(set(pins)) == len(pins) and all(type(k) is int for k in pins),
        "aliased port",
    )
    return buses


def scalar(cell):
    pins = cell["connections"]
    need(
        all(
            len(v) == 1 and (type(v[0]) is int or v[0] in ("0", "1"))
            for v in pins.values()
        ),
        "scalar pin",
    )
    return {p: q[0] for p, q in pins.items()}


def graph(top):
    b = interface(top, False)
    leaves = b["a"] + b["b"]
    depth = dict.fromkeys(leaves + ["0", "1"], 0)
    forms = {"0": "0", "1": "1", **{k: f"input_{i}" for i, k in enumerate(leaves)}}
    defined = set(depth)
    todo = []
    for cell in top["cells"].values():
        typ = cell["type"]
        if typ == "$scopeinfo" and not cell["connections"]:
            continue
        p = scalar(cell)
        need(
            typ.startswith("$_") and typ.endswith("_") and "Y" in p, "generic primitive"
        )
        code = typ[2:-1]
        y = p.pop("Y")
        args = (
            ("A",)
            if code in ("NOT", "BUF")
            else ("A", "B", "S")
            if code == "MUX"
            else ("A", "B")
        )
        need(
            set(args) == set(p) and type(y) is int and y not in defined,
            "scalar port or duplicate driver",
        )
        defined.add(y)
        todo.append((y, code, tuple(p[k] for k in args)))
    seq = []
    while todo:
        rest = []
        for y, t, src in todo:
            if not all(a in depth for a in src):
                rest.append((y, t, src))
                continue
            seq.append((y, t, src))
            depth[y] = max(depth[k] for k in src) + 1
            names = [forms[k] for k in src]
            if t in ("AND", "OR", "XOR", "NAND", "NOR", "XNOR"):
                names.sort()
            forms[y] = sha("|".join([t, *names]).encode())
        need(len(rest) < len(todo), "cycle or missing wire")
        todo = rest
    return (
        leaves,
        b["y"],
        seq,
        max(depth.values()),
        sha("|".join(forms[k] for k in b["y"]).encode()),
    )


def gate(t, a, b=0, s=0):
    if t == "AND":
        return a & b
    if t == "XOR":
        return a ^ b
    if t == "OR":
        return a | b
    if t == "NOT":
        return MASK ^ a
    if t == "MUX":
        return (a & ~s) | (b & s)
    if t == "NAND":
        return MASK ^ (a & b)
    if t == "NOR":
        return MASK ^ (a | b)
    if t == "XNOR":
        return MASK ^ (a ^ b)
    if t == "ANDNOT":
        return a & ~b
    if t == "ORNOT":
        return a | (b ^ MASK)
    if t == "BUF":
        return a
    raise ValueError("unsupported gate " + t)


def transport(top):
    leaves, out, seq, maxdepth, ident = graph(top)
    q = {
        "0": 0,
        "1": MASK,
        **{k: MASK ^ v for k, v in zip(leaves, INPUTS, strict=True)},
    }
    for y, t, src in seq:
        q[y] = gate(t, *(q[k] for k in src))
    compare(tuple(q[k] for k in out), True)
    q.update(zip(leaves, INPUTS, strict=True))
    hits = []
    last_by_bit = [0] * 16
    for n in range(1, maxdepth + 2):
        new = q.copy()
        for y, t, src in seq:
            new[y] = gate(t, *(q[k] for k in src))
        changed = 0
        for i, k in enumerate(out):
            if q[k] != new[k]:
                last_by_bit[i] = n
                changed |= q[k] ^ new[k]
        hits.append(changed)
        if new == q:
            break
        q = new
    else:
        raise ValueError("did not settle")
    table = compare(tuple(q[k] for k in out))
    touched = 0
    counts = {}
    witness = None
    for t in reversed(range(len(hits))):
        finals = hits[t] & ~touched
        if finals:
            counts[str(t + 1)] = finals.bit_count()
            if witness is None:
                witness = (finals & -finals).bit_length() - 1
        touched |= hits[t]
    counts["0"] = N - touched.bit_count()
    need(
        sum(counts.values()) == N
        and witness is not None
        and max(last_by_bit) == max(map(int, counts)),
        "last change",
    )
    return {
        "ticks": max(last_by_bit),
        "by_bit": last_by_bit,
        "transitions": N,
        "gates": len(seq),
        "depth": maxdepth,
        "fingerprint": ident,
        "table": table,
        "last_changes": counts,
        "witness": [witness ^ 65535, witness],
    }


def fpga(top):
    bus = interface(top, True)
    leaves = bus["a"] + bus["b"]
    captures = {}
    launches = {}
    nodes = {}
    clock = bus["clk"][0]
    driven = set(leaves + [clock])
    tally = Counter()
    for cell in top["cells"].values():
        t = cell["type"]
        pins = scalar(cell)
        if t == "$scopeinfo" and not pins:
            continue
        if t == "SB_DFF":
            need(set(pins) == {"C", "D", "Q"} and pins["C"] == clock, "clock")
            y, d = pins["Q"], pins["D"]
            if d in leaves:
                need(d not in launches and y not in bus["y"], "launch")
                launches[d] = y
            else:
                need(y in bus["y"], "capture")
                captures[y] = d
        elif t == "SB_CARRY":
            y = pins.pop("CO")
            need(set(pins) == {"I0", "I1", "CI"}, "carry pins")
            nodes[y] = (None, (pins["I0"], pins["I1"], pins["CI"]))
        elif t == "SB_LUT4":
            y = pins.pop("O")
            need(set(pins) == {"I0", "I1", "I2", "I3"}, "lut pins")
            nodes[y] = (
                cell["parameters"]["LUT_INIT"],
                tuple(pins[f"I{i}"] for i in range(4)),
            )
        else:
            raise ValueError("unregistered FPGA primitive " + t)
        need(type(y) is int and y not in driven, "driver")
        driven.add(y)
        tally[t] += 1
    need(
        len(launches) == len(captures) == 16 and tally["SB_DFF"] == 32, "register banks"
    )
    q = {
        "0": 0,
        "1": MASK,
        **{launches[k]: v for k, v in zip(leaves, INPUTS, strict=True)},
    }

    def bit(k):
        if k in q:
            return q[k]
        need(k in nodes, "floating wire, hidden state or loop")
        init, src = nodes.pop(k)
        values = [bit(i) for i in src]
        if init is None:
            a, b, c = values
            q[k] = (a & b) | (a & c) | (b & c)
        else:
            q[k] = lut4(init, values)
        return q[k]

    result = tuple(bit(captures[k]) for k in bus["y"])
    for k in list(nodes):
        bit(k)
    return {"counts": dict(tally), "table": compare(result), "all_inputs": N}


def logic(files):
    generic = json.loads(files["simple.json"])["modules"]["dut"]
    ice = json.loads(files["ice.json"])["modules"]["wrapper"]
    test = transport(generic)
    check = fpga(ice)
    need(test["table"] == check["table"], "truth table")
    traces = {str(i): routed(json.loads(files[f"route-{i}.json"])) for i in (1, 2, 3)}
    return {
        "generic": test,
        "ice": check,
        "seeds": traces,
        "ice_sha256": sha(files["ice.json"].encode()),
        "route_ps": median(p["ps"] for p in traces.values()),
    }
