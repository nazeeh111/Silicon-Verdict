"""Audit the held path limits using physical netlist fan-in on the two test banks.

Reference periods are the original endpoint-wide bounds. This calculation
does not change the SDC or use a favorable polarity inside a retained endpoint.
"""

import re
from collections import Counter
from functools import cache, lru_cache

from asic.accumulator.paths import Network
from asic.fourway.logic import expected
from bench.fourway import catalog, wires
from bench.model import digest, require
from benchmark.assignment import study as original
from firmware import fourway, one_tile

MODES = catalog.LAYOUTS
CORNERS = original.VIEWS
CONTROL = tuple(range(48)) + tuple(range(112, 124))
X = (1 << 256) - 1
MISSING = set(range(8)) | set(range(40, 48)) | {120}
POLICIES = ("broadcast", "private")


def fixed(bit):
    """Per-input bit masks for possible zero and possible one over all 256 A."""
    return (0, X) if bit else (X, 0)


def primitive(operation, inputs):
    if operation in ("buf", "not"):
        require(len(inputs) == 1, "unary primitive")
        return inputs[0] if operation == "buf" else inputs[0][::-1]
    require(
        len(inputs) >= 2 and operation in ("and", "or", "xor", "nand", "nor", "xnor"),
        "logic primitive",
    )
    invert = operation in ("nand", "nor", "xnor")
    op = {"nand": "and", "nor": "or", "xnor": "xor"}.get(operation, operation)
    zero, one = inputs[0]
    for a, b in inputs[1:]:
        if op == "and":
            zero, one = zero | a, one & b
        elif op == "or":
            zero, one = zero & a, one | b
        else:
            zero, one = (zero & a) | (one & b), (zero & b) | (one & a)
    return (one, zero) if invert else (zero, one)


def gates(verilog, cell, output):
    # Consume only the active combinational primitives in this pinned
    # standard-cell library. Reject unknown grammar and unwritten outputs.
    body = verilog.split("module " + cell + " (")
    require(len(body) == 2, "missing or repeated cell")
    module = body[1].split("endmodule")[0]
    wire = "raw_" + output
    require(
        "// Function" in module
        and "// Timing" in module
        and re.search(r"buf\s*\(" + output + r",\s*" + wire + r"\);", module),
        "unexpected model",
    )
    section = module.split("// Function")[1].split("// Timing")[0].strip()
    rules = []
    for part in section.split(";"):
        part = part.strip()
        if not part or re.fullmatch(r"wire [\w,\s]+", part):
            continue
        match = re.fullmatch(r"(\w+)\s*\(([\w,\s]+)\)", part)
        require(match is not None, "cell grammar")
        names = tuple(v.strip() for v in match[2].split(","))
        rules.append((match[1], names[0], names[1:]))
    require(rules and rules[-1][1] == wire, "wrong primitive output")
    return rules


