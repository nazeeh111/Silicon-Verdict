"""Reconcile each reported feedback setup path with the clock, pins and legal states."""

import json
import re
from collections import defaultdict
from decimal import Decimal
from itertools import pairwise

from asic.accumulator.paths import Network
from asic.recurrence import gates, held, paths
from characterization.exercise.model import masks
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, require

from . import panel as p
from . import stage

EDGE = {"^": 0, "v": 1}


def as_fs(value):
    return round(Decimal(value) * 10**15)


def position(design, net):
    components = design.decode().split("\nEND COMPONENTS", 1)[0]
    require("UNITS DISTANCE MICRONS 1000 ;" in components, "unexpected coordinates")
    pattern = r"(?m)^ +- (\w+) (sg13cmos5l_\w+) [^\n]*?\+ (?:PLACED|FIXED) \( (\d+) (\d+) \) ([A-Z]+) ;$"
    found = {}
    for name, kind, x, y, orientation in re.findall(pattern, components):
        if name not in net.registers:
            continue
        require(kind == net.kind[name] and name not in found, "DEF register identity")
        bit = net.registers[name][0]
        found[name] = {
            "index": bit,
            "x_nm": int(x),
            "y_nm": int(y),
            "orientation": orientation,
        }
    require(
        set(found) == set(net.registers)
        and len({(e["x_nm"], e["y_nm"]) for e in found.values()}) == 124,
        "DEF register locations",
    )
    return found


def clock(net, seq, endpoint):
    require(
        len(seq) >= 2
        and seq[0]["pin"] == "clk"
        and seq[-1]["pin"] == endpoint + "/CLK"
        and all(t["sv_transition"] == "^" for t in seq),
        "clock origin or polarity",
    )
    branch = []
    for i, (a, b) in enumerate(pairwise(seq)):
        name, port = b["pin"].split("/")
        require(
            name == b["instance"]
            and net.kind[name] == b["cell"]
            and net.pins[name][port] == b["net"],
            "clock terminal",
        )
        if i % 2 == 0:
            require(b["net"] == ("clk" if i == 0 else a["net"]), "clock discontinuity")
        else:
            require(
                a["instance"] == name
                and net.out[name] == port
                and port == "X"
                and net.kind[name].startswith("sg13cmos5l_buf_"),
                "unexpected clock path",
            )
            branch.append(name)
    return {
        "branch": branch,
        "arrival_fs": as_fs(seq[-1]["arrival"]),
        "slew_fs": as_fs(seq[-1]["slew"]),
    }


def wiring(net, row):
    require(
        row["path_type"] == "max"
        and row["source_clock_edge"] == row["target_clock_edge"] == "rise"
        and row["type"] == "check"
        and row["source_clock"] == row["target_clock"] == "clk",
        "timing view",
    )
    seq = row["source_path"]
    driver = row["startpoint"].removesuffix("/Q")
    captured = row["endpoint"].removesuffix("/D")
    start = net.registers[driver][0]
    stop = net.registers[captured][0]
    require(
        len(seq) % 2 == 0
        and seq[0]["pin"] == driver + "/Q"
        and seq[-1]["pin"] == captured + "/D"
        and start // 8 == stop // 8
        and stop // 8 in p.LANES,
        "wrong endpoints",
    )
    chain = []
    support = {}
    cell = driver
    for i, (a, b) in enumerate(zip(seq[::2], seq[1::2], strict=True)):
        x, o = a["pin"].split("/")
        y, arg = b["pin"].split("/")
        wire = net.pins[x][o]
        require(
            cell == x == a["instance"]
            and o == net.out[x]
            and net.kind[x] == a["cell"]
            and y == b["instance"]
            and net.kind[y] == b["cell"]
            and net.out[y] != arg
            and a["net"] == b["net"] == wire == net.pins[y][arg]
            and a["sv_transition"] == b["sv_transition"],
            "data discontinuity",
        )
        chain.append((wire, EDGE[a["sv_transition"]], a["pin"], b["pin"]))
        if 2 * i + 2 < len(seq):
            require(net.out[y] in ("X", "Y"), "state inside data cone")
            for other, side in net.pins[y].items():
                if other not in (net.out[y], arg):
                    support[y + "/" + other] = side
        cell = y
    return {
        "lane": stop // 8,
        "launch": start % 8,
        "bit": stop % 8,
        "path": chain,
        "side": support,
        "capture_d": row["endpoint"],
        "launch_q": row["startpoint"],
    }


