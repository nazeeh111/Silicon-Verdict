"""Build eight simultaneous selected Q-to-D paths with their extracted signal nets."""

import argparse
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal as D
from functools import lru_cache

from asic.fourway import delivery
from asic.recurrence.paths import Network
from characterization import library
from characterization.transient import reduce, simulator
from manufacturing.records import digest, formatted, require

from . import cohort as c
from . import spice, twins

CENTER = 600000
END = 4200000


def pin(name):
    group, terminal = name.split("/")
    return group, terminal


@lru_cache(maxsize=4)
def route(mode, fetch):
    library.verify(fetch)
    design, verilog, _, spef, _ = delivery.record(mode, fetch)
    net = Network(verilog)
    return (
        net,
        reduce.parse(net, spef, verilog),
        {"gds": design["gds_sha256"], "netlist": digest(verilog), "spef": digest(spef)},
    )


def membership(paths, net):
    gates = {}
    signals = set()
    cases = {}
    fixed = {}
    starts = set()
    for path in paths:
        chain = path["path"]
        src = pin(path["launch_q"])
        require(
            src[1] == "Q"
            and src not in starts
            and path["launch_q"] == chain[0][2]
            and chain[-1][3] == path["capture_d"]
            and pin(path["capture_d"])[1] == "D",
            "path endpoints",
        )
        starts.add(src)
        visited = set()
        for j, (wire, old, driver, load) in enumerate(chain):
            a, b = pin(driver), pin(load)
            require(
                old in (0, 1)
                and wire not in signals
                and net.pins[a[0]][a[1]] == wire == net.pins[b[0]][b[1]]
                and net.source[wire] == a[0]
                and net.out[a[0]] == a[1]
                and b[1] != net.out[b[0]],
                "wire and direction",
            )
            signals.add(wire)
            if j == len(chain) - 1:
                continue
            cell, signal = b
            require(
                cell not in gates and pin(chain[j + 1][2]) == (cell, net.out[cell]),
                "shared gate",
            )
            gates[cell] = net.kind[cell]
            for name, other in net.pins[cell].items():
                if name in (signal, net.out[cell]):
                    continue
                ref = cell + "/" + name
                require(path["side"][ref] == other, "side connection")
                level = path["case"][ref]
                require(
                    level in (0, 1) and fixed.setdefault(other, level) == level,
                    "inconsistent case",
                )
                visited.add(ref)
                cases[cell, name] = level
        require(visited == set(path["case"]) == set(path["side"]), "unused case input")
    require(
        not signals.intersection(fixed) and len(starts) == 8,
        "fixed signal is also active",
    )
    return gates, signals, cases, starts


@lru_cache(maxsize=12)
def network(mode, level, fetch=False):
    net, passive, identity = route(mode, fetch)
    extracted, couplings, owner, terminal, _ = passive
    paths = c.paths(mode, level)
    measurements = c.arrivals(mode, fetch)[level]
    gates, signals, cases, starts = membership(paths, net)
    nodes = {
        p: f"n{i}"
        for i, p in enumerate(sorted(p for p, w in owner.items() if w in signals))
    }
    names = {p: nodes[s] for p, s in terminal.items() if s in nodes}
    cells = set(gates.values()) | {twins.CORE}
    formal = dict(
        re.findall(r"(?im)^\.subckt (\w+) ([^\n]+)$", simulator.selected_library(cells))
    )
    lines = []
    for index, (gate, kind) in enumerate(sorted(gates.items())):
        taps = formal[kind].split()
        require(
            set(taps) == set(net.pins[gate]) | {"VDD", "VSS"}
            and len(set(taps)) == len(taps),
            "cell pin list",
        )
        wires = []
        for tap in taps:
            point = (gate, tap)
            if tap in ("VDD", "VSS"):
                node = "rail" if tap == "VDD" else "0"
            elif point in cases:
                require(point not in names, "active side")
                node = "rail" if cases[point] else "0"
            else:
                node = names[point]
            wires.append(node)
        lines.append(f"Xg{index} " + " ".join(wires) + " " + kind)
    count = Counter()
    pf = defaultdict(D)

    def cap(what, p, q, value):
        if D(value) == 0:
            return
        require(D(value) > 0, "negative capacitance")
        count[what] += 1
        pf[what] += D(value)
        lines.append(
            f"C{len(lines)} {nodes[p]} {nodes[q] if q is not None else '0'} {D(value):f}p"
        )

    for wire in sorted(signals):
        resistors, ground, terminals = extracted[wire]
        for a, b, value in resistors:
            lines.append(f"R{len(lines)} {nodes[a]} {nodes[b]} {value}")
            count["resistors"] += 1
        for p, value in ground:
            cap("ground", p, None, value)
        for p, g, name, direction, kind in terminals:
            if g in gates or (g, name) in starts:
                continue
            require(g is not None and direction == "I", "unsupported cut pin")
            cap("load", p, None, reduce.load("tt", kind, name))
    for a, b, value in couplings:
        if a in nodes and b in nodes:
            cap("mutual", a, b, value)
        elif a in nodes or b in nodes:
            cap("outside", a if a in nodes else b, None, value)
    require(
        count["ground"]
        and count["resistors"]
        and count["outside"]
        and count["load"] >= 8,
        "passive network",
    )
    channels = {}
    for slot, (item, reference) in enumerate(zip(paths, measurements, strict=True), 6):
        start = names[pin(item["launch_q"])]
        channels[f"q{slot}"] = start
        channels[f"d{slot}"] = names[pin(item["capture_d"])]
        level_in = item["path"][0][1]
        half = round(D(reference["input_slew_fs"]) * 5 / 6)
        init, stop = ("1.20", "0") if level_in else ("0", "1.20")
        lines.append(
            f"Vsrc{slot} {start} 0 PWL(0 {init} {CENTER - half}f {init} {CENTER + half}f {stop})"
        )
    require(len(set(channels.values())) == 16, "duplicate outputs")
    meta = {
        **identity,
        "gates": len(gates),
        "signal_nets": len(signals),
        "fixed_pins": len(cases),
        "nodes": len(nodes),
        "types": dict(Counter(gates.values())),
        "elements": dict(count),
        "pf": {k: str(v) for k, v in pf.items()},
        "network_sha256": digest(formatted(lines)),
        "library": digest(simulator.selected_library(cells).encode()),
    }
    return sorted(cells), lines, channels, meta


