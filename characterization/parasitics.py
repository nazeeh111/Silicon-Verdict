"""Ground-capacitance RC estimate for the experimental M2/M3/M4 layout.

Response units are ns, resistances ohms, capacitances pF. The first moment
solves G*t=C for a source step. Driver loading is accounted separately in
the cell delay. This is not corner-qualified process extraction.
"""

import argparse
from collections import defaultdict, Counter
import csv
from pathlib import Path
from math import isfinite
import json
import re

from artwork import trees, consecutive, xyz, load, X, PLANE
from access import DY
from layout import PITCH, CHIP, physical_net
from library import CMOS, LIB, ROOT, verify
from macro import standard_cells, inventory, boundary, extra_load
from timing import REG, CLOCK_SLEW, view, design, evaluate
from chip import mapping

WIDTH = {2: 0.24, 3: 0.21, 4: 0.24}
STEP = {2: DY, 3: PITCH, 4: DY}
EXT = {2: 0.600, 3: 0.690, 4: 0.600}


def constants():
    raw = (CMOS / "lef/sg13cmos5l_tech.lef").read_text()
    # A commented alternative precedes the active Via3 resistance.
    raw = re.sub(r"#[^\n]*", "", raw)
    result = {}
    for k in WIDTH:
        text = raw.split(f"\nLAYER Metal{k}\n")[1].split(f"END Metal{k}")[0]

        def number(key, s=text):
            found = re.findall(r"^\s*" + key + r"\s+([^\s;]+)\s*;", s, re.M)
            if len(found) != 1:
                raise ValueError("ambiguous technology value " + key)
            return float(found[0])

        result[k] = (
            number("RESISTANCE RPERSQ"),
            number("CAPACITANCE  CPERSQDIST"),
            number("EDGECAPACITANCE"),
        )
    for k in (1, 2, 3):
        text = raw.split(f"\nLAYER Via{k}\n")[1].split(f"END Via{k}")[0]
        if number("RESISTANCE", text) != 20.0:
            raise ValueError("changed via")
    return result


def first_moments(res, caps, driven):
    """Symmetric sparse elimination. Handles loops caused by same-net abutment."""
    g = defaultdict(lambda: defaultdict(float))
    rhs = defaultdict(float, caps)
    for u, v, r in res:
        if r <= 0 or u == v:
            raise ValueError("invalid resistor")
        g[u][v] += 1 / r
        g[v][u] += 1 / r
    if driven not in g or not set(caps) <= g.keys():
        raise ValueError("missing terminal")
    ordered = []
    while len(g) > 1:
        key = min((u for u in g if u != driven), key=lambda u: len(g[u]))
        adj = g.pop(key)
        den = sum(adj.values())
        if den <= 0:
            raise ValueError("floating RC component")
        ordered.append((key, adj, den, rhs[key]))
        for u, a in adj.items():
            del g[u][key]
            rhs[u] += rhs[key] * a / den
            for v, b in adj.items():
                if v != u:
                    g[u][v] += a * b / den
    out = {driven: 0.0}
    for key, adj, den, q in reversed(ordered):
        out[key] = (q + sum(val * out[u] for u, val in adj.items())) / den
    if any(x < 0 or not isfinite(x) for x in out.values()):
        raise ValueError("invalid delay")
    return out  # ohm * pF = ps


def network(net, nodes, edges, terminals, rc):
    # Compress through-runs into pi sections, retaining every via and tap.
    lines = defaultdict(list)
    active = set()
    resist = []
    cap = defaultdict(float)
    taps = {}

    def node(x, y, z):
        return x + X * y + (z - 2) * PLANE

    for x, y, z, i, p in terminals:
        u = node(x, y, z)
        name = p if i == "PIN" else f"{i}:{p}"
        if name in taps:
            raise ValueError("repeat pin")
        if i == "PIN":
            taps[name] = u
        else:
            taps[name] = name
            resist.append((name, u, 20.0))
        active.add(u)
    for a, b in edges:
        if abs(a - b) == PLANE:
            active.update((a, b))
            resist.append((a, b, 20.0))
    for u in nodes:
        x, y, k = xyz(u)
        if k == 3:
            lines[k, y].append(x)
        else:
            lines[k, x].append(y)
    length = 0.0
    for (k, fixed), members in sorted(lines.items()):
        sheet, face, side = rc[k]
        width = WIDTH[k]
        pfu = width * face + 2 * side
        for lo, hi in consecutive(members):
            vertex = lambda a: node(a, fixed, k) if k == 3 else node(fixed, a, k)
            endpoints = [
                vertex(a)
                for a in range(lo, hi + 1)
                if vertex(a) in active or a in (lo, hi)
            ]
            for a, b in zip(endpoints, endpoints[1:]):
                span = abs(a - b) / (1 if k == 3 else X) * STEP[k] / 1000
                resist.append((a, b, sheet * span / width))
                cap[a] += pfu * span / 2
                cap[b] += pfu * span / 2
                length += span
            for u in (endpoints[0], endpoints[-1]):
                cap[u] += pfu * EXT[k] / 2 + width * side
    return resist, cap, taps, length