def budget(net, row, period):
    first = clock(net, row["source_clock_path"], row["startpoint"][:-2])
    last = clock(net, row["target_clock_path"], row["endpoint"][:-2])
    route = row["source_path"]
    data = as_fs(row["data_arrival_time"])
    q = as_fs(route[0]["arrival"])
    require(abs(as_fs(route[-1]["arrival"]) - data) <= 1, "arrival mismatch")
    terms = {
        "clock_skew": first["arrival_fs"] - last["arrival_fs"],
        "clock_to_q": q - first["arrival_fs"],
        "data": data - q,
        "uncertainty": 250_000,
        "margin": as_fs(row["margin"]),
        "remove_pessimism": -as_fs(row["crpr"]),
    }
    require(
        abs(period - sum(terms.values())) <= 5
        and abs(as_fs(row["required_time"]) - data - as_fs(row["slack"])) <= 5,
        "slack decomposition",
    )
    return {"first": first, "last": last, "terms_fs": terms}


def limits(net, raw, corner, view):
    result = {}
    rows = json.loads(view["reports"]["held_max.json"], parse_float=Decimal)["checks"]
    saved = held.inspect(raw, view["reports"])
    require(saved == view["summary"], "wrong timing reconstruction")
    for row in rows:
        idx = net.registers[row["endpoint"][:-2]][0]
        if idx // 8 not in p.LANES:
            continue
        target = saved["all_registers"]["held_max"][str(idx)]
        period = 20_000_000 - as_fs(row["slack"])
        require(period == target["fs"] and idx not in result, "wrong requirement")
        desc = wiring(net, row)
        result[idx] = {
            "path": desc,
            "corner": corner,
            "period_fs": period,
            "limiting": period == saved["bank_fs"][str(idx // 8)],
            **budget(net, row, period),
        }
    require(
        len(result) == 96
        and {k // 8 for k, v in result.items() if v["limiting"]} == set(p.LANES),
        "endpoint coverage",
    )
    return result


def trace_match(net, values, desc):
    """Second enumeration works back from D instead of following the STA row."""
    path = desc["path"]
    end = path[-1][0]
    routes = paths.trace_back(net, values, end, values[end][0] ^ values[end][1])
    hops = []
    for a, b in pairwise(path):
        name, port = a[-1].split("/")
        hops.append((name, port, a[1], b[1]))
    hit = [
        v.mask
        for v in routes
        if v.launch == desc["launch_q"][:-2] and v.hops == tuple(hops)
    ]
    require(len(hit) <= 1, "duplicate directed witness group")
    return hit[0] if hit else 0


def check(mask):
    return {
        "count": mask.bit_count(),
        "sha256": digest(mask.to_bytes(8192, "little")),
        "first": (mask & -mask).bit_length() - 1 if mask else None,
    }


def witness(row, values, pop, net, probes):
    d = row["path"]
    direct, equal, stable = masks(values, d, paths.FULL)
    require(stable == trace_match(net, values, d), "different stable path masks")
    hit = stable & pop.single[d["launch"]]
    result = {
        **row,
        "direction": check(direct),
        "settled_sides": check(equal),
        "stable_sides": check(stable),
        "single_bit": check(hit),
    }
    if stable:
        first = (stable & -stable).bit_length() - 1
        state = [first % 256, first // 256]
        result["ab"] = state
        concrete = {k: (values[w][0] >> first) & 1 for k, w in d["side"].items()}
        probes[tuple(state)].append({**d, "case": concrete})
    else:
        result["ab"] = None
    return result, stable


def audit(raw, design, arms, side, views):
    net = Network(raw)
    overlap = net.overlap()
    registers = position(design, net)
    roles = p.assignments(arms, side)
    worst = {}
    pool = []
    probes = defaultdict(list)
    require(set(views) == set(CORNERS), "missing corner")
    target = {c: limits(net, raw, c, v) for c, v in views.items()}
    for lane, item in roles.items():
        pop = paths.Feedback(*item["xy"])
        values = net.evaluate(lane, net.cone(lane), pop)
        for corner in CORNERS:
            critical = []
            supported = paths.FULL
            for j in range(8):
                row, mask = witness(
                    target[corner][8 * lane + j], values, pop, net, probes
                )
                pool.append(row)
                if row["limiting"]:
                    critical.append(j)
                    supported &= mask
            worst[corner, lane] = (critical, supported)
    combined = {}
    for name in p.ARMS:
        lanes = [k for k, q in roles.items() if q["arm"] == name]
        combined[name] = {}
        for corner in CORNERS:
            joint = paths.FULL
            selected = {}
            for lane in lanes:
                bits, mask = worst[corner, lane]
                selected[str(lane)] = {"bits": bits, **check(mask)}
                joint &= mask
            combined[name][corner] = {"lanes": selected, "common": check(joint)}
    return {
        "net": digest(raw),
        "def": digest(design),
        "registers": registers,
        "shared_types": overlap["shared_types"],
        "shared": overlap["shared"],
        "rows": pool,
        "limiting": combined,
        "observations": len(probes),
        "certified": sum(bool(v["ab"]) for v in pool),
    }, dict(probes)


def exercise(raw, arms, probes, folder):
    job = {"arms": {}, "net": digest(raw), "panel": "assignment"}
    return gates.simulate(
        folder,
        raw,
        job,
        job,
        extra=probes,
        words=lambda a, b, n: stage.closed(arms, a, b, n),
    )
