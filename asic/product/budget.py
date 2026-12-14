"""Reconcile each data arc with its gates, SDF entries and timing budget."""

from asic.accumulator.paths import Delays
from asic.deployment import witness
from benchmark.product.sources import need
from characterization.paired.search import UNCERTAINTY, minus, plus

from . import integrated

as_fs = witness.as_fs


def sdf_score(t, launch, capture, hops, edge):
    # Capture period includes the first clock tree and subtracts the second.
    first = hops[0][2] if hops else edge
    launch_clk = t.clock(launch, 0)
    capture_clk = t.clock(capture, 0)
    clk_q = t.arcs[launch, "CLK", first]
    gates = (0, 0)
    wires = t.interconnect(capture, "D", edge)
    for cell, p, start, end in hops:
        gates = plus(gates, t.arcs[cell, p, end])
        wires = plus(wires, t.interconnect(cell, p, start))
    setup = t.setup[capture, edge]
    skew = minus(capture_clk, launch_clk)
    need(UNCERTAINTY == 250, "clock margin")
    total = minus(plus(clk_q, gates, wires, setup, (UNCERTAINTY, UNCERTAINTY)), skew)
    need(0 < total[0] <= total[1] < 20000, "unusable SDF envelope")
    return {
        "period_ps": total,
        "clock_to_q_ps": clk_q,
        "combinational_ps": gates,
        "wire_ps": wires,
        "setup_ps": setup,
        "capture_minus_launch_ps": skew,
        "logic_stages": len(hops),
    }


def tables(circuit, reference):
    return {k: Delays(circuit.io, b) for k, b in reference[4].items()}


def data_chain(c, row, period, table, require_product=True):
    net = c.io
    source = row["startpoint"].removesuffix("/Q")
    target = row["endpoint"].removesuffix("/D")
    start, end = (net.registers[k][0] for k in (source, target))
    route = row["source_path"]
    need(
        len(route) % 2 == 0
        and route[0]["pin"] == source + "/Q"
        and route[-1]["pin"] == target + "/D"
        and row["type"] == "check"
        and row["path_type"] == "max"
        and row["source_clock_edge"] == row["target_clock_edge"] == "rise"
        and row["source_clock"] == row["target_clock"] == "clk",
        "launch and capture",
    )
    if require_product:
        need(start // 16 == end // 16 and end < 96, "wrong product path")
    terms = witness.budget(net, row, period)
    arc_keys = []
    wires = []
    conditions = {}
    driver = source
    for i, (a, b) in enumerate(zip(route[::2], route[1::2], strict=True)):
        x, o = a["pin"].split("/")
        y, p = b["pin"].split("/")
        w = net.pins[x][o]
        need(
            x == driver == a["instance"]
            and o == net.out[x]
            and y == b["instance"]
            and p != net.out[y]
            and net.kind[x] == a["cell"]
            and net.kind[y] == b["cell"]
            and w == net.pins[y][p] == a["net"] == b["net"]
            and a["sv_transition"] == b["sv_transition"],
            "discontinuous timing chain",
        )
        edge = witness.EDGE[a["sv_transition"]]
        wires.append([w, edge, a["pin"], b["pin"]])
        if 2 * i + 2 < len(route):
            need(y not in net.registers, "flop inside data arc")
            next_edge = witness.EDGE[route[2 * i + 2]["sv_transition"]]
            arc_keys.append((y, p, edge, next_edge))
            for k, u in net.pins[y].items():
                if k not in (net.out[y], p):
                    conditions[y + "/" + k] = u
        driver = y
    estimate = sdf_score(table, source, target, arc_keys, wires[-1][1])
    lower, upper = [v * 1000 for v in estimate["period_ps"]]
    corrected = period - terms["terms_fs"]["remove_pessimism"]
    estimate.update(
        distance_fs=max(0, lower - period, period - upper),
        distance_without_crpr_fs=max(0, lower - corrected, corrected - upper),
    )
    signature = {
        "bank": end // 16,
        "bit": end % 16,
        "launch": start % 16,
        "path": wires,
        "side": conditions,
        "launch_q": row["startpoint"],
        "capture_d": row["endpoint"],
    }
    return {
        "condition": signature,
        "period_fs": period,
        "sdf": estimate,
        **terms,
        "components": components(c, route, terms["terms_fs"]["data"])
        if require_product
        else None,
    }


def components(c, route, expected):
    split = {
        "product": {"gate_fs": 0, "wire_fs": 0},
        "interface": {"gate_fs": 0, "wire_fs": 0},
    }
    phase = "product"
    first = None
    mixed = []
    for i in range(1, len(route), 2):
        p = route[i]
        n = p["instance"]
        driver = route[i - 1]["arrival"]
        wire = as_fs(p["arrival"]) - as_fs(driver)
        gate = 0
        if i + 1 < len(route):
            gate = as_fs(route[i + 1]["arrival"]) - as_fs(p["arrival"])
            if integrated.purpose(c.reach[c.outputs[n]]) != "data":
                if first is None:
                    first = {
                        "gate": n,
                        "cell": p["cell"],
                        "pin": p["pin"],
                        "driver": route[i - 1]["net"],
                    }
                phase = "interface"
                mixed.append(n)
            else:
                need(phase == "product", "nonmonotone support")
        split[phase]["wire_fs"] += wire
        split[phase]["gate_fs"] += gate
    total = sum(sum(v.values()) for v in split.values())
    need(first and total == expected, "incomplete compositional delay")
    dedicated = (
        first["cell"].startswith(("sg13cmos5l_xor2_", "sg13cmos5l_xnor2_"))
        and integrated.purpose(c.reach[c.outputs[first["gate"]]]) == "data+mask"
    )
    return {
        **split,
        "first_mixed": first,
        "mixed_chain": mixed,
        "separate_xor": dedicated,
    }