def spef(stream, net, res, caps, taps, source):
    name = next((t for t in taps if ":" not in t), f"n{net}")

    def label(n):
        if isinstance(n, str):
            return n
        return f"{name}:{n}"

    print(f"*D_NET {name} {sum(caps.values()):.12g}\n*CONN", file=stream)
    for t in taps:
        if ":" in t:
            print("*I", t, "O" if t == source else "I", file=stream)
        else:
            print("*P", t, "I" if t == source else "O", file=stream)
    print("*CAP", file=stream)
    for j, (k, c) in enumerate(caps.items(), 1):
        print(j, label(k), f"{c:.12g}", file=stream)
    print("*RES", file=stream)
    # Pin port connection to the closest Metal4 vertex.
    index = 0
    for t, k in taps.items():
        if t != k:
            index += 1
            print(index, t, label(k), "0.001", file=stream)
    for a, b, r in res:
        index += 1
        print(index, label(a), label(b), f"{r:.12g}", file=stream)
    print("*END", file=stream)


def extract(d, chip):
    placement, pins = load(d)
    forward = placement["names"]
    reverse = {i: n for n, i in forward.items()}
    lib = constants()
    counts = Counter()
    drivers = inventory(chip)
    all_c = {c: defaultdict(float) for c in LIB}
    pin_rc = {c: {} for c in LIB}
    wires = {}
    cells = chip["cells"]
    with (d / "study.spef").open("w") as out:
        out.write(
            '*SPEF "IEEE 1481-1998"\n*DESIGN "sv1_route_study"\n*DATE "2026-12-12"\n*VENDOR "Silicon Verdict"\n*PROGRAM "experimental"\n*VERSION "1"\n*DESIGN_FLOW "PIN_CAP NONE"\n*DIVIDER /\n*DELIMITER :\n*BUS_DELIMITER [ ]\n*T_UNIT 1 NS\n*C_UNIT 1 PF\n*R_UNIT 1 OHM\n*L_UNIT 1 HENRY\n*PORTS\n'
        )
        for port in placement["io"]:
            print(
                port,
                (
                    "I"
                    if port.startswith(("ui_in", "uio_in", "clk", "ena", "rst_n"))
                    else "O"
                ),
                file=out,
            )
        for net, nodes, edges in trees(d, pins["terminals"]):
            ends = pins["terminals"][str(net)]
            result = network(net, nodes, edges, ends, lib)
            resist, cap, taps, length = result

            def direction(i, p):
                if i == "PIN":
                    return net not in drivers
                return cells[reverse[i]]["port_directions"][p] == "output"

            (driver,) = [
                p if i == "PIN" else f"{i}:{p}" for *_, i, p in ends if direction(i, p)
            ]
            spef(out, net, resist, cap, taps, driver)
            counts["nets"] += 1
            counts["loops"] += (
                len(resist) - len({k for a, b, _ in resist for k in (a, b)}) + 1
            )
            counts["length_um"] += length
            wires[net] = sum(cap.values())
            for corner in LIB:
                loaded = defaultdict(float, cap)
                visible = []
                for *_, i, p in ends:
                    if i == "PIN" or direction(i, p):
                        continue
                    n = reverse[i]
                    c = cells[n]
                    if c["connections"][p] != [net]:
                        raise ValueError("pin mismatch")
                    at = taps[f"{i}:{p}"]
                    loaded[at] += view(corner, c["type"])[1][p]
                    visible.append((n, p, at))
                all_c[corner][net] = sum(loaded.values())
                delays = first_moments(resist, loaded, taps[driver])
                for n, p, at in visible:
                    pin_rc[corner][n, p] = 0.69 * delays[at] / 1000
    counts["length_um"] = round(counts["length_um"], 3)
    counts["wire_pf"] = round(sum(wires.values()), 6)
    return all_c, pin_rc, wires, dict(counts)