def cones(net, lib):
    """Return unpruned Q ancestry and a three-valued proof for omitted endpoints."""
    active = set()
    walked = {}
    control_cells = set()
    reg_by_bit = {v[0]: u for u, v in net.registers.items()}
    require(set(reg_by_bit) == set(range(124)), "register census")

    def fanin(signal):
        if signal in walked:
            return walked[signal]
        require(signal not in active, "feedback outside the cut")
        active.add(signal)
        src = net.source.get(signal)
        if src is None:
            require(
                signal in ("ena", "rst_n") or re.fullmatch(r"uio?_in\[[0-7]\]", signal),
                "unrecognized primary input " + signal,
            )
            origins = frozenset()
        elif net.out[src] == "Q":
            origins = frozenset([net.registers[src][0]])
        else:
            origins = frozenset().union(
                *(fanin(v) for k, v in net.pins[src].items() if k != net.out[src])
            )
        active.remove(signal)
        walked[signal] = origins
        return origins

    @cache
    def primitive_set(kind, pin):
        return gates(lib, kind, pin)

    @cache
    def evaluate(signal):
        src = net.source.get(signal)
        if src is None:
            if signal in ("ena", "rst_n"):
                return fixed(1)
            m = re.fullmatch(r"(ui|uio)_in\[([0-7])\]", signal)
            require(m, "primary signal")
            bit = int(m[2])
            if m[1] == "uio":
                return fixed(47 >> bit & 1)
            ones = sum(1 << a for a in range(256) if a >> bit & 1)
            return X ^ ones, ones
        if net.out[src] == "Q":
            return X, X
        control_cells.add(src)
        out = net.out[src]
        states = {k: evaluate(v) for k, v in net.pins[src].items() if k != out}
        for op, intermediate, refs in primitive_set(net.kind[src], out):
            require(intermediate not in states, "duplicate driver")
            states[intermediate] = primitive(op, [states[k] for k in refs])
        return states["raw_" + out]

    roots = {}
    signals = {i: net.pins[u]["D"] for i, u in reg_by_bit.items()}
    for i, wire in sorted(signals.items()):
        sources = fanin(wire)
        require(
            sources and all(j // 8 == i // 8 for j in sources),
            "cross-lane or missing ancestry",
        )
        roots[i] = tuple(sorted(sources))
    for i in MISSING:
        expected_value = fixed(1) if i == 120 else evaluate(f"ui_in[{i % 8}]")
        if 40 <= i < 48:
            expected_value = expected_value[::-1]
        a, b = evaluate(signals[i])
        require(
            a & b == 0 and a | b == X and (a, b) == expected_value,
            "uncovered held timing endpoint " + str(i),
        )
    return roots, len(control_cells)


def source(mode):
    library, chips, rtl = wires.roots(mode, False)
    net = chips["routed"]
    official = catalog.read()["layouts"][mode]
    require(
        digest(net) == official["netlist"] and digest(chips["source"]) == rtl,
        "wrong routed block",
    )
    graph = Network(net)
    data = original.original(
        original.ROOT / mode / (mode + ".json"), original.PINS[mode]
    )
    require(
        data["state"] == {k: v[0] for k, v in graph.registers.items()},
        "timing state map",
    )
    roots, checked = cones(graph, library["sg13cmos5l_stdcell.v"].decode())
    periods = {}
    for view, definition in data["answers"]["static"].items():
        held = definition["registers"]["held_max"]
        require(
            set(range(124)) - set(map(int, held)) == MISSING, "different held endpoints"
        )
        periods[view] = {}
        for dst in CONTROL:
            if dst in MISSING:
                continue
            entry = held[str(dst)]
            require(
                entry["start"] in roots[dst]
                and type(entry["fs"]) is int
                and entry["fs"] > 0,
                "wrong held path",
            )
            periods[view][dst] = entry["fs"]
        require(
            max(periods[view].values()) == definition["ceiling_fs"],
            "different static control",
        )
    require(set(periods) == set(CORNERS), "incomplete corners")
    return {
        "netlist": digest(net),
        "rtl": rtl,
        "timing": original.PINS[mode],
        "control_sources": {str(i): list(roots[i]) for i in CONTROL},
        "all_destinations": len(roots),
        "no_held_path": sorted(MISSING),
        "proven_with_unknown_registers": len(MISSING),
        "omission_proof_gates": checked,
        "period_fs": {
            view: {str(k): v for k, v in times.items()}
            for view, times in periods.items()
        },
    }


def packet(mode, policy, a, b):
    require(policy in POLICIES, "unknown policy")
    return (
        fourway.packet(mode, 0, a, b, 2, 15, 3, 1)
        if policy == "private"
        else fourway.packet(mode, 0, a, b)
    )


@lru_cache(maxsize=8192)
def state(mode, policy, a, b):
    request = packet(mode, policy, a, b)
    actual = one_tile.states(mode, request)
    actions = (
        [(31, b)]
        + ([(19, 1)] if policy == "private" else [])
        + [(48, a), (47, a), (47, a)]
    )
    require(fourway.commands(mode, request) == actions, "private address or burst")
    independent = []
    for n in range(4):
        result = [
            expected(mode, k, a, 1 if policy == "private" and k == 3 else b, n, 15)
            for k in range(15)
        ] + [160 + (1 << n) - 1]
        require(result == actual[n], "firmware disagrees with arithmetic")
        if policy == "private":
            require(result[3] == (1, 0, 128, 192)[n], "wrong monitor sequence")
        independent.append(bytes(result))
    return tuple(independent)


def change(x, y):
    val = int.from_bytes(x, "little") ^ int.from_bytes(y, "little")
    require(val.bit_length() <= 124, "status encoding")
    return {j for j in range(124) if val >> j & 1}


def project(series, states):
    """Q launch changes at edge one, and D must present the second response."""
    launch = change(states[0], states[1])
    need = change(states[1], states[2]).intersection(CONTROL)
    active = {
        int(i)
        for i, drivers in series["control_sources"].items()
        if launch.intersection(drivers)
    }
    keep = active - MISSING
    require(need <= keep and keep, "unexplained control transition")
    worst = {}
    for view in CORNERS:
        delays = series["period_fs"][view]
        winner = max(sorted(keep), key=lambda i: delays[str(i)])
        worst[view] = (delays[str(winner)], winner)
    return keep, worst


def table():
    designs = {m: source(m) for m in MODES}
    limits = {policy: {} for policy in POLICIES}
    census = Counter()
    details = []
    for key, p in sorted(catalog.read()["vectors"].items()):
        if p["group"] != "shared":
            continue
        a, b = p["a"], p["b"]
        for policy in POLICIES:
            limits[policy][key] = {}
        for m in MODES:
            before = state(m, "broadcast", a, b)
            after = state(m, "private", a, b)
            require(
                all(
                    u[:3] + u[4:] == v[:3] + v[4:]
                    for u, v in zip(before, after, strict=True)
                ),
                "private write changed another lane",
            )
            for policy, commands in zip(POLICIES, (before, after), strict=True):
                retained, leader = project(designs[m], commands)
                for view, (period, i) in leader.items():
                    limits[policy][key][m, view] = period
                    census[f"{policy}/{m}/{view}/{i}"] += 1
                details.append(
                    [
                        key,
                        policy,
                        m,
                        sum(1 << j for j in retained),
                        *(leader[v][0] for v in CORNERS),
                    ]
                )
    require(len(details) == 818 * 4, "missing shared probes")
    return designs, limits, dict(census), details