def sentinels():
    # Two matched but disjoint copies of the control circuit, with ideal rails.
    lines = ["Vtest pattern 0 PULSE(0 1.2 400p 50p 50p 1000p 5500p)"]
    names = {"pattern": "pattern"}
    for j in range(2):
        prior = "pattern"
        for stage in range(twins.SECTIONS):
            node = f"cal{j}_{stage}"
            lines.extend(
                [
                    f"Xs{j}_{stage} {node} {prior} rail 0 {twins.CORE}",
                    f"Cs{j}_{stage} {node} 0 3f",
                ]
            )
            prior = node
        names[f"check{j}"] = prior
    return lines, names


@lru_cache(maxsize=16)
def circuit(mode, level, card, quality, fetch=False):
    require(
        mode in c.LAYOUTS and level in c.LEVELS and card in c.MODES, "panel identity"
    )
    tol, step = c.QUALITY[quality]
    cells, lines, signals, _ = network(mode, level, fetch)
    monitors, ports = sentinels()
    ports.update(signals)
    commands = [
        "SV isolated paths with conditional side values",
        ".lib models/cornerMOSlv.lib " + spice.CORNERS[card],
        ".temp 25",
        f".option reltol={tol} abstol=1e-14 vntol=1e-7",
        spice.library(cells, card),
        "Vdd rail 0 1.2",
        *monitors,
        *lines,
        ".control",
        "echo SV_RNG $rndseed",
        "set wr_singlescale",
        "set numdgt=13",
        f"tran {step}p {END}f 0 {step}p",
        "wrdata raw.dat " + " ".join(f"v({p})" for p in ports.values()),
        "echo SV_TRANSIENT_COMPLETE",
        "quit",
        ".endc",
        ".end",
    ]
    return "\n".join(commands) + "\n", list(ports)


def identifier(mode, level, card, j, quality):
    return f"path-{mode}-{level}-{card}-{j:02d}-{quality}"


def summary(values, column):
    return {m: max(r[column] for r in values if r["method"] == m) for m in c.NAMES}


def panel(mode, level, fetch):
    _, _, _, stats = network(mode, level, fetch)
    paths = c.paths(mode, level)
    entries = c.arrivals(mode, fetch)[level]
    arms = []
    for record, path in zip(entries, paths, strict=True):
        arms.append(
            {**record, "q_before": path["path"][0][1], "d_before": path["path"][-1][1]}
        )
    predicted = {
        column: summary(entries, column)
        for column in ("setup_period_fs", "propagation_fs")
    }
    jobs = {}
    for card, index, seed, q in c.tags():
        program, names = circuit(mode, level, card, q, fetch)
        name = identifier(mode, level, card, index, q)
        jobs[name] = {
            "card": card,
            "index": index,
            "quality": q,
            "seed": seed,
            "program": digest(spice.seeded(program, seed).encode()),
            "init": digest(spice.startup(seed).encode()),
        }
    require(
        len(jobs) == 102 and len({r["program"] for r in jobs.values()}) == 98,
        "batch duplicates",
    )
    return {
        "mode": mode,
        "level": level,
        "net": stats,
        "lanes": arms,
        "columns": names,
        "jobs": jobs,
        "predictions": predicted,
    }


def generate(fetch=False):
    selection = c.select()[0]
    out = {}
    for mode in c.LAYOUTS:
        for level in c.LEVELS:
            key = f"{mode}/{level}"
            out[key] = p = panel(mode, level, fetch)
            print(
                key, p["net"]["gates"], p["net"]["nodes"], p["predictions"], flush=True
            )
    return {
        "selection": selection,
        "panels": out,
        "physical": False,
        "approved": False,
        "schema": "sv-path-variation-1",
        "evidence": "simulation_plan",
        "control": c.audit.PIN,
        "plan": digest(c.PLAN.read_bytes()),
    }


def read():
    body = c.SCHEDULE.read_bytes()
    require(c.PIN and digest(body) == c.PIN, "unknown schedule")
    obj = json.loads(body)
    require(
        obj["plan"] == digest(c.PLAN.read_bytes())
        and obj["control"] == c.audit.PIN
        and obj["selection"] == c.select()[0],
        "selection or plan changed",
    )
    return obj


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--data-only", action="store_true")
    a = cli.parse_args()
    if a.data_only:
        print("Plans", len(read()["panels"]))
    else:
        actual = formatted(generate(a.fetch))
        if a.record:
            require(c.PIN is None, "already frozen")
            with c.SCHEDULE.open("xb") as output:
                output.write(actual)
        else:
            read()
        require(actual == c.SCHEDULE.read_bytes(), "circuit generation changed")
        print("SCHEDULE", digest(actual))