def clocks(chip, corner, loads, delays):
    cells = chip["cells"]
    driver = inventory(chip)
    (clock,) = chip["ports"]["clk"]["bits"]
    values = {clock: (0.0, CLOCK_SLEW)}
    clipped = set()

    def arrive(wire):
        if wire in values:
            return values[wire]
        name = driver[wire]
        if not name.startswith("clock_"):
            raise ValueError("unexpected clock element")
        c = cells[name]
        (src,) = c["connections"]["A"]
        t, s = arrive(src)
        arcs = view(corner, c["type"])[2]["A", "X", "combinational"]

        def read(tab):
            val, flag = tab.value(s, loads[wire])
            if flag:
                clipped.add(name)
            return val

        dt, slew = max(
            (read(z["cell_rise"]), read(z["rise_transition"]))
            for sense, z in arcs
            if sense == "positive_unate"
        )
        values[wire] = (t + delays[name, "A"] + dt, slew)
        return values[wire]

    out = {}
    for n, c in cells.items():
        if c["type"] == REG:
            t, s = arrive(c["connections"]["CLK"][0])
            out[n] = (t + delays[n, "CLK"], s)
    return out, len(clipped)


def evaluate_routes(label, rebuild=False):
    d = CHIP / label
    from guard import confirm, fingerprint

    if rebuild:
        from artwork import audit, write
        from guard import require_checks

        before = (
            {k: v for k, v in fingerprint(d).items() if k != "study.gds"}
            if (d / "study.gds").exists()
            else None
        )
        offsets = write(d)
        current = fingerprint(d)
        if before is not None and any(current[k] != v for k, v in before.items()):
            raise ValueError("route sources changed during build")
        status = offsets | audit(d) | {"inputs": current}
        require_checks(status, current)
        if current != fingerprint(d):
            raise ValueError("sources changed during readback")
        (d / "integrity.json").write_text(json.dumps(status, indent=2) + "\n")
    else:
        current = confirm(d)
    module = standard_cells()
    placed, _ = physical_net(module)
    drivers = inventory(module)
    lanes = mapping(json.loads((ROOT / "data/selection.json").read_text()))
    loads, delays, wires, stats = extract(d, placed)
    records = []
    for corner in LIB:
        clk, clips = clocks(placed, corner, loads[corner], delays[corner])
        records_for_clock = list(clk.values())
        stats[corner + "_clock_skew_ps"] = round(
            1000
            * (
                max(t for t, s in records_for_clock)
                - min(t for t, s in records_for_clock)
            ),
            3,
        )
        stats[corner + "_clock_clips"] = clips
        for i in range(1, 15):
            _, dut = boundary(module, drivers, i)
            graph = design(dut)
            a, b, gates = graph
            caps = extra_load(module, dut, corner)
            for w in set(a) | {g[3] for g in gates}:
                caps[w] += wires[w]
            sample = module["netnames"][f"lane_{i}.sampled"]["bits"]
            transport = dict(
                launch={w: clk[drivers[w]] for w in a},
                pins=delays[corner],
                capture={
                    k: (*clk[drivers[q]], delays[corner][drivers[q], "D"])
                    for k, q in enumerate(sample)
                },
            )
            result = evaluate(graph, corner, wire_pf=caps, transport=transport)
            records.append(
                dict(
                    layout=label,
                    lane=i,
                    name=lanes[i],
                    corner=corner,
                    required_ps=result["required_ps"],
                    hold_margin_ps=result["hold_margin_ps"],
                    path_clips=result["setup"]["path_clips"],
                    hold_clips=result["hold"]["path_clips"],
                    clock_buffer_clips=clips,
                )
            )
    if current != fingerprint(d):
        raise ValueError("geometry changed during extraction")
    stats["inputs"] = current
    with (d / "lanes.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    (d / "parasitics.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(stats)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("layout", choices=["paired", "swapped"])
    p.add_argument(
        "--rebuild",
        action="store_true",
        help="Regenerate the stream and evaluate after one fresh readback",
    )
    args = p.parse_args()
    verify()
    evaluate_routes(args.layout, args.rebuild)
